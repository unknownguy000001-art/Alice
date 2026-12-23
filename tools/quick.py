#!/usr/bin/env python3
"""Quick check before a commit: a few seconds, no desktop, no Alice, no network; it only reads.

    python3 tools/quick.py [FOLDER]      FOLDER: another checkout of this repo (default: the one this file is in)

One line per problem (file:line: what), exit code 1 if there is one. It checks:
- syntax     every Python and JS file in app/ and tools/ (JS: node --check)
- docs       the actions, their options and the moods in docs/actions.md against act.js
- lists      what Python and the page (JS) both keep: moods, actions in menus, reactions and the panel, climbing choices, reaction
             strengths, sounds, what can ring, the panel's buttons and kinds of rows; and that every action has its do_* in brain.js
- lines      what she says: no tag in a subtitle, the same words with and without tags
- messages   a type one side sends and the other does not know, both ways; also the names inside 'command' and 'panel-do'
- settings   a setting the code reads or writes that app/defaults/settings.toml does not have, and one there that no code uses

It would rather miss something than cry wolf. What it can't see:
- a message or setting whose name is put together while she runs (send(type), S[key]); what is inside a message, but for the names above
- a setting read through an object it can't follow (handed to a function, copied): then a wrong name goes unnoticed
- an unused setting whose name is also a common word in the code ("on", "model", "light"): it counts as used
- imports of names that don't exist, wrong types, wrong logic: only the real tests show those
A list it can't find any more (renamed, moved) gives a "not checked" line, not a problem: then this file needs an update."""
import ast, json, os, re, shutil, subprocess, sys, tomllib, warnings
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PRUNE = {'node_modules', '__pycache__', 'src', 'weights', 'work', 'venv'}       # (src, weights, work: the big downloads in tools/motiongen)
WEB, PY = 'app/web/js/', 'app/alice/'
TOML = 'app/defaults/settings.toml'
problems, unchecked = set(), []


class CantCheck(Exception):
    pass


def bad(path, line, text):
    problems.add((path, line, text))


def read(path):
    try:
        with open(os.path.join(ROOT, path), encoding='utf-8') as f:
            return f.read()
    except OSError:
        raise CantCheck(f'{path} is not there') from None


def files(*tops):
    for top in tops:
        for d, dirs, names in os.walk(os.path.join(ROOT, top)):
            dirs[:] = sorted(x for x in dirs if x not in PRUNE and not x.startswith('.'))
            for n in sorted(names):
                if n.endswith(('.py', '.js', '.mjs')):
                    yield os.path.relpath(os.path.join(d, n), ROOT)


def listing(names):
    return ', '.join(sorted(map(str, names)))


# ---------------------------------------------------------------- JS, without a parser ----------
_REGEX_AFTER = re.compile(r'(?:^|[=(,:;!&|?{}\[+\-*%~^<>]|\b(?:return|typeof|case|in|of|delete|void|yield|await|do|else))\s*$')


