#!/usr/bin/env python3
"""Her mind (app/alice/mind/) without a network, without a cost and without the mouse. Your real keys are never looked at: the
test has its own config and state folders, made-up keys and a pretend Cloudflare on this computer.

    python3 tools/mindtest.py            the parts, in a few seconds
    python3 tools/mindtest.py --live     also a copy of her that nobody sees (start it with heavy.sh when others are at work):
                                         first with the pretend mind, then with the pretend Cloudflare and everything that can go wrong

1. The 200 a day and the free neurons: counted before sending, over a restart, with several copies at once, a damaged file, a clock turned back.
2. The tool: compared with act.js, and what the model may not do with it.
3. A conversation with the pretend mind, which refuses what a real service could refuse; the size of a request.
4. The HTTPS part against the pretend Cloudflare: the request, errors, slow and broken answers; the keys and the address are in no
   message and no log."""
import argparse, http.client, http.server, json, multiprocessing, os, re, socket, subprocess, sys, tempfile, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix='alice-mindtest-')
os.environ['XDG_CONFIG_HOME'], os.environ['XDG_STATE_HOME'] = os.path.join(TMP, 'config'), os.path.join(TMP, 'state')
sys.path[:0] = [os.path.join(ROOT, 'app'), os.path.join(ROOT, 'tools')]
from alice.mind import mind, providers, tools  # noqa: E402
from alice.mind.budget import CAP, Budget, Spent  # noqa: E402
from alice.mind.talk import MOST, ROUNDS, Talk  # noqa: E402

ID, KEY = 'abad1dea' * 4, 'test-token-QUOKKA-0815'
MARK = 'ZEBRA-7731'
FREE = providers.Cloudflare.FREE
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f'   ({detail})' if detail != '' else ''), flush=True)


def spec():
    """what the page sends, asked from act.js itself"""
    js = "import(process.argv[1]).then((m) => console.log(JSON.stringify({ actions: m.ACTIONS, values: m.VALUES, moods: m.MOODS })))"
    return tools.usable(json.loads(subprocess.run(['node', '-e', js, os.path.join(ROOT, 'app/web/js/act.js')], capture_output=True, text=True, check=True).stdout))


def raises(fn, kind):
    try:
        fn()
    except kind as e:
        return e
    return None


def spend(path, n, q):
    b, got = Budget(path), 0
    for _ in range(n):
        try:
            b.take('cloudflare'); got += 1
        except Spent:
            pass
    q.put(got)


def budget():
    print('1. 200 a day, and the free neurons')
    path = os.path.join(TMP, 'n', 'count.json')
    q, ps = multiprocessing.Queue(), []
    for _ in range(4):
        ps.append(multiprocessing.Process(target=spend, args=(path, 80, q))); ps[-1].start()
    got = sum(q.get() for _ in ps)
    [p.join() for p in ps]
    check('four copies at once ask 320 times: 200 go through', got == CAP == 200, got)
    e = raises(lambda: Budget(path).take('cloudflare'), Spent)
    check('a restart gives nothing new', e and e.out, e)
    check('the pretend mind has a count of its own', not raises(lambda: Budget(path).take('fake'), Spent))
    day = ['2031-01-02']
    b = Budget(os.path.join(TMP, 'n', 'days.json'), today=lambda: day[0])
    [b.take('cloudflare') for _ in range(CAP)]
    day[0] = '2031-01-01'
    check('the clock turned back: still none left', raises(lambda: b.take('cloudflare'), Spent))
    day[0] = '2031-01-03'
    check('the next day: the chat box shows a full day at once', b.view('cloudflare', FREE) == {'requests': 0, 'cap': CAP, 'free': FREE, 'left': FREE}, b.view('cloudflare', FREE))
    check('... and she may ask again', not raises(lambda: b.take('cloudflare'), Spent) and b.view('cloudflare')['requests'] == 1)
    b = Budget(os.path.join(TMP, 'n', 'neurons.json')); n = 0
    while not raises(lambda: b.take('cloudflare', 300, FREE), Spent):
        n += 1
    check('the free neurons stop it too, before they are passed', n == 33 and b.view('cloudflare', FREE)['left'] == 100, (n, b.view('cloudflare', FREE)))
    b.settle('cloudflare', -250)
    check('what was not used is given back', b.view('cloudflare', FREE)['left'] == 350)
    b.settle('cloudflare', out=True)
    check("Cloudflare says it is used up: 0 left, also after a restart", Budget(b.path).view('cloudflare', FREE)['left'] == 0)
    now = time.time(); utc = time.strftime('%Y-%m-%d', time.gmtime(now))
    check("the day is Cloudflare's (UTC)", b.day == utc, b.day)
    for bad in ('', '{"day": "2031-01-03"}', '{"day": "2031-01-03", "by": {"cloudflare": {"requests": -5, "neurons": 0, "out": false}}}'):
        with open(path, 'w') as f:
            f.write(bad)
        if not raises(lambda: Budget(path).take('cloudflare'), Spent):
            check('a damaged count: nothing is sent', False, bad); return
    check('a damaged count: nothing is sent', True)
    os.chmod(os.path.dirname(path), 0o500)
    check('a folder that can not be written: nothing is sent', raises(lambda: Budget(os.path.join(os.path.dirname(path), 'new.json')).take('cloudflare'), Spent))
    os.chmod(os.path.dirname(path), 0o700)