class JS:
    """A JS file. text: comments, regular expressions and the words of `templates` blanked; bare: the insides of 'strings' too.
    Both keep every character in its place, so a position in one is the same place in the other and in the file."""

    def __init__(self, path):
        self.path, src = path, read(path)
        text, bare, stack, i, n = list(src), list(src), [], 0, len(src)

        def blank(a, b, *which):
            for out in which:
                out[a:b] = [c if c == '\n' else ' ' for c in src[a:b]]

        def template(i):                    # from inside a template to its end or its next ${
            a = i
            while i < n and src[i] != '`' and src[i:i + 2] != '${':
                i += 2 if src[i] == '\\' else 1
            blank(a, i, text, bare)
            if src[i:i + 2] == '${':
                stack.append('${'); return i + 2
            return i + 1

        while i < n:
            c, two = src[i], src[i:i + 2]
            if two == '//':
                e = src.find('\n', i); e = n if e < 0 else e
                blank(i, e, text, bare); i = e
            elif two == '/*':
                e = src.find('*/', i + 2); e = n if e < 0 else e + 2
                blank(i, e, text, bare); i = e
            elif c in '\'"':
                e = i + 1
                while e < n and src[e] != c:
                    e += 2 if src[e] == '\\' else 1
                blank(i + 1, min(e, n), bare); i = e + 1
            elif c == '`':
                i = template(i + 1)
            elif c == '/' and _REGEX_AFTER.search(''.join(bare[max(0, i - 40):i])):
                e, cls = i + 1, False
                while e < n and (cls or src[e] != '/') and src[e] != '\n':
                    cls = src[e] == '[' or (cls and src[e] != ']')
                    e += 2 if src[e] == '\\' else 1
                blank(i, e + 1, text, bare); i = e + 1
            elif c in '{[(':
                stack.append(c); i += 1
            elif c in '}])':
                was = stack.pop() if stack else ''
                if was == '${' and c == '}':
                    i = template(i + 1)
                    continue
                if was + c not in ('{}', '[]', '()'):
                    raise CantCheck(f'{path}:{src.count(chr(10), 0, i) + 1}: brackets this file could not follow')
                i += 1
            else:
                i += 1
        if stack:
            raise CantCheck(f'{path}: brackets this file could not follow')
        self.text, self.bare = ''.join(text), ''.join(bare)

    def line(self, at):
        return self.text.count('\n', 0, at) + 1

    def close(self, at):
        """where the bracket opened at `at` closes"""
        depth = 0
        for m in re.compile(r'[{}()\[\]]').finditer(self.bare, at):
            depth += 1 if m[0] in '{[(' else -1
            if not depth:
                return m.start()
        return len(self.bare)

    def block_end(self, at):
        """the end of the block `at` is in"""
        depth = 0
        for m in re.compile(r'[{}]').finditer(self.bare, at):
            depth += 1 if m[0] == '{' else -1
            if depth < 0:
                return m.start()
        return len(self.bare)

    def keys(self, at):
        """{key: position} of the object literal whose { is at `at`"""
        out, i, end = {}, at + 1, self.close(at)
        while i < end:
            m = re.compile(r'\s*(?:([\w$]+)|[\'"]([^\'"]*)[\'"])\s*:').match(self.text, i)
            if m:
                out[m[1] or m[2]] = m.end()
            while i < end and self.bare[i] != ',':
                i = self.close(i) + 1 if self.bare[i] in '{[(' else i + 1
            i += 1
        return out

    def const(self, name, opens):
        m = re.search(rf'\bconst {name} = (?=\{opens})', self.bare)
        if not m:
            raise CantCheck(f'no "const {name} = {opens}" in {self.path}')
        return m.end()

    def table(self, name):
        """{key: (its position, the words in its [list])} of const NAME = { key: ['a', 'b'], ... }"""
        out = {}
        for k, at in self.keys(self.const(name, '{')).items():
            m = re.compile(r'\s*\[').match(self.bare, at)
            out[k] = (at, set(re.findall(r"'([\w-]+)'", self.text[m.end():self.close(m.end() - 1)])) if m else set())
        return out

    def words(self, name):
        at = self.const(name, '[')
        return set(re.findall(r"'([\w-]+)'", self.text[at:self.close(at)])), self.line(at)


# ---------------------------------------------------------------- Python ----------
def const(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def strings(node):
    """[(text, line)] of a text or `a if x else b` of texts; [] if it is anything else"""
    if isinstance(node, ast.IfExp):
        return strings(node.body) + strings(node.orelse)
    return [(node.value, node.lineno)] if const(node) is not None else []


def value_of(tree, name, path):
    """(value node, line) of NAME = ... at the top or in a class"""
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef)):
            for s in n.body:
                if isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in s.targets):
                    return s.value, s.lineno
    raise CantCheck(f'no {name} in {path}')


def literal(tree, name, path):
    node, line = value_of(tree, name, path)
    try:
        return ast.literal_eval(node), line
    except ValueError:
        raise CantCheck(f'{name} in {path} is not a plain list any more') from None


def dict_keys(node):
    return {const(k): k.lineno for k in node.keys if const(k) is not None} if isinstance(node, ast.Dict) else {}


def function(tree, name, path):
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise CantCheck(f'no {name}() in {path}')


def compared(node, name):
    """every text the variable `name` is compared with (== or in)"""
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Compare) and isinstance(n.left, ast.Name) and n.left.id == name:
            for c in n.comparators:
                out |= {const(x) for x in (c.elts if isinstance(c, (ast.Tuple, ast.List, ast.Set)) else [c])}
    return out - {None}


# ---------------------------------------------------------------- the checks ----------
trees, pages = {}, {}         # what could be read: {path: ast}, {path: JS}


def tree(name):
    if PY + name not in trees:
        raise CantCheck(f'{PY + name} is not there or has a syntax error')
    return trees[PY + name]


def page(name):
    if WEB + name not in pages:
        raise CantCheck(f'{WEB + name} is not there or could not be read')
    return pages[WEB + name]


def syntax():
    every = list(files('app', 'tools'))
    for p in every:
        if p.endswith('.py'):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    trees[p] = ast.parse(read(p), p)
                    compile(trees[p], p, 'exec')
            except SyntaxError as e:
                trees.pop(p, None)
                bad(p, e.lineno or 1, f'Python syntax: {e.msg}')
            except ValueError as e:                      # (a null byte, not UTF-8)
                bad(p, 1, f'Python syntax: {e}')
    scripts, node = [p for p in every if not p.endswith('.py')], shutil.which('node')

    def check(p):
        return p, subprocess.run([node, '--check', os.path.join(ROOT, p)], capture_output=True, text=True)

    if node:
        with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
            for p, r in pool.map(check, scripts):
                if r.returncode:
                    at = re.search(r'^.*:(\d+)$', r.stderr, re.M)
                    why = re.search(r'^\w*Error.*$', r.stderr, re.M)
                    bad(p, int(at[1]) if at else 1, f"JS {why[0] if why else 'syntax: node --check fails'}")
    else:
        unchecked.append('JS syntax: node is not installed')
    broken = {p for p, _l, _t in problems}
    for p in scripts:
        if p.startswith(WEB) and p not in broken:
            try:
                pages[p] = JS(p)
            except CantCheck as e:
                unchecked.append(str(e))


def docs():
    act, doc = page('act.js'), read('docs/actions.md')
    actions, (moods, mood_line) = act.table('ACTIONS'), act.words('MOODS')
    part = {}
    for name in ('Actions', 'Moods'):
        m = re.search(rf'^## {name}\n(.*?)(?=^## |\Z)', doc, re.M | re.S)
        if not m:
            raise CantCheck(f'no "## {name}" in docs/actions.md')
        part[name] = (m[1], doc.count('\n', 0, m.start(1)) + 1)
    text, first = part['Actions']
    rows = {}
    for m in re.finditer(r'^\| `(\w+)` \|[^|]*\|([^|\n]*)\|$', text, re.M):
        rows[m[1]] = (first + text.count('\n', 0, m.start()), set(re.findall(r'`(\w+)`', re.sub(r'\(also[^)]*\)', '', m[2]))))
    for a, (at, options) in actions.items():
        if a not in rows:
            bad(act.path, act.line(at), f'action "{a}" has no row (| `{a}` | what | options |) in the table of docs/actions.md')
        elif options != rows[a][1]:
            bad('docs/actions.md', rows[a][0], f'"{a}" has the options {listing(rows[a][1]) or "none"} here, {listing(options) or "none"} in act.js')
    for a in rows.keys() - actions.keys():
        bad('docs/actions.md', rows[a][0], f'action "{a}" is not in ACTIONS of act.js')
    text, first = part['Moods']
    told = set(re.findall(r'`(\w+)`', text.split('`neutral`')[0]))
    if '`neutral`' in text and told != moods:
        bad('docs/actions.md', first + 1, f'the moods differ from MOODS in act.js (line {mood_line}): {listing(told ^ moods)}')


def same(path, line, what, here, there, where):
    """two lists that must be equal"""
    if here - there:
        bad(path, line, f'{what}: {listing(here - there)} not in {where}')
    if there - here:
        bad(path, line, f'{what}: {listing(there - here)} missing here, but in {where}')


def app_commands():
    """what host.do() does itself, not her body"""
    host = tree('host.py')
    return set(dict_keys(value_of(host, 'APP', 'host.py')[0])) | set(literal(host, 'TIMER_DO', 'host.py')[0]) | compared(function(host, 'do', 'host.py'), 'what')


def list_moods():
    moods, line = literal(tree('reactions.py'), 'MOODS', 'reactions.py')
    same(PY + 'reactions.py', line, 'MOODS', set(moods), page('act.js').words('MOODS')[0], 'MOODS of act.js')


def list_reaction_clips():
    acts, line = literal(tree('reactions.py'), 'ACTIONS', 'reactions.py')
    for a in acts.keys() - {k for k, (_at, options) in page('act.js').table('ACTIONS').items() if 'clip' in options}:
        bad(PY + 'reactions.py', line, f'ACTIONS: "{a}" is no action with a clip in act.js')


def list_menus():
    actions = page('act.js').table('ACTIONS').keys()
    for name, at in (('DO', 2), ('CLIP_MENUS', 2)):
        node, line = value_of(tree('tray.py'), name, 'tray.py')
        for e in getattr(node, 'elts', ()):
            what = const(e.elts[at]) if isinstance(e, ast.Tuple) and len(e.elts) > at else None
            if what and what not in actions:
                bad(PY + 'tray.py', e.lineno, f'{name}: "{what}" is no action of act.js')


def list_climbing():
    values, (choices, line) = page('act.js').table('VALUES'), literal(tree('tray.py'), 'CHOICES', 'tray.py')
    for key, option in (('climb_route', 'route'), ('climb_down', 'how')):
        if option not in values:
            raise CantCheck(f'no {option} in VALUES of act.js')
        odd = {v for k, v, _label in choices if k == key and v} - values[option][1]
        if odd:
            bad(PY + 'tray.py', line, f'CHOICES: {key} {listing(odd)} not among {option} in VALUES of act.js')


def list_strengths():
    js = page('react.js')
    node, line = value_of(tree('panel.py'), 'STRENGTH', 'panel.py')
    for d in ast.walk(node):
        if isinstance(d, ast.Dict) and 'choices' in dict_keys(d):
            here = {const(c.elts[0]) for c in d.values[0].elts}
            return same(PY + 'panel.py', line, 'STRENGTH', here, set(js.keys(js.const('STRENGTH', '{'))), 'STRENGTH of react.js')
    raise CantCheck('no choices in STRENGTH of panel.py')