def the_tool(sp):
    print('2. The tool, against act.js')
    t = tools.tool(sp)['function']
    props = t['parameters']['properties']
    acts = props['action']['enum']
    check('every action of act.js, nothing more (`say` is the tool\'s own field)', sorted([*acts, 'say']) == sorted(sp['actions']) and 'say' in props, len(acts))
    check('every mood of act.js, and neutral', props['mood']['enum'] == [*sp['moods'], 'neutral'], len(sp['moods']))
    left_out = {'clip', 'text', 'line', 'surface'}
    check('every option but clip (picked by code), text and line (`say`), surface (as `to`)', set(props) - {'say', 'mood', 'action'} == {o for v in sp['actions'].values() for o in v} - left_out)
    check('fixed words and brackets as in act.js', all(props[o]['enum'] == sp['values'][o] for o in ('dir', 'route', 'how')) and
          all(f"- {k}: " in t['description'] and all(o in left_out or re.search(rf'- {k}: .*\[.*\b{o}\b.*\]', t['description']) for o in v) for k, v in sp['actions'].items() if k != 'say'))
    check('every action is explained', set(acts) == set(tools.WHAT), set(acts) ^ set(tools.WHAT))
    window = lambda n: 'org.example.Editor' if n == 'editor' else None
    o = lambda **kw: tools.orders(sp, kw, window)
    check('words, face and movement in one', o(say='Hi', mood='happy', action='climb', to='editor') == ('Hi', [('set_mood', {'name': 'happy'}), ('climb', {'to': 'org.example.Editor'})], None))
    check('go_to: the place under its own name', o(action='go_to', to='BAR')[1] == [('go_to', {'surface': 'bar'})])
    check('look into a corner', o(action='look', at='top_right')[1] == [('look', {'at': 'top_right'})])
    app = ['shell', 'open_file', 'timer', 'alarm', 'settings', 'hide', 'show', 'picture', 'bigscreen', 'preview_sound', 'pause', 'chat', 'focus']
    bad = [o(action='rm -rf'), o(action='say', text='x'), o(action='climb', to=MARK), o(action='dance', clip='x'), o(action='dance', command='ls'), o(mood='evil'),
           o(action='sit', seconds={'a': 1}), o(to='bar'), tools.orders(sp, 'sit', window), o(say=['x']), *(o(action=a) for a in app)]
    check('what it may not do is refused (also the app\'s own commands: timer, settings, hide, ...)', all(b[2] and not b[1] for b in bad), [b[2] for b in bad if not b[2]])
    check('... without repeating a place it made up', MARK not in bad[2][2])