def list_rings():
    js, (node, line) = page('signals.js'), value_of(tree('timers.py'), 'SOUND', 'timers.py')
    same(PY + 'timers.py', line, 'SOUND (what can ring)', set(dict_keys(node)), set(js.keys(js.const('CALL_LINE', '{'))), 'CALL_LINE of signals.js')


def list_ring_guard():
    js, (seconds, _line) = page('signals.js'), literal(tree('timers.py'), 'GUARD_S', 'timers.py')
    m = re.search(r'\bconst RING_GUARD_MS = (\d+);', js.bare)
    if not m:
        raise CantCheck('no RING_GUARD_MS in signals.js')
    if int(m[1]) != round(seconds * 1000):
        bad(js.path, js.line(m.start()), f'RING_GUARD_MS is {m[1]}, but GUARD_S in timers.py is {seconds} s')


def list_sounds():
    snd = tree('sound.py')
    kinds = set(literal(snd, 'KINDS', 'sound.py')[0]) - set(literal(snd, 'ALARMS', 'sound.py')[0])
    for js in pages.values():
        for at, _type in sent(js, 'sound'):
            obj = js.text[at:js.close(js.bare.rindex('(', 0, at))]
            m = re.search(r'\bkind:([^,}]*)', obj)
            for w in re.finditer(r"(?<![=\w])\s*'(\w+)'", m[1] if m else ''):
                if w[1] not in kinds and not re.search(r'==\s*$', m[1][:w.start()]):
                    bad(js.path, js.line(at), f'sound "{w[1]}" is not one she plays for the page (KINDS without ALARMS in sound.py)')


def list_routines():
    done = set(re.findall(r'\*do_(\w+)\(', page('brain.js').bare))
    done |= {m for js in pages.values() for m in re.findall(r'\bbr\.do_(\w+) = ', js.bare)}        # (a part brings its own: js/parts/control.js)
    act = page('act.js')
    if not done:
        raise CantCheck('no *do_name() in brain.js')
    at_once = {'wake', 'say', 'look'}                    # (nothing for her body to do: see acttest.py)
    for a, (at, _options) in act.table('ACTIONS').items():
        if a not in done | at_once:
            bad(act.path, act.line(at), f'action "{a}" has no *do_{a}() in brain.js')


def list_panel():
    js, py = page('panel.js'), tree('panel.py')
    path, buttons = PY + 'panel.py', js.keys(js.const('BUTTONS', '{'))
    kinds = set()                                        # kinds of rows the page draws: the tables { switch: ..., ... }[r.kind]
    for m in re.finditer(r'\}\[r\.kind\]', js.bare):
        opens = next(i for i in range(m.start(), -1, -1) if js.bare[i] == '{' and js.close(i) == m.start())
        kinds |= set(js.keys(opens))
    if len(kinds) < 5:
        raise CantCheck('no { kind: ... }[r.kind] in panel.js')
    known = page('act.js').table('ACTIONS').keys() | app_commands()

    def kind(node):
        for k, line in strings(node):
            if k not in kinds:
                bad(path, line, f'kind of row "{k}" is not drawn by panel.js')

    def show(node):
        for text, line in strings(node):
            if text and text.split()[0] not in known:
                bad(path, line, f'show "{text}": no action of act.js and no command of host.py')

    for n in ast.walk(py):
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                (kind if const(k) == 'kind' else show if const(k) == 'show' else lambda _v: None)(v)
        elif isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Subscript) and const(n.targets[0].slice) == 'kind':
            kind(n.value)
        elif isinstance(n, ast.FunctionDef) and n.name == '_kind':
            for r in ast.walk(n):
                if isinstance(r, ast.Return):
                    kind(r.value)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'buttons':
            for a in n.args:
                for b, line in strings(a):
                    if b not in buttons:
                        bad(path, line, f'button "{b}" is not in BUTTONS of panel.js')
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_clip' and len(n.args) > 1:
            show(n.args[1])


# --- messages ---
def sent(js, only=None):
    """[(position, type)] of every send('type', ...) to the host"""
    ours = js.path.endswith('/bridge.js') or re.search(r"import \{[^}]*\bsend\b[^}]*\} from '\.\.?/bridge\.js'", js.text)
    out = []
    for m in re.finditer(r"(?:(\.c\.)|(?<![\w$.]))send\(\s*(?=')", js.bare):
        t = re.compile(r"'([\w-]+)'").match(js.text, m.end())
        if t and (ours or m[1]) and only in (None, t[1]):
            out.append((t.start(), t[1]))
    return out


def heard():
    """{type: [(js, start, end)]} of every on('type', ...) for the host's messages"""
    out = {}
    for js in pages.values():
        if re.search(r"import \{[^}]*\bon\b[^}]*\} from '\.\.?/bridge\.js'", js.text):
            for m in re.finditer(r"(?<![\w$.])on\(\s*'([\w-]+)'", js.text):
                if js.bare[m.start():m.start() + 3] == 'on(':
                    out.setdefault(m[1], []).append((js, m.start(), js.close(js.bare.index('(', m.start()))))
    if not out:
        raise CantCheck("messages: no on('type', ...) in the page")
    return out


def host_class():
    """(path, class) that talks to the page: its send() calls aliceReceive"""
    for p, t in trees.items():
        for c in ast.walk(t):
            if p.startswith(PY) and isinstance(c, ast.ClassDef):
                for f in c.body:
                    if isinstance(f, ast.FunctionDef) and f.name == 'send' and any('aliceReceive' in (const(x) or '') for x in ast.walk(f)):
                        return p, c
    raise CantCheck('messages: no class whose send() calls aliceReceive')


def host_sends():
    """[(path, line, type, call)]: self.send() in that class, host.send() elsewhere"""
    path, cls = host_class()
    own = {id(n) for n in ast.walk(cls)}
    for p, t in trees.items():
        if not p.startswith('app/'):
            continue
        for n in ast.walk(t):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'send' and n.args:
                who = n.func.value
                name = who.attr if isinstance(who, ast.Attribute) else who.id if isinstance(who, ast.Name) else ''
                if name in ('host', 'h') or (name == 'self' and id(n) in own):
                    for type_, line in strings(n.args[0]):
                        yield p, line, type_, n


def messages_to_page():
    known = heard()
    for path, line, type_, _call in host_sends():
        if type_ not in known:
            bad(path, line, f"sends '{type_}' to the page, but no on('{type_}', ...) there")


def messages_to_host():
    path, cls = host_class()
    f = next((f for f in cls.body if isinstance(f, ast.FunctionDef) and f.name == 'on_message'), None)
    var = next((n.targets[0].id for n in ast.walk(f) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Call)
                and isinstance(n.value.func, ast.Attribute) and n.value.func.attr in ('pop', 'get') and n.value.args and const(n.value.args[0]) == 'type'), None) if f else None
    known = compared(f, var) if var else set()
    if not known:
        raise CantCheck(f'messages: no on_message() in {path} that compares the type')
    known |= set(re.findall(r"'(\w+)'", (re.search(r'^NAMES = \((.*)\)', read('app/alice/parts/__init__.py'), re.M) or [''])[0]))      # (a part hears its own name)
    for js in pages.values():
        for at, type_ in sent(js):
            if type_ not in known:
                bad(js.path, js.line(at), f"sends '{type_}' to the host, but on_message() in {path} does not know it")


def messages_command():
    known = set()
    for js, a, b in heard().get('command', []):
        known |= set(re.findall(r"\.name\s*===?\s*'([\w-]+)'", js.text[a:b]))
    if not known:
        raise CantCheck("messages: no on('command', ...) that compares m.name")
    for path, _line, type_, call in host_sends():
        if type_ == 'command':
            for k in call.keywords:
                for name, line in strings(k.value) if k.arg == 'name' else ():
                    if name not in known:
                        bad(path, line, f"sends the command '{name}', but no on('command', ...) in the page knows it")


def messages_panel():
    f = function(tree('host.py'), 'panel_do', 'host.py')
    known = {k for d in ast.walk(f) for k in dict_keys(d)}
    if 'show' not in known:
        raise CantCheck('messages: no table of names in panel_do() of host.py')
    js = page('panel.js')
    for at, _type in sent(js, 'panel-do'):
        m = re.compile(r"'panel-do', \{ name: '([\w-]+)'").match(js.text, at)
        if m and m[1] not in known:
            bad(js.path, js.line(at), f"sends 'panel-do' {m[1]}, but panel_do() in host.py does not know it")
    here = set(re.findall(r"\bn === '([\w-]+)'\) \{[^}]*\breturn;", js.text))           # (buttons the page sees to itself)
    for b, at in js.keys(js.const('BUTTONS', '{')).items():
        if b not in known | here:
            bad(js.path, js.line(at), f'button "{b}": panel_do() in host.py does not know it')
    for d in ast.walk(tree('panel.py')):
        if isinstance(d, ast.Dict) and 'do' in dict_keys(d):
            for k, v in zip(d.keys, d.values):
                for name, line in strings(v) if const(k) == 'do' else ():
                    if name not in known:
                        bad(PY + 'panel.py', line, f'do "{name}": panel_do() in host.py does not know it')


# --- settings ---
def defaults():
    """({section: {key: line}}) of settings.toml"""
    text, out, sec = read(TOML), {}, None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        m = re.search(r'at line (\d+)', str(e))
        bad(TOML, int(m[1]) if m else text.count('\n') + 1, f'TOML: {e}')
        raise CantCheck(f'settings: {TOML} is broken') from None
    for i, line in enumerate(text.splitlines(), 1):
        if m := re.match(r'\s*\[(\w+)\]', line):
            sec = m[1]
        elif sec and (m := re.match(r'\s*(\w+)\s*=', line)) and m[1] in data.get(sec, {}):
            out.setdefault(sec, {}).setdefault(m[1], i)
    if {s: set(k) for s, k in out.items()} != {s: set(k) for s, k in data.items() if isinstance(k, dict) and k}:
        raise CantCheck(f'settings: the sections of {TOML} could not be followed')
    return out