class Run:
    """a conversation without her: what was said, what she was told to do"""
    def __init__(self, sp, provider, act=None, name='talk.json', who='You are a test.'):
        self.said, self.did, self.log, self.slept = [], [], [], []
        self.budget = Budget(os.path.join(TMP, name))
        self.talk = Talk(provider, self.budget, sp, who, act or (lambda w, o: self.did.append((w, o))), lambda n: None,
                         lambda who, t: self.said.append((who, t)), lambda **kw: self.log.append(kw), self.slept.append)


class Script:
    """a provider that says what it is told to, one after the other"""
    name, FREE = 'fake', None

    def __init__(self, *answers):
        self.answers, self.bodies = list(answers), []

    def ready(self):
        pass

    def cost(self, a, b):
        return providers.Cloudflare.cost(providers.Cloudflare, a, b)

    def ask(self, messages, tool, may_act=True):
        providers.Fake.check(messages)
        self.bodies.append((json.loads(json.dumps(messages)), may_act, providers.tokens(messages, tool)))
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


def words(text, stop='done'):
    return providers.Answer(text, None, stop, (1000, 100))


def calls(name='act', given=None, stop='done', **kw):
    return providers.Answer('', (name, given if given is not None else json.dumps(kw)), stop, (1000, 100))


def talking(sp):
    print('3. A conversation')
    fake = providers.Fake()
    r = Run(sp, fake)
    r.talk.say('please wave', 'It is 10:00 (morning).')
    check('she answers and moves, with one request', r.said == [('she', 'Hi hi! *waves*')] and [d[0] for d in r.did] == ['set_mood', 'greet'] and fake.n == 1, (r.said, r.did))
    r.talk.say('dance!'); r.talk.say('what is this')
    check('the results go along with your next message', fake.n == 3 and r.said[-1][0] == 'she')
    r.talk.say('go nowhere please')
    check('a place that does not exist: she hears why and says so', fake.n == 5 and r.said[-1] == ('she', "Hm, that doesn't work here."), r.said[-1])
    s = Script(calls(action='climb'), words('oh well')); no = Run(sp, s, act=lambda w, o: 'climb: nothing to climb', name='b.json')
    no.talk.say('climb')
    check('her body refuses: the reason reaches the model', 'nothing to climb' in s.bodies[1][0][-1]['content'] and no.said == [('she', 'oh well')])
    s = Script(calls(action='climb', to='nowhere', say='x' * 900)); r = Run(sp, s, name='c.json')
    r.talk.say('x')
    check(f'a model that never stops trying: {ROUNDS} requests, in the last one it can only talk', len(s.bodies) == ROUNDS and [b[1] for b in s.bodies] == [True] * (ROUNDS - 1) + [False] and not r.did, len(s.bodies))
    for what, a in (('an action that does not exist', calls(action='explode')), ('a tool that does not exist', calls('shell', '{"command": "ls"}')), ('broken JSON', calls(given='{"action": "da')),
                    ('no object', calls(given='[1]')), ('nothing in it', calls(given='null'))):
        s = Script(a, words('hm')); r = Run(sp, s, name='c2.json')
        r.talk.say('x')
        check(f'{what}: she does nothing and can say so', not r.did and r.said == [('she', 'hm')] and 'You could not' in s.bodies[1][0][-1]['content'], s.bodies[1][0][-1]['content'][:60])
    r = Run(sp, Script(calls(action='dance', stop='cut')), name='d.json')
    r.talk.say('x')
    check('an answer that was cut off moves nothing', not r.did)
    s = Script(words('no', 'refused'), words('ok')); r = Run(sp, s, name='e.json')
    r.talk.say('x'); r.talk.say('y')
    check('a refusal: a line of ours, and the talk goes on', r.said[0][1].startswith("I'd rather") and r.said[-1] == ('she', 'ok'))
    s = Script(calls(say='hop', action='dance'), words('ok')); r = Run(sp, s, name='f.json')
    r.talk.say('x', newer=lambda: True); r.talk.say('y')
    check('you wrote something new meanwhile: the old order is not done', not r.did and r.said == [('she', 'ok')])
    s = Script(providers.Problem('later', 'http-503', 0.5)); r = Run(sp, s, name='g.json')
    r.talk.say('x')
    check('a hiccup: one more try, both counted', len(s.bodies) == 2 == r.budget.view('fake')['requests'] and r.slept == [0.5] and r.said == [('note', 'later')] and not r.talk.turns)
    s = Script(providers.Problem('slow', 'timeout', unknown=True)); r = Run(sp, s, name='h.json')
    r.talk.say('x')
    full = r.budget.seen['fake']['neurons']
    check('no answer in time: not sent twice, counted in full', len(s.bodies) == 1 and full > 300 * providers.Cloudflare.OUT, full)
    s = Script(words('ok')); r = Run(sp, s, name='i.json')
    [r.budget.take('fake') for _ in range(CAP)]
    r.talk.say('x')
    check('201: not sent, and she says so in a short line', not s.bodies and r.said[0][0] == 'she' and re.search(r'again after \d\d:\d\d', r.said[0][1]) and len(r.said[0][1]) < 100, r.said)
    r = Run(sp, providers.Fake(), name='j.json')
    r.talk.say(MARK + ' wave')
    check('the log has numbers only', MARK not in json.dumps(r.log) and 'Hi hi' not in json.dumps(r.log), r.log[0])
    who = mind.personality()
    check('the notes in personality.md are not sent', '<!--' not in who and 'made up' not in who and who.startswith('# Alice'), f'{len(who)} characters')

    # the size of a request, with her real character
    s = Script(words('Mm, that sounds nice. ' * 6)); r = Run(sp, s, name='k1.json', who=who)
    fixed = MOST - r.talk.room()
    now = "It is 21:34 (evening). The user is in the app Firefox."
    r.talk.say('Hello, how are you?', now); first = s.bodies[-1][2]
    for i in range(60):
        r.budget = r.talk.budget = Budget(os.path.join(TMP, f'long{i // 50}.json'))
        r.talk.say(f'{i}: ' + 'what do you think about this? ' * (1 + i % 5), now)
    kept, usual = len(r.talk.turns), s.bodies[-1][2]
    check('old exchanges go first, the newest stay', kept > 2 and '59: ' in s.bodies[-1][0][-1]['content'] and '0: what' not in s.bodies[-1][0][1]['content'][:7], f'{kept} kept')
    s.answers[:] = [calls(action='climb', to='nowhere', say='x' * 900)]
    for text in ('x' * 1000, '日本語' * 333, '"\n' * 500):
        r.budget = r.talk.budget = Budget(os.path.join(TMP, 'long9.json'))
        r.talk.say(text, now)
    big = max(b[2] for b in s.bodies)
    check('no request is longer than 2,500 tokens (our count, which is rather high)', big < 2500, f'rules, character and actions {fixed}, first message {first}, a long talk {usual}, the largest {big}')
    day = CAP * providers.Cloudflare.cost(providers.Cloudflare, MOST, providers.MAX_OUT)
    check('200 of the largest requests stay under the free 10,000 neurons: the 200 come first', day < FREE, f'{day:.0f} neurons; one usual request {providers.Cloudflare.cost(providers.Cloudflare, usual, 60):.0f}')
    r = Run(sp, Script(words('ok')), name='k2.json', who='x' * 9000)
    r.talk.say('x')
    check('a personality.md that is too long: she says so, nothing is sent', 'too long' in r.said[0][1] and not r.talk.provider.bodies)