ALL = '*'           # "the whole settings", where a section's name could stand
MAYBE = '?'         # something handed over as `settings`: the whole, or one section (talk.js); only the names of real sections count


class Settings(ast.NodeVisitor):
    """Follows the settings through one Python file: self.settings['life'], life = ..., self.S = ..., T() that returns one."""

    def __init__(self, path, use, sections):
        self.path, self.use, self.sections, self.env, self.own = path, use, sections, {}, {}

    def what(self, n):
        """ALL, a section's name, or None: not known"""
        if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.Or):
            return self.what(n.values[0])
        if isinstance(n, ast.Name):
            return self.env.get(n.id)
        if isinstance(n, ast.Attribute):
            if n.attr == 'settings':
                return ALL
            return self.own.get(n.attr) if isinstance(n.value, ast.Name) and n.value.id == 'self' else None
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'self' and not n.args:
            return self.own.get(n.func.attr + '()')
        of, key = self.item(n)
        return key if of == ALL or (of == MAYBE and key in self.sections) else None

    def item(self, n):
        """(what it is taken from, the key) of x['key'] and x.get('key')"""
        if isinstance(n, ast.Subscript) and const(n.slice):
            return self.what(n.value), const(n.slice)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'get' and n.args and const(n.args[0]):
            return self.what(n.func.value), const(n.args[0])
        return None, None

    def pairs(self, n):
        """(target, value) of an assignment, a, b = x, y taken apart"""
        for t in n.targets:
            if isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple) and len(t.elts) == len(n.value.elts):
                yield from zip(t.elts, n.value.elts)
            elif isinstance(t, ast.Tuple) and ast.unparse(n.value) in ('cfg.load()', 'settings.load()'):
                yield t.elts[0], ast.Attribute(ast.Name('cfg'), 'settings')
            else:
                yield t, n.value

    def visit_ClassDef(self, c):
        was, found = self.own, {}
        for f in c.body:
            if isinstance(f, ast.FunctionDef):
                env, self.env = self.env, self.names(f)
                for n in ast.walk(f):
                    if isinstance(n, ast.Assign):
                        for t, v in self.pairs(n):
                            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == 'self' and t.attr != 'settings':
                                found.setdefault(t.attr, set()).add(self.what(v))
                if len(f.body) == 1 and isinstance(f.body[0], ast.Return) and f.body[0].value:
                    found.setdefault(f.name + '()', set()).add(self.what(f.body[0].value))
                self.env = env
        self.own = {k: next(iter(v)) for k, v in found.items() if len(v) == 1}
        self.generic_visit(c)
        self.own = was

    def names(self, f):
        """what the names in this function mean; one that means two things means nothing"""
        a = f.args
        args = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs + [y for y in (a.vararg, a.kwarg) if y]}
        env, self.env = self.env, {k: v for k, v in self.env.items() if k not in args}
        if 'settings' in args:
            self.env['settings'] = MAYBE
        if not isinstance(f, ast.Lambda):
            for _again in range(2):                      # (one that is made from another)
                seen, count = {}, {}
                for n in ast.walk(f):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                        count[n.id] = count.get(n.id, 0) + 1
                    elif isinstance(n, ast.Assign):
                        for t, v in self.pairs(n):
                            if isinstance(t, ast.Name):
                                seen.setdefault(t.id, []).append(self.what(v))
                for k in count:
                    s = seen.get(k, [])
                    self.env[k] = s[0] if len(s) == count[k] and len(set(s)) == 1 else None
        env, self.env = self.env, env
        return env

    def visit_FunctionDef(self, f):
        env, self.env = self.env, self.names(f)
        self.generic_visit(f)
        self.env = env

    visit_AsyncFunctionDef = visit_Lambda = visit_FunctionDef

    def visit_comp(self, n):
        env = self.env
        self.env = {k: v for k, v in env.items() if k not in {x.id for g in n.generators for x in ast.walk(g.target) if isinstance(x, ast.Name)}}
        self.generic_visit(n)
        self.env = env

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_comp

    def taken(self, n):
        of, key = self.item(n)
        if of and of != MAYBE:
            self.use(self.path, n.lineno, *((key, None) if of == ALL else (of, key)))
        self.generic_visit(n)

    visit_Subscript = taken

    def visit_Call(self, n):
        name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, 'id', '')
        if name in ('set_value', 'toggle_setting') and len(n.args) > 1 and const(n.args[0]) and const(n.args[1]):
            self.use(self.path, n.lineno, const(n.args[0]), const(n.args[1]))
        self.taken(n)


_ALL_JS = r'(?:(?<![\w$.])(?:[\w$]+\??\.)*settings(?:\?\.)?\(\)|(?<![\w$.])(?:boot\.)?settings(?![\w$(]))'
_NAME = r'(?<![\w$.])(?:this\.)?[A-Za-z_$][\w$]*'


def js_settings(js, use, sections):
    """Follows the settings through one JS file: S.life.x, this.c.settings().life.x, const L = S.life, this.S = settings.physics."""
    bare, scopes = js.bare, {}           # {name: [(start, end, ALL | section | None)]}: the smallest scope around a place counts

    def meaning(name, at):
        found = [(b - a, what) for a, b, what in scopes.get(name, ()) if a <= at < b]
        return min(found, key=lambda x: x[0])[1] if found else None

    def sure(at):
        return not re.compile(r'settings\b(?!\s*(?:\?\.)?\()').match(bare, at)

    def what(at):
        """(what the expression at `at` is, where it ends)"""
        if m := re.compile(_ALL_JS).match(bare, at):
            is_, end = ALL, m.end()
        elif m := re.compile(_NAME).match(bare, at):
            is_, end = meaning(m[0], at), m.end()
        else:
            return None, at
        m = re.compile(r'\??\.([A-Za-z_]\w*)').match(bare, end)
        if is_ == ALL and m and (sure(at) or m[1] in sections):
            is_, end = m[1], m.end()
        return is_, end

    for _again in range(2):                              # (const L = S.life needs const S = ... first)
        new = {}
        for m in re.finditer(rf'(?:(\b(?:const|let|var)\s+|,\s*)({_NAME})|({_NAME}))\s*=(?![=>])\s*', bare):
            name = m[2] or m[3]
            if m[3] and not name.startswith('this.'):
                continue                                 # (a new value for a name that is there: not followed)
            is_, end = what(m.end())
            if not re.compile(r'\s*(?:\|\|\s*\{\s*\})?\s*(?:[;,)}]|$)').match(bare, end):
                is_ = None
            area = (0, len(bare)) if name.startswith('this.') else (m.end(), js.block_end(m.end()))
            new.setdefault(name, []).append((*area, is_))
        for m in re.finditer(r'\b(?:const|let|var)\s*([{\[])', bare):            # const { S } = ..., const [a, S] = ...
            for n in re.findall(r'[A-Za-z_$][\w$]*', bare[m.end():js.close(m.start(1))]):
                new.setdefault(n, []).append((m.end(), js.block_end(js.close(m.start(1)) + 1), None))
        for m in re.finditer(r'\(([^()]*)\)\s*(=>\s*\{?|\{)|(?<![\w$.])([A-Za-z_$][\w$]*)\s*=>\s*(\{?)', bare):    # what a function is given
            opens = m.end() - 1 if bare[m.end() - 1] == '{' else None
            end = js.close(opens) if opens is not None else js.block_end(m.end())
            for n in re.findall(r'[A-Za-z_$][\w$]*', m[1] or m[3] or ''):
                if not re.search(r'\b(?:if|while|switch)\s*$', bare[max(0, m.start() - 9):m.start()]):
                    new.setdefault(n, []).append((m.start(), end, None))
        for name, areas in list(new.items()):            # this.X that is set to different things means nothing
            if name.startswith('this.') and len({w for _a, _b, w in areas}) > 1:
                new[name] = [(0, len(bare), None)]
        if re.search(r'\bfunction lifeProfile\(\) \{\s*const L = S\.life;', bare):         # main.js: LIFE is [life], adjusted to the power
            new['LIFE'] = [(0, len(bare), 'life')]
        scopes = new

    for m in re.finditer(rf'{_ALL_JS}|{_NAME}', bare):
        is_, end = (ALL, m.end()) if re.fullmatch(_ALL_JS, m[0]) else (meaning(m[0], m.start()), m.end())
        if is_ == ALL:
            s = re.compile(r'(?:\?)?\.([A-Za-z_]\w*)(?![\w$]|\s*\()').match(bare, end)
            if not s or not (sure(m.start()) or s[1] in sections):
                continue
            use(js.path, js.line(s.start()), s[1], None)
            is_, end = s[1], s.end()
        k = re.compile(r'\??\.([A-Za-z_]\w*)(?![\w$]|\s*\()').match(bare, end) if is_ else None
        if k:
            use(js.path, js.line(k.start()), is_, k[1])
    for m in re.finditer(r"\bsection: '(\w+)', key: '(\w+)'", js.text):
        use(js.path, js.line(m.start()), m[1], m[2])