class PretendCloudflare:
    """Answers on 127.0.0.1 like Cloudflare's address for chat, by its plan or by a word in your message."""
    GOOD = {'id': 'x', 'object': 'chat.completion', 'model': 'x', 'usage': {'prompt_tokens': 1500, 'completion_tokens': 40, 'total_tokens': 1540}}

    def __init__(self):
        me = self
        self.seen, self.plan, self.let_go = [], [], threading.Event()

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['content-length'])))
                me.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                status, out, *how = me.plan.pop(0) if me.plan else me.by_word(body)
                if 'slow' in how:
                    me.let_go.wait(20); return
                raw = out if isinstance(out, bytes) else json.dumps(out).encode()
                self.send_response(status)
                if 'redirect' in how:
                    self.send_header('location', 'http://127.0.0.1:9/')
                self.send_header('content-length', str(len(raw))); self.end_headers()
                if 'half' in how:
                    self.wfile.write(raw[:20]); return
                try:
                    for i in range(0, len(raw), 1 if 'drip' in how else len(raw) or 1):
                        self.wfile.write(raw[i:i + (1 if 'drip' in how else len(raw))]); self.wfile.flush()
                        if 'drip' in how and me.let_go.wait(0.2):
                            return
                except OSError:
                    pass

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.srv.daemon_threads = True
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def words(self, text, stop='stop'):
        return {**self.GOOD, 'choices': [{'index': 0, 'finish_reason': stop, 'message': {'role': 'assistant', 'content': text}}]}

    def call(self, name='act', **kw):
        return {**self.GOOD, 'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'chatcmpl-tool-1', 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(kw)}}]}}]}

    def error(self, code, account=ID):
        """with everything in it that must not get out"""
        return {'success': False, 'result': None, 'messages': [], 'errors': [{'code': code, 'message': f'{KEY} {MARK} /accounts/{account}/ai'}]}

    def by_word(self, body):
        last = body['messages'][-1]
        if last['role'] == 'tool':
            return 200, self.words("Hm, I can't do that.")
        t = last['content'].split('</situation>')[-1]
        for word, answer in (('wave', (200, self.call(action='greet', mood='happy', say='Hi!'))), ('slowly', (200, b'', 'slow')), ('drip', (200, self.words('x'), 'drip')),
                             ('limit', (429, self.error(3036))), ('wrong key', (401, self.error(10000))), ('broken', (200, b'<html>')), ('explode', (200, self.call(action='explode')))):
            if word in t:
                return answer
        return 200, self.words('Mm, nice.')

    def stop(self):
        self.let_go.set(); self.srv.shutdown(); self.srv.server_close()


def keys(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)
    os.chmod(path, mode)


KEYS = f'# mine\nOTHER=1\n{providers.ACCOUNT}={ID}\nexport {providers.TOKEN}="{KEY}"\n'


def https(sp):
    print('4. The HTTPS part, against a pretend Cloudflare on this computer')
    srv = PretendCloudflare()
    seen, plan = srv.seen, srv.plan
    path = os.path.join(TMP, 'k', 'secrets.env')
    c = providers.Cloudflare(path, connect=lambda: http.client.HTTPConnection('127.0.0.1', srv.port, timeout=3), total_s=1.5)
    r = Run(sp, c, name='k.json')
    view = lambda: r.budget.view('cloudflare', FREE)
    for name, text, mode, want in (('no file', None, 0, 'No Cloudflare keys'), ('a file others can read', KEYS, 0o644, 'chmod 600'), ('one line missing', KEYS.replace(providers.TOKEN, 'X'), 0o600, providers.TOKEN),
                                   ('an account id with something else in it', KEYS.replace(ID, ID[:-4] + '/../'), 0o600, 'account id'), ('a token with a letter that can not be', KEYS.replace(KEY, KEY + 'é'), 0o600, 'can not be in a token')):
        if text:
            keys(path, text, mode)
        r.talk.say('x')
        check(f'keys, {name}: nothing sent, nothing counted', not seen and view()['requests'] == 0 and want in r.said[-1][1], r.said[-1][1].replace(TMP, '…'))
    keys(path, KEYS)
    plan[:] = [(200, srv.call(action='greet', mood='happy', say='Hi!'))]
    r.talk.say('x', 'It is 10:00 (morning).')
    where, h, b = seen[0]
    check('the request is as the docs say', where == f'/client/v4/accounts/{ID}/ai/v1/chat/completions' and h['authorization'] == f'Bearer {KEY}' and b['model'] == '@cf/google/gemma-4-26b-a4b-it'
          and b['chat_template_kwargs'] == {'enable_thinking': False} and b['max_completion_tokens'] == 300 and b['tools'][0]['type'] == 'function' and [m['role'] for m in b['messages']] == ['system', 'user'], sorted(b))
    check('she waves and says it', [d[0] for d in r.did] == ['set_mood', 'greet'] and r.said[-1] == ('she', 'Hi!'))
    used = 1500 * 9091 / 1e6 + 40 * 27273 / 1e6
    check('what it used is counted from its tokens', abs(FREE - r.budget.seen['cloudflare']['neurons'] - (FREE - used)) < 0.01, f'{used:.2f} neurons; left {view()["left"]}')
    err = srv.error
    for name, answers, tries, want in (
            ("today's free amount is used up (3036)", [(429, err(3036))], 1, 'I can chat again after'), ('the same as 4006', [(429, err(4006))], 1, 'I can chat again after'),
            ('... and it goes on after that', [(200, srv.words('Hello'))], 1, 'Hello'),
            ('full (3040), then fine', [(429, err(3040)), (200, srv.words('Hello'))], 2, 'Hello'), ('503 twice', [(503, b'x'), (503, b'x')], 2, '503'),
            ('wrong key', [(401, err(10000))], 1, 'does not accept the keys'), ('wrong account', [(404, err(7003))], 1, 'does not accept the keys'),
            ('the model costs money now (5035)', [(403, err(5035))], 1, 'paid plan'), ('the model is gone', [(410, err(5028))], 1, 'any more'),
            ('too many at once', [(429, {'error': {'message': KEY, 'code': None}})], 1, '429'), ('a redirect is not followed', [(307, b'', 'redirect')], 1, '307'),
            ('no JSON', [(200, b'<html>')], 1, 'makes no sense'), ('JSON of another shape', [(200, {'choices': [{'message': 7}]})], 1, 'makes no sense'), ('no choices', [(200, {'choices': []})], 1, 'makes no sense'),
            ('an answer that breaks off', [(200, srv.words('Hello'), 'half')], 1, 'broke off'), ('no answer', [(200, b'', 'slow')], 1, 'took too long'), ('an answer that drips in', [(200, srv.words('Hello'), 'drip')], 1, 'took too long'),
            ('empty', [(200, srv.words(''))], 1, 'nothing to say'), ('no token numbers in it', [(200, {k: v for k, v in srv.words('Hello').items() if k != 'usage'})], 1, 'Hello'),
            ('marks of the model left in it', [(200, srv.words('<|channel>thought\nhm<channel|>Hello<|tool_call>call:act{}'))], 1, 'Hello')):
        plan[:] = answers; n, before, t = len(seen), view()['requests'], time.time()
        had = r.budget.seen['cloudflare']['neurons']
        r.talk.say('x')
        check(name, len(seen) - n == tries == view()['requests'] - before and not plan and want in r.said[-1][1] and '<' not in r.said[-1][1] and time.time() - t < 2.5
              and (r.budget.seen['cloudflare']['neurons'] > had), f'{r.said[-1][0]}: {r.said[-1][1]}')
        if '4006' in name:
            check('... the chat box shows 0 left', view()['left'] == 0)
    srv.stop()
    r.talk.say('x')
    check('offline', 'can not be reached' in r.said[-1][1], r.said[-1][1])
    txt = json.dumps([r.said, r.log, r.talk.report]) + ''.join(open(os.path.join(TMP, f)).read() for f in os.listdir(TMP) if f.endswith('.json'))
    check('the token, the account id, the address and the text of errors are in no message, log line or count', not any(x in txt for x in (KEY, ID, MARK, '/accounts/', 'api.cloudflare.com', 'Bearer')), f'{len(txt)} characters searched')
    src = open(providers.__file__).read()
    check('only one address in the code', re.findall(r'HTTPSConnection\((\w+)', src) == ['HOST'] and providers.HOST == 'api.cloudflare.com')


def live(a):
    import lifetest
    from lifetest import events, now_t, run, wait_for
    out = os.path.join(ROOT, 'spike', 'results', 'mindtest')
    lifetest.OUT, lifetest.LOG, lifetest.SETTINGS = out, os.path.join(out, 'alice.jsonl'), os.path.join(out, 'settings.toml')
    srv = PretendCloudflare()
    record = os.path.join(TMP, 'what-you-typed.jsonl')
    keys(os.path.join(TMP, 'config', 'alice', 'secrets.test.env'), KEYS)

    class Life(lifetest.Life):
        env = {'ALICE_GHOST': '1', 'XDG_STATE_HOME': os.environ['XDG_STATE_HOME'], 'XDG_CONFIG_HOME': os.environ['XDG_CONFIG_HOME'],
               'ALICE_MIND_TEST_PORT': str(srv.port), 'ALICE_MIND_RECORD': record}
    L = Life(a)
    L.results = results
    dest = 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', L.unit)

    def call(method, *args):
        return run(['gdbus', 'call', '--session', '--dest', dest, '--object-path', '/dev/alice/Control', '--method', f'dev.alice.Control.{method}', *args], timeout=5).stdout

    def status():
        t = call('Status').strip()
        return json.loads(eval(t)[0]) if t else {}                       # noqa: S307 (gdbus prints a Python tuple)

    def type_(text):
        t = now_t() + 0.0005                     # (after the last line of the log, not with it)
        call('Do', f'chat text="{text}"'); return t

    def minds(t, event):
        return [e for e in events(typ='mind', since=t) if e.get('event') == event]

    def moves(t0, t1):
        """does her body go on? frames drawn in each second of the log between two times"""
        s = [e for e in L.stats(t0) if e['t'] <= t1]
        return len(s) >= max(1, int(t1 - t0) - 1) and all(e['fps'] > 0 for e in s), [e['fps'] for e in s]
    try:
        print('5. A copy of her, unseen, with the pretend mind')
        L.start()
        call('Do', 'test:set mind.provider "fake"')
        check('the pretend mind is on', wait_for(lambda: status().get('mind', {}).get('provider') == 'fake', 5))
        call('Do', 'chat')
        check('the chat box opens: keyboard on demand', wait_for(lambda: status().get('mind', {}).get('open'), 5) and status()['keyboard'] == 'ON_DEMAND', status().get('keyboard'))
        t = type_(f'{MARK} please wave')
        got = wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'greet' and e.get('by') == 'mind'], 10)
        check('"please wave": she waves', got, f"{got[0]['t'] - t:.1f} s" if got else '')
        check('... and says something', wait_for(lambda: events('say', since=t), 3))
        t = type_('go nowhere')
        check('"go nowhere": refused, asked again, answered', wait_for(lambda: len(minds(t, 'answered')) == 2, 10) and wait_for(lambda: events('say', since=t), 3))
        t = type_('crash')
        check('no answer: a note, no error', wait_for(lambda: minds(t, 'failed'), 8) and not events(typ='error'))
        wait_for(lambda: not status()['mind']['busy'], 8)

        print('6. The same copy, with the pretend Cloudflare')
        call('Do', 'test:set mind.provider "cloudflare"')
        check('Cloudflare is on; the chat box has what is left', wait_for(lambda: status()['mind']['provider'] == 'cloudflare', 5) and status()['mind']['left'] == FREE, status()['mind'])
        t = type_('please wave again')
        check('"wave": she waves', wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'greet' and e.get('by') == 'mind'], 10))
        check('... and less is left', wait_for(lambda: status()['mind']['left'] < FREE, 5), status()['mind']['left'])
        for text, why in (('answer slowly', 'timeout'), ('let it drip', 'timeout'), ('limit', 'http-429-3036'), ('wrong key', 'http-401-10000'), ('broken', 'broken-answer')):
            wait_for(lambda: not status()['mind']['busy'], 8)
            t = type_(text)
            got = wait_for(lambda: minds(t, 'failed'), 10)
            time.sleep(2.2)                      # (she goes on after it, too)
            ok, frames = moves(t, now_t()) if got else (False, '')
            check(f'{why}: said, not stuck, her body goes on', got and got[0]['why'] == why and ok and wait_for(lambda: not status()['mind']['busy'], 5), f"{got[0]['seconds'] if got else '-'} s, frames per second {frames}")
            if text == 'limit':
                check('... 0 left in the chat box, and she says it herself', status()['mind']['left'] == 0 and wait_for(lambda: events('say', since=t), 3))
        t = type_('explode')
        check('an unknown action: nothing done, she says so', wait_for(lambda: len(minds(t, 'answered')) == 2, 8) and wait_for(lambda: events('say', since=t), 3) and not [e for e in events('brain', since=t) if e.get('by') == 'mind'])
        wait_for(lambda: not status()['mind']['busy'], 8)
        t = type_('answer slowly once more'); time.sleep(1)
        call('Do', 'chat close')
        check('the chat box closed in the middle: the keyboard is given back at once', wait_for(lambda: status().get('keyboard') == 'NONE' and not status()['mind']['open'], 2))
        check('... and she is free again after it', wait_for(lambda: minds(t, 'failed'), 10) and wait_for(lambda: not status()['mind']['busy'], 5))
        t = type_('answer slowly, I hide you'); time.sleep(1)
        call('Do', 'hide'); time.sleep(6.5); call('Do', 'show')
        check('hidden in the middle: she comes back and is free', wait_for(lambda: not status()['mind']['busy'], 8) and minds(t, 'failed'))
        t = type_('please wave, you are back')
        check('... and answers and moves', wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'greet' and e.get('by') == 'mind'], 15))
        srv.stop()
        wait_for(lambda: not status()['mind']['busy'], 8)
        t = type_('is anybody there')
        check('offline: a note', wait_for(lambda: minds(t, 'failed'), 10), (minds(t, 'failed') or [{}])[0].get('why'))
        time.sleep(1)
        s = status()
        check('the main loop never waited', s['stalls'] == 0, f"{s['stalls']} stalls, at most {s['late'] * 1000:.0f} ms late")
        errs = events(typ='error')
        check('no errors', not errs, errs[:2])
        said_status = json.dumps(s)
    finally:
        L.stop(); srv.let_go.set()
    rows = [json.loads(x) for x in open(record, encoding='utf-8')]
    waved = next((x for x in rows if x['you'] == 'please wave again'), {})
    check("the test version's list: what you typed, what she did, how long", waved.get('orders') and waved['first_word_s'] <= waved['total_s'] and os.stat(record).st_mode & 0o777 == 0o600, waved)
    files = [os.path.join(d, f) for top in (out, TMP) for d, _s, fs in os.walk(top) for f in fs if not f.endswith(('.png', '.env')) and os.path.join(d, f) != record]
    txt = ''.join(open(f, errors='replace').read() for f in files)
    check('what you typed is in none of her other files', MARK not in txt and 'please wave' not in txt, f'{len(files)} files, {len(txt) // 1000} kB')
    txt += said_status + open(record).read()
    check('the token, the account id and the address are in none of her files', not any(x in txt for x in (KEY, ID, '/accounts/', 'Bearer ')))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--live', action='store_true')
    p.add_argument('--model', default='models/samples/VRM1_Constraint_Twist_Sample.vrm')
    a = p.parse_args()
    a.sleep_pose, a.films, a.only, a.power = None, False, None, None
    SP = spec()
    budget(); the_tool(SP); talking(SP); https(SP)
    if a.live:
        live(a)
    print(f'{sum(results)} of {len(results)} passed')
    sys.exit(0 if all(results) else 1)