def settings():
    have, used, words = defaults(), set(), set()

    def use(path, line, sec, key):
        if sec not in have:
            bad(path, line, f'setting [{sec}]{f" {key}" if key else ""}: no such section in {TOML}')
        elif key and key not in have[sec]:
            bad(path, line, f'setting {sec}.{key} is not in {TOML}')
        elif key:
            used.add((sec, key))

    for p, t in trees.items():
        if p.startswith('app/'):
            Settings(p, use, have.keys()).visit(t)
            if p not in (PY + 'settings.py', PY + 'panel.py'):        # (those two only list them)
                words |= {n.value for n in ast.walk(t) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
                words |= {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(t) if isinstance(n, (ast.Attribute, ast.Name))}
    whole = set()                                        # sections gone through as a whole: Object.entries(S.clips)
    for js in pages.values():
        js_settings(js, use, have.keys())
        words |= set(re.findall(r'[A-Za-z_]\w*', js.bare)) | set(re.findall(r"'(\w+)'", js.text))
        whole |= set(re.findall(r'Object\.(?:entries|keys|values)\(S\.(\w+)', js.bare))
    # the tables that name settings: panel.py ('life.liveliness', label, note, more), its presets; settings.py; tray.py
    retired = set()
    if PY + 'panel.py' in trees:
        t = trees[PY + 'panel.py']
        for n in ast.walk(t):
            if isinstance(n, ast.Tuple) and len(n.elts) == 4 and re.fullmatch(r'\w+\.\w+', const(n.elts[0]) or ''):
                sec, key = const(n.elts[0]).split('.')
                if key not in have.get(sec, {}):
                    bad(PY + 'panel.py', n.lineno, f'setting {sec}.{key} is not in {TOML}')
            if isinstance(n, ast.Tuple) and n.elts and const(n.elts[0]) == 'Not used any more':
                retired |= {tuple(const(r.elts[0]).split('.')) for r in ast.walk(n) if isinstance(r, ast.Tuple) and len(r.elts) == 4 and '.' in (const(r.elts[0]) or '')}
    tables = [('panel.py', 'PRESETS', lambda v: [('render', 'life', k) for p in v for k in p[2]]), ('settings.py', 'PER_MODEL', lambda v: v), ('settings.py', 'PATTERNS', lambda v: v),
              ('settings.py', 'CHANGED', lambda v: [x[:2] for x in v]), ('tray.py', 'CHOICES', lambda v: [('avatar', x[0]) for x in v]),
              ('tray.py', 'CLIP_MENUS', lambda v: [('clips', x[1]) for x in v])]
    for file, name, take in tables:
        try:
            value, line = literal(tree(file), name, file)
            for *secs, key in take(value):
                if not any(key in have.get(s, {}) for s in secs):
                    bad(PY + file, line, f"{name}: setting {'/'.join(secs)}.{key} is not in {TOML}")
        except (CantCheck, TypeError, ValueError, IndexError) as e:
            unchecked.append(f'settings: {name} of {file} ({e})')
    if len(pages) < 5 or PY + 'host.py' not in trees or any(p.startswith(('app/web/js/', PY)) for p, _l, t in problems if 'syntax' in t.lower()):
        unchecked.append('settings nobody uses: some files could not be read')
        return
    for sec, keys in have.items():
        for key, line in keys.items():
            if (sec, key) not in used | retired and key not in words and sec not in whole:
                bad(TOML, line, f'setting {sec}.{key} is not used by any code (nor under "Not used any more" in panel.py)')


def spoken_lines():
    """her lines: `ja` is plain, `aloud` is the same words with tags in English (docs/voice.md)"""
    tag = re.compile(r'\[[a-z ,\'-]+\]|</?(soft|whisper|slow|fast|forceful|emphasis|stress)>')

    def walk(o, path, text):
        for v in (o.values() if isinstance(o, dict) else o if isinstance(o, list) else ()):
            walk(v, path, text)
        if isinstance(o, dict) and isinstance(o.get('ja'), str):
            line = text[:max(0, text.find(o['ja']))].count('\n') + 1
            if re.search(r'[\[\]<>]', o['ja']):
                bad(path, line, f'a tag in a subtitle: {o["ja"]}')
            elif tag.sub('', o.get('aloud', o['ja'])) != o['ja']:
                bad(path, line, f'"aloud" says something else than "ja", or has a wrong tag: {o["aloud"]}')
    for f in sorted(os.listdir(os.path.join(ROOT, 'app/defaults'))):
        if f.endswith('.json'):
            text = read('app/defaults/' + f)
            try:
                walk(json.loads(text), 'app/defaults/' + f, text)
            except ValueError as e:
                bad('app/defaults/' + f, 1, f'not JSON: {e}')


CHECKS = (docs, spoken_lines, list_moods, list_reaction_clips, list_menus, list_climbing, list_strengths, list_rings, list_ring_guard, list_sounds, list_routines, list_panel,
          messages_to_page, messages_to_host, messages_command, messages_panel, settings)


def main():
    if not os.path.isdir(os.path.join(ROOT, 'app')):
        print(f'{ROOT}: no app/ folder, not a checkout of this repo'); return 2
    syntax()
    for check in CHECKS:
        try:
            check()
        except CantCheck as e:
            unchecked.append(f'{check.__name__}: {e}')
    for path, line, text in sorted(problems):
        print(f'{path}:{line}: {text}')
    for text in dict.fromkeys(unchecked):
        print(f'not checked: {text}')
    print(f"== {'FAIL' if problems else 'OK'}: {len(problems)} problem{'' if len(problems) == 1 else 's'}, {len(trees)} Python and {len(pages)} page files read"
          + (f', {len(set(unchecked))} not checked' if unchecked else ''))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
