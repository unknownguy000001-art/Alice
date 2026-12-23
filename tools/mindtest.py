#!/usr/bin/env python3
"""Her mind (app/alice/mind/) without a network, without a cost and without the mouse. Your real keys are never looked at: the
test has its own config and state folders, made-up keys and a pretend Cloudflare on this computer.

    python3 tools/mindtest.py            the parts, in a few seconds
    python3 tools/mindtest.py --live     also a copy of her that nobody sees (start it with heavy.sh when others are at work):
                                         first with the pretend mind, then with the pretend Cloudflare and everything that can go wrong
    python3 tools/mindtest.py --own      with your own ~/.config/alice/personality.md in place of the example; none of its text is printed or
                                         written anywhere (checked). Both must pass

1. The free neurons: counted before sending, over a restart, with several copies at once, a damaged file, a clock turned back; what is kept for talking.
2. The tag for her body: compared with act.js, what the model may not do with it, and that only what she says out loud is said.
3. A conversation with the pretend mind, which refuses what a real service could refuse; the size of a request.
   Then what the code makes sure of whatever the model says: a free choice is always a real move, no announced move without one.
4. The HTTPS part against the pretend Cloudflare: the request, errors, slow and broken answers; the keys and the address are in no
   message and no log."""
import argparse, http.client, http.server, json, multiprocessing, os, random, re, socket, subprocess, sys, tempfile, threading, time, tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWN = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'alice', 'personality.md')      # (only with --own)
TMP = tempfile.mkdtemp(prefix='alice-mindtest-')
os.environ['XDG_CONFIG_HOME'], os.environ['XDG_STATE_HOME'] = os.path.join(TMP, 'config'), os.path.join(TMP, 'state')
sys.path[:0] = [os.path.join(ROOT, 'app'), os.path.join(ROOT, 'tools')]
from alice.mind import apps, character, feel, mind, pad, providers, store, tools  # noqa: E402
from alice.mind.budget import RESERVE, Budget, Spent, own_share  # noqa: E402
from alice.mind.talk import MOST, Talk  # noqa: E402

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
            b.take('cloudflare', 47.5, FREE); got += 1
        except Spent:
            pass
    q.put(got)


def budget():
    print('1. The free neurons of a day')
    path = os.path.join(TMP, 'n', 'count.json')
    q, ps = multiprocessing.Queue(), []
    for _ in range(4):
        ps.append(multiprocessing.Process(target=spend, args=(path, 80, q))); ps[-1].start()
    got = sum(q.get() for _ in ps)
    [p.join() for p in ps]
    check('four copies at once ask 320 times for 47.5: 200 go through', got == 200, got)
    e = raises(lambda: Budget(path).take('cloudflare', 47.5, FREE), Spent)
    check('a restart gives nothing new', e and e.out, e)
    check('the pretend mind has a count of its own', not raises(lambda: Budget(path).take('fake'), Spent))
    day = ['2031-01-02']
    b = Budget(os.path.join(TMP, 'n', 'days.json'), today=lambda: day[0])
    b.take('cloudflare', FREE, FREE)
    day[0] = '2031-01-01'
    check('the clock turned back: still none left', raises(lambda: b.take('cloudflare', 1, FREE), Spent))
    day[0] = '2031-01-03'
    check('the next day: the chat box shows a full day at once', b.view('cloudflare', FREE) == {'requests': 0, 'free': FREE, 'left': FREE}, b.view('cloudflare', FREE))
    check('... and she may ask again', not raises(lambda: b.take('cloudflare'), Spent) and b.view('cloudflare')['requests'] == 1)
    import datetime
    at = lambda h, m=0: own_share(FREE, datetime.datetime(2031, 1, 2, h, m))
    check('her own plans: a little at midnight, half by noon, all but the reserve in the evening', at(0) < at(9) < at(12) < at(21) < at(23) == at(23, 59) == FREE - RESERVE and 0.45 < at(12) / at(23) < 0.65, [round(at(h)) for h in (0, 9, 12, 18, 23)])
    b = Budget(os.path.join(TMP, 'n', 'own.json')); b.take('cloudflare', FREE - RESERVE, FREE)
    check('her share is used up: no plan, but she still answers you', raises(lambda: b.take('cloudflare', 10, FREE, own=True), Spent) and not raises(lambda: b.take('cloudflare', RESERVE - 1, FREE), Spent))
    b = Budget(os.path.join(TMP, 'n', 'neurons.json')); n = 0
    while not raises(lambda: b.take('cloudflare', 300, FREE), Spent):
        n += 1
    check('the free neurons stop it too, before they are passed', n == 31 and b.view('cloudflare', FREE)['left'] == 200, (n, b.view('cloudflare', FREE)))
    b.settle('cloudflare', -250)
    check('what was not used is given back', b.view('cloudflare', FREE)['left'] == 450)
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


def the_tag(sp):
    print('2. The tag in front of her words, against act.js')
    js = "import(process.argv[1]).then((m) => { let got; const a = new m.Act({ log() {}, say(o) { got = o; return true; } }); console.log(JSON.stringify([a.do('say', { text: 'Late.', ja: '遅い。', how: 'teasing, low' }, 'mind'), got])); })"
    got = json.loads(subprocess.run(['node', '-e', js, os.path.join(ROOT, 'app/web/js/act.js')], capture_output=True, text=True, check=True).stdout)
    check('act.js passes a whole line on: subtitle, Japanese, how', got == [{'ok': True}, {'text': 'Late.', 'ja': '遅い。', 'how': 'teasing, low'}], got)
    listed = set(re.findall(r'(?:^|, )(\w+) \(', tools.moves(sp)))
    check("every action of act.js is explained; she is told of all but a few that make no sense in a talk", set(sp['actions']) - {'say'} == set(tools.WHAT) and set(sp['actions']) - listed == {'say', 'rest', 'react', 'wake', 'climbdown', 'wakeup', 'goodmorning'}, len(listed))
    R = lambda w: tools.read(sp, w)
    G = lambda w: ({**{k: v for k, v in R(w)[0].items() if k != 'face'}, 'say': ' '.join(x['en'] for x in R(w)[1])})
    want = {'[greet, happy] Oh.': {'action': 'greet', 'mood': 'happy', 'say': 'Oh.'}, '[climb firefox, smug] Up.': {'action': 'climb', 'to': 'firefox', 'mood': 'smug', 'say': 'Up.'}, '[none, relaxed] Hm.': {'mood': 'relaxed', 'say': 'Hm.'},
            '[go to bar | happy] x': {'action': 'go_to', 'to': 'bar', 'mood': 'happy', 'say': 'x'}, '(wave, embarrassed) H-hi.': {'action': 'greet', 'mood': 'shy', 'say': 'H-hi.'}, '[stroll left] Come.': {'action': 'stroll', 'dir': 'left', 'say': 'Come.'},
            '[look up, sad] Hm.': {'action': 'look', 'at': 'up', 'mood': 'sad', 'say': 'Hm.'}, 'Just words.': {'say': 'Just words.'}, '[dance, sit, happy] Two.': {'action': 'dance', 'mood': 'happy', 'say': 'Two.'}}
    bad = {w: G(w) for w, g in want.items() if G(w) != g}
    check(f'{len(want)} ways to write a tag are understood', not bad, bad)
    check('a fact she wants to keep comes along, and is not said', R('[sit, happy] Tea, then.\n[note: They like tea]')[2] == ['They like tea'] and [x['en'] for x in R('Tea.\n[note: They like tea]')[1]] == ['Tea.'])
    check('examples written as calls (older personality files) become tags', tools.as_tags('You: act(action="lean", mood="relaxed", say="Rain. You\'re wrong.")') == "You: [lean, relaxed] en: Rain. You're wrong.")
    L = lambda ja, en, how='': {'ja': ja, 'en': en, 'how': how}
    two = '[lean, smug]\nja: 遅い。 | en: Late. | how: teasing, low\nja: 座って。 | en: Sit. | how: [soft giggle]'
    ways = {two: [L('遅い。', 'Late.', 'teasing, low'), L('座って。', 'Sit.', 'soft giggle')], 'ja: ばか。\nen: Dummy.\nhow: soft': [L('ばか。', 'Dummy.', 'soft')], '**JA**: ばか | **EN**: Dummy: you': [L('ばか', 'Dummy: you')], '[none, shy] ばか。': [L('ばか。', '')],
            'en: Only this.': [L('', 'Only this.')], 'ja: Hello | how: soft': [L('', 'Hello', 'soft')], 'ja: （ため息）もう。 | en: (sigh) Geez.': [L('もう。', 'Geez.')], 'ja：はい。 | en： Yes. | how： calm': [L('はい。', 'Yes.', 'calm')], 'ja: | en: | how: x': []}
    bad = {w: R(w)[1] for w, g in ways.items() if R(w)[1] != g}
    check(f'Japanese, subtitle, how: {len(ways)} ways a model writes them, also with a part missing', not bad, bad)
    grow = [len(tools.read(sp, two[:i], last=False)[1]) for i in range(len(two) + 1)]
    check('while it is still being written: a line counts as soon as it is whole, the last one not before the end', grow == sorted(grow) and grow[-1] == 1 and grow.index(1) <= two.index('ja: 座') + 4 and all(tools.read(sp, two[:i], last=False)[1] in ([], ways[two][:1]) for i in range(len(two))), grow.index(1))
    check('every face the parts agreed on becomes one she has', all(tools.face(sp, f) in (*sp['moods'], 'neutral') for f in tools.FACES) and tools.face({**sp, 'moods': ['smug']}, 'cocky') == 'smug')
    say = {'(sigh) Fine.': 'Fine.', "*looks away* I-It's nothing.": "I-It's nothing.", 'You *really* did that?': 'You really did that?', 'Fine (not that I care).': 'Fine (not that I care).', '(sighs softly) Okay, (hopefully) yes': 'Okay, (hopefully) yes',
           '*crosses her arms and looks to the side* Hmph.': 'Hmph.', 'It works (humans are odd).': 'It works (humans are odd).', '(turns out I was wrong) Hm.': '(turns out I was wrong) Hm.', 'Hm. _sighs_ Okay.': 'Hm. Okay.', '[sit, happy] Hey.': 'Hey.',
           '**No.** Absolutely not.': 'No. Absolutely not.', 'Well... *blushes*': 'Well...', '"Hello there."': 'Hello there.', '(a long pause) Right.': 'Right.', '(she blushes) Wh-what?': 'Wh-what?', '2 * 3 * 4 = 24': '2 * 3 * 4 = 24', '（ため息）もう。': 'もう。',
           '(looks at you) (sigh)': '', 'I <3 you': 'I <3 you', 'Hm. [sit, hap': 'Hm.', '*giggles* Hi there *waves*': 'Hi there', '(laughing) No!': 'No!', '(whispers) Come here.': 'Come here.', 'So... (glances at the window) it rains.': 'So... it rains.'}
    bad = {w: tools.spoken_part(w) for w, g in say.items() if tools.spoken_part(w) != g}
    check(f'only what she says out loud is said: {len(say)} texts with (sigh), *looks away* and tags', not bad, bad)
    good, raw = '[teasing, amused]ねえ、[soft breathy chuckle]また同じ。<soft>だめなの？</soft>', lambda ja: R(f'[none, smug]\nja: {ja} | en: [pause]Hey <soft>you.</soft> | how: <soft> low')[1]
    broken = ('[teasing, amused]ねえ、[soft inhale また。', 'ねえ、soft inhale]また。', '<soft>ねえ、また。', 'ねえ、また。</soft>', 'ねえ、<soft また。', '[pause][soft inhale]ねえ、また。', '[note]ねえ、<whisper>また。</soft>', 'ねえ、（ため息）また。[soft inh', '<<soft>>ねえ、[[pause]]また。', 'ねえ、<b>また。</b><so')
    x = raw(good)[0]
    check('tags for her voice: the subtitle, the Japanese and how are plain, `aloud` has them', x == {'ja': 'ねえ、また同じ。だめなの？', 'en': 'Hey you.', 'how': x['how'], 'aloud': good} and '<' not in x['how'], x)
    got = [raw(b) for b in broken]
    check(f'{len(broken)} broken ones: the words stay, no bracket is left, `aloud` has the same words and only whole tags', all(g[0]['ja'] == 'ねえ、また。' and tools.aloud(g[0].get('aloud', ''))[0] in ('', 'ねえ、また。') and '][' not in g[0].get('aloud', '') for g in got), got)
    from alice.mind import store
    st, name = store.Store(os.path.join(TMP, 'data', 'memory-tags.db')), 'tags.json'
    for b in (good, *broken):
        r = Run(sp, Script(words(f'[none, smug]\nja: {b} | en: Hey [pause you. | how: [low\n[note: They like <soft>tea</soft>]')), name=name, store=st); r.talk.say('i like tea')
    __import__('alice.mind.diary', fromlist=['x']).Diary.add_jokes(st, ['the <soft>burnt</soft> [pause]lasagna'], 'burnt lasagna')
    texts = [t for c in st.chats() for t in c[2:]] + [f[1] for f in st.facts()] + [j[1] for j in st.jokes()]
    check('... and none reaches her memory (talks, facts, jokes); the model gets its own tags back', len(texts) > 12 and not any(c in t for t in texts for c in '[]<>') and tools.aloud(good)[1] == good, texts[-3:])
    window = lambda n: 'org.example.Editor' if n == 'editor' else None
    o = lambda **kw: tools.orders(sp, kw, window)
    check('words, face and movement in one', o(mood='happy', action='climb', to='editor') == ([('set_mood', {'name': 'happy'}), ('climb', {'to': 'org.example.Editor'})], None))
    check('go_to: the place under its own name', o(action='go_to', to='BAR')[0] == [('go_to', {'surface': 'bar'})])
    check('look into a corner', o(action='look', at='top_right')[0] == [('look', {'at': 'top_right'})])
    app = ['shell', 'open_file', 'timer', 'alarm', 'settings', 'hide', 'show', 'picture', 'bigscreen', 'preview_sound', 'pause', 'chat', 'focus']
    bad = [o(action='rm -rf'), o(action='say', text='x'), o(action='climb', to=MARK), tools.orders(sp, 'sit', window), *(o(action=a) for a in app)]
    check('what it may not do is refused (also the app\'s own commands: timer, settings, hide, ...)', all(b[1] and not b[0] for b in bad), [b for b in bad if not b[1]])
    check('an option that a move does not take is left out, never passed on', o(action='dance', command='ls', clip='x') == ([('dance', {})], None) and o(action='sit', seconds={'a': 1})[0] == [('sit', {})]
          and o(action='visit', to='active', seconds=10)[0] == [('visit', {'seconds': 10})])
    check('a face she does not have, a place to look that is none: the rest stays', o(mood='curious') == ([], None) and o(action='look', at='the user') == ([('look', {'at': 'you'})], None))
    check('visit somewhere else is a go_to', o(action='visit', to='bar')[0] == [('go_to', {'surface': 'bar'})])
    check('a move that is not possible now is refused', tools.orders(sp, {'action': 'jump'}, window, ['dance'])[1] == 'jump is not possible right now; possible: dance')
    check('... without repeating a place it made up', MARK not in bad[2][1])


class Run:
    """a conversation without her: what was said, what she was told to do"""
    def __init__(self, sp, provider, act=None, name='talk.json', who='You are a test.', store=None):
        self.said, self.did, self.log, self.slept, self.lines = [], [], [], [], []       # (said: the English of her lines)
        def tell(who, t):
            self.lines += [t] if who == 'she' else []
            self.said.append((who, t['en'] if who == 'she' else t))
        self.budget = Budget(os.path.join(TMP, name))
        self.talk = Talk(provider, self.budget, sp, who, act or (lambda w, o: self.did.append((w, o))), lambda n: None,
                         tell, lambda **kw: self.log.append(kw), self.slept.append, store=store)


class Script:
    """a provider that says what it is told to, one after the other"""
    name, FREE = 'fake', None

    def __init__(self, *answers):
        self.answers, self.bodies = list(answers), []

    def ready(self):
        pass

    def cost(self, a, b):
        return providers.Cloudflare.cost(providers.Cloudflare, a, b)

    def ask(self, messages, tool=None, how='may', on_text=None):
        providers.Fake.check(messages)
        self.bodies.append((json.loads(json.dumps(messages)), how, providers.tokens(messages)))
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


def words(text, stop='done'):
    return providers.Answer(text, None, stop, (1000, 100))




def talking(sp):
    print('3. A conversation')
    fake = providers.Fake()
    r = Run(sp, fake)
    r.talk.say('please wave', 'It is 10:00 (morning).')
    check('she answers and moves, with one request', r.said == [('she', 'Hi hi!'), ('she', 'You took your time.')] and [d[0] for d in r.did] == ['set_mood', 'greet'] and fake.n == 1, (r.said, r.did))
    check('each line has Japanese, a subtitle and how it sounds', all(tools.is_ja(x['ja']) and x['en'] and x['how'] for x in r.lines), r.lines)
    r.talk.say('dance!'); r.talk.say('what is this')
    check('the results go along with your next message', fake.n == 3 and r.said[-1][0] == 'she')
    r.did.clear()
    r.talk.say('go nowhere please')
    check('a place that does not exist: no move, one request, her words stay', fake.n == 4 and r.said[-1] == ('she', 'Off I go!') and [d[0] for d in r.did] == ['set_mood'], (r.said[-1], r.did))
    no = Run(sp, Script(words('[climb, happy] I climb up there!')), act=lambda w, o: None if w == 'set_mood' else 'climb: nothing to climb', name='b.json')
    no.talk.say('climb')
    check('her body refuses, and her words are about that move: she says something else', no.said == [('she', "Not right now. Later, okay?")], no.said)
    for what, a in (('an action that does not exist', '[explode, happy] hm'), ('a command', '[shell ls, happy] hm'), ('a broken tag', '[da hm'), ('JSON', '{"action": "dance"} hm'), ('an old call', 'act(action="shell", say="hm")')):
        r = Run(sp, Script(words(a)), name='c2.json')
        r.talk.say('x')
        check(f'{what}: she makes no move', not [d for d in r.did if d[0] != 'set_mood'] and all(x[1] == 'hm' for x in r.said if x[0] == 'she'), (r.said, r.did))
    r = Run(sp, Script(words('[none, happy] One. Two is lon', stop='cut')), name='d.json')
    r.talk.say('x')
    check('an answer that was cut off: up to its last whole sentence', r.said == [('she', 'One.')], r.said)
    s = Script(words('no', 'refused'), words('ok')); r = Run(sp, s, name='e.json')
    r.talk.say('x'); r.talk.say('y')
    check('a refusal: a line of ours, and the talk goes on', r.said[0][1].startswith("I'd rather") and r.said[-1] == ('she', 'ok'))
    s = Script(words('[dance, happy] hop'), words('ok')); r = Run(sp, s, name='f.json')
    r.talk.say('x', newer=lambda: True); r.talk.say('y')
    check('you wrote something new meanwhile: the old order is not done', not r.did and r.said == [('she', 'ok')])
    s = Script(providers.Problem('later', 'http-503', 0.5)); r = Run(sp, s, name='g.json')
    r.talk.say('x')
    check('a hiccup: one more try, both counted', len(s.bodies) == 2 == r.budget.view('fake')['requests'] and r.slept == [0.5] and [x[0] for x in r.said] == ['she'] and not r.talk.turns)
    s = Script(providers.Problem('slow', 'timeout', unknown=True)); r = Run(sp, s, name='h.json')
    r.talk.say('x')
    full = r.budget.seen['fake']['neurons']
    check('no answer in time: not sent twice, counted in full', len(s.bodies) == 1 and full > 300 * providers.Cloudflare.OUT, full)
    s = Script(words('ok')); r = Run(sp, s, name='i.json')
    s.FREE = FREE; r.budget.take('fake', FREE, FREE)
    r.talk.say('x')
    check('nothing left for today: not sent; a small move, a small sound, not a word about it', not s.bodies and len(r.said) == 1 and r.lines and r.lines[0]['ja'] and len(r.did) == 1 and not r.talk.turns, (r.said, r.did))
    r = Run(sp, providers.Fake(), name='j.json')
    r.talk.say(MARK + ' wave')
    check('the log has numbers only', MARK not in json.dumps(r.log) and 'Hi hi' not in json.dumps(r.log), r.log[0])
    who = character.text(WHO)
    check('the notes in personality.md are not sent', '<!--' not in who and 'made up' not in who and who.startswith('# '), f'{len(who)} characters')

    # the size of a request, with her real character
    s = Script(words('Mm, that sounds nice. ' * 6)); r = Run(sp, s, name='k1.json', who=who)
    fixed, parts = MOST - r.talk.room(), [providers.tokens(x) for x in (__import__('alice.mind.talk', fromlist=['x']).RULES + tools.moves(sp), who)]
    now = "It is 21:34 (evening). The user is in the app Firefox."
    r.talk.say('Hello, how are you?', now); first = s.bodies[-1][2]
    for i in range(60):
        r.budget = r.talk.budget = Budget(os.path.join(TMP, f'long{i // 50}.json'))
        r.talk.say(f'{i}: ' + 'what do you think about this? ' * (1 + i % 5), now)
    kept, usual = len(r.talk.turns), s.bodies[-1][2]
    check('old exchanges go first, at least the last 3 stay', kept >= 3 and '59: ' in s.bodies[-1][0][-1]['content'] and '0: what' not in s.bodies[-1][0][1]['content'][:7], f'{kept} kept')
    s.answers[:] = [words('[climb, happy] ' + 'x' * 900)]
    for text in ('x' * 1000, '日本語' * 333, '"\n' * 500):
        r.budget = r.talk.budget = Budget(os.path.join(TMP, 'long9.json'))
        r.talk.say(text, now)
    big = max(b[2] for b in s.bodies)
    check('no request is longer than 3,850 tokens (our count, which is rather high)', big < 3850, f'rules and moves {parts[0]}, character with its examples {parts[1]}: together {fixed}; first message {first}, a long talk {usual}, the largest {big}')
    r = Run(sp, Script(words('ok')), name='k2.json', who='x' * 14000)
    r.talk.say('x')
    check('a personality.md that is too long: she says so, nothing is sent', 'too long' in r.said[0][1] and not r.talk.provider.bodies)


FREE_WAYS = ('Do whatever you feel like', 'do what you want', "it's up to you", 'surprise me', 'your choice', 'anything you like, really', "I'll let you decide", 'just do your thing', 'do something fun', 'go wild',
             'whatever, you choose', 'be yourself', 'do as you please, Alice!', 'show me something', 'mach was du willst', 'Mach einfach irgendwas', 'überrasch mich', 'worauf du Lust hast', 'fais ce que tu veux', 'comme tu veux',
             'à toi de choisir', 'haz lo que quieras', 'sorpréndeme', 'fai quello che vuoi', 'faça o que quiser', 'doe maar iets', 'rób co chcesz', 'делай что хочешь', '好きなことをして', 'なんでもいいよ', '随便你', '마음대로 해', 'اعملي ما تشائين')
NOT_FREE = ('hello', 'how are you', 'what do you like?', 'terminal ?', 'no', 'good night', 'wie geht es dir?', 'I had a long day', 'can you guess my favourite number', 'tell me about you')


def alice(sp):
    print('3b. She is Alice: what the code makes sure of')
    can = [a for a in sp['actions'] if a not in ('say', 'jump', 'visit', 'hang', 'lie', 'wake', 'climbdown')]
    raw = {'can': can, 'own': can, 'why': {'jump': 'there is no window in reach', 'visit': 'the window they use has no free top edge'}, 'energy': 0.8, 'boredom': 0.2, 'night': False, 'pose': 'stand', 'on': 'floor', 'asleep': False}
    body = lambda **kw: feel.usable({**raw, **kw}, sp['actions'])
    check('free choice: these wordings are understood', all(map(feel.left_to_her, FREE_WAYS)), [w for w in FREE_WAYS if not feel.left_to_her(w)] or f'{len(FREE_WAYS)} in 13 languages')
    check('... and these are something else', not any(map(feel.left_to_her, NOT_FREE)), [w for w in NOT_FREE if feel.left_to_her(w)])
    yes, no = ("ugh i'm so tired", 'i had a really bad day', "i can't sleep", 'bin total müde', '疲れた'), ("i'm not tired", "i'm tired of this app", 'good day!', 'i won')
    check('worn out or sad: she is told to be soft', all(map(feel.worn, yes)) and not any(map(feel.worn, no)), [w for w in yes if not feel.worn(w)] + [w for w in no if feel.worn(w)])
    lazy = {'only words': words('Mm, let me think about that.'), 'nothing': words(''), 'a tag without a move': words('[none, happy] Hmm~'), 'a move she can not do now': words('[jump, happy] Hop!'),
            'a look': words('[look, happy] Hm?'), 'broken': words('[dan'), 'cut off': words('[none, happy] Let me', 'cut'), 'refused': words('', 'refused'), 'no network': providers.Problem('x', 'OSError')}
    bad, n = [], 0
    for how, a in lazy.items():
        r = Run(sp, Script(a), name='free.json')
        for w in FREE_WAYS:
            r.budget = r.talk.budget = Budget(os.path.join(TMP, f'free{n // 90}.json')); r.did.clear(); n += 1
            r.talk.say(w, body=body(energy=(n % 10) / 10, boredom=(n % 7) / 7, night=n % 3 == 0))
            real = [d for d in r.did if d[0] in feel.REAL]
            if len(real) != 1 or real[0][0] not in can:
                bad.append((how, w, r.did[:]))
    check('free choice, a model that makes no move: she always makes one, and only possible ones', not bad, bad[:2] or f'{n} times: {len(FREE_WAYS)} wordings x {len(lazy)} kinds of bad answers')
    picky = Run(sp, Script(words('ok')), act=lambda w, o: None if w == 'gesture' else 'gone', name='free9.json')
    picky.talk.say('surprise me', body=body())
    check('... also when the world changed and most moves are gone', any(x['what'] == 'gesture' and 'refused' not in x for x in picky.talk.report['orders']))
    names = {(e, b, nt): {x for _ in range(40) for x in feel.fitting(body(energy=e, boredom=b, night=nt))} for e, b, nt in ((.1, .9, False), (.9, .9, False), (.9, .1, False), (.4, .1, True))}
    check('tired: calm moves', names[(.1, .9, False)] <= {'sit', 'lean', 'dangle', 'sitfloor', 'sleep'} and names[(.4, .1, True)] <= {'sit', 'lean', 'dangle', 'sitfloor'}, sorted(names[(.1, .9, False)]))
    check('bored: lively moves', names[(.9, .9, False)] <= {'climb', 'fly', 'dance', 'peek', 'emote'}, sorted(names[(.9, .9, False)]))
    check('sitting already: something else than sitting', not {'sit', 'dangle', 'visit'} & {x for _ in range(40) for x in feel.fitting(body(pose='sit'))})
    s = Script(words('[climb, happy] Up!')); r = Run(sp, s, name='al1.json')
    r.talk.say('do what you like', body=body(boredom=.9))
    offered = re.search(r'Choose one of these moves: ([\w, ]+)\.', s.bodies[0][0][-1]['content'])[1].split(', ')
    check('the model chooses first, from moves that fit', set(offered) <= set(feel.FITS['bored']) and len([d for d in r.did if d[0] in offered]) == 1 and len(s.bodies) == 1, offered)
    r = Run(sp, Script(words("I'd love to dance now.")), name='al2.json')
    r.talk.say('surprise me', body=body(energy=.1))
    check('her words speak of a move: that one is made', r.did == [('dance', {})] and r.said == [('she', "I'd love to dance now.")], r.did)

    r = Run(sp, Script(words('Watch me!')), name='al3.json')
    r.talk.say('are you awake', body=body())
    check('"Watch me!" without a move: her body makes one', len([d for d in r.did if d[0] in feel.REAL]) == 1, r.did)
    for w in ('do a backflip', 'can you do a cartwheel?', 'mach einen Salto', 'moonwalk please'):
        s = Script(words('[emote] Watch this!')); r = Run(sp, s, name='al4.json')
        r.talk.say(w, body=body())
        check(f'"{w}", a model that pretends: no move, nothing announced, an offer instead', not r.did and len(r.said) == 1 and not feel.announces(r.said[0][1]) and 'I could' in r.said[0][1] and len(s.bodies) == 1, r.said)
    s = Script(words("A flip? No way~ I could dance?")); r = Run(sp, s, name='al5.json')
    r.talk.say('do a backflip', body=body())
    check('... a model that says it nicely: its own words, one request', r.said == [('she', 'A flip? No way~ I could dance?')] and len(s.bodies) == 1 and 'no move for "backflip"' in s.bodies[0][0][-1]['content'])
    s = Script(words('[jump, happy] No window near me~')); r = Run(sp, s, name='al6.json')
    r.talk.say('jump!', body=body())
    check('a move that is not possible now: she is told why, and can not pick it', "You can't jump right now: there is no window in reach." in s.bodies[0][0][-1]['content'] and not [d for d in r.did if d[0] == 'jump'] and r.said == [('she', 'No window near me~')], r.said)
    r = Run(sp, Script(words('[jump, happy] Is it four?')), name='al7.json')
    r.talk.say('can you guess', body=body())
    check('a move that is not possible, words about something else: the words are said', r.said == [('she', 'Is it four?')] and not [d for d in r.did if d[0] != 'set_mood'], r.said)
    r = Run(sp, Script(words('Mira: [sit, happy] Fine.')), name='al7.json'); r.talk.name = 'Mira'
    r.talk.say('hm', body=body())
    check('her name in front of her words is not said', r.said == [('she', 'Fine.')], (r.said, r.did))
    check('kitty is a terminal', mind.situation_text('19:51', 'evening', 'kitty', False, apps.kind('kitty')) == 'It is 19:51 (evening). They are in kitty (a terminal).' and apps.kind('org.kde.konsole') == 'a terminal'
          and apps.kind('firefox') == 'a web browser' and apps.kind('org.gnome.Nautilus') == 'a file manager' and apps.kind('something') is None)
    who = character.text(WHO)
    ex = [{**g, 'said': said} for g, said, _n in (tools.read(sp, x) for x in re.findall(r'^You: (.*?)(?=^They:|\Z)', tools.as_tags(who), re.M | re.S))]
    check('personality.md: its examples use only moves and faces she has', OWN_USED or (len(ex) == 6 and all(e['mood'] in sp['moods'] and e['said'] and all(tools.is_ja(x['ja']) and x['en'] and x['how'] for x in e['said']) for e in ex)), [e.get('action') for e in ex])
    check('... none of them announces a move without one', all('action' in e or not any(feel.announces(x['en']) for x in e['said']) for e in ex))
    r = Run(sp, Script(words('Mm.')), name='al8.json')
    r.talk.say(MARK + ' hi', body=body())
    check("the test version's list has her words; the normal log has none", [x['en'] for x in r.talk.report['she']] == ['Mm.'] and 'Mm.' not in json.dumps(r.log) and MARK not in json.dumps(r.log))
    check('nonsense from the page is not used', feel.usable({'can': 5}, sp['actions']) is None and feel.usable(None, sp['actions']) is None and 'rm' not in feel.usable({**raw, 'can': ['rm', 'sit']}, sp['actions'])['can'])


def what_is_told(sp):
    print('3f. What is told of the screen')
    from types import SimpleNamespace as NS
    from alice import senses, settings as cfg
    S = tomllib.load(open(cfg.DEFAULTS, 'rb')) if hasattr(cfg, 'DEFAULTS') else cfg.load()[0]
    ses = senses.Senses(S, lambda e: None, lambda ms, fn: fn(), label=lambda c: c)
    host = NS(settings={**S, 'mind': {'provider': 'fake', 'talk_first': 0, 'own_life': 0}}, senses=ses, log=lambda *a, **k: None, send=lambda *a, **k: None)
    m = mind.Mind(host)
    n = [0]
    def on(cls, title):
        n[0] += 1; a = f'0x{n[0]}'
        ses.hear('openwindow', f'{n[0]},1,{cls},{title}'); ses.hear('activewindowv2', str(n[0])); return m.situation()
    seen = on('firefox', f'{MARK} videos - YouTube — Mozilla Firefox')
    check('the window you are in: its app and title, short', f'They are in firefox (a web browser), its window says "{MARK} videos - YouTube".' in seen, seen)
    hidden = {k: on(*k) for k in (('org.keepassxc.KeePassXC', MARK), ('firefox', f'{MARK} - Online Banking'), ('firefox', f'{MARK} — Private Browsing'), ('thunderbird', MARK), ('vesktop', MARK), ('org.telegram.desktop', MARK), ('firefox', f'{MARK} - Gmail'), ('chromium', f'WhatsApp {MARK}'))}
    bad = {k: v for k, v in hidden.items() if MARK in v or 'They are in' in v}
    check(f'password managers, banks, private windows, mail, messages: neither the app nor the title ({len(hidden)} kinds)', not bad, bad)
    user = os.path.basename(os.path.expanduser('~'))
    t = apps.plain(f'{user}@host: {os.path.expanduser("~")}/work <b> me@example.org 4111222233334444')
    check('no user name, address, long number or tag in a title', not re.search(rf'{re.escape(user)}|@|4111|[<>]', t), t)
    ses.player('spotify', 'Playing', 'song', senses.Private('Blue Train')); a = on('kitty', 'notes'); ses.player('spotify', 'Paused', 'status', senses.Private('Blue Train')); b = m.situation()
    check('the song while it plays', 'Playing: "Blue Train".' in a and 'Blue Train' not in b, a)
    ses.player('firefox', 'Playing', 'song', senses.Private(f'{MARK} my bank paypal')); check('... not one with a private title', MARK not in m.situation())
    ses.player('spotify', 'Playing', 'song', senses.Private('Blue Train')); a, b = m.situation(plan=True), m.situation(plan=True)
    check('a plan hears of a title or a song once', 'Blue Train' in a and 'notes' in a and 'Blue Train' not in b and 'notes' not in b, b)


def feeling():
    print('3d. Her mood')
    t = [1e6]
    new = lambda: pad.Mood(clock=lambda: t[0])
    def after(*what):
        m = new(); [m.feel(w) for w in what]; return m
    check('her usual self to begin with, and nothing about it that sounds like a number', new().kind() == 'usual' and not re.search(r'\d', new().words()), new().words())
    kinds = {k: after(*w).kind() for k, w in {'pats': ['pat'] * 4, 'poked': ['poke', 'poke', 'poked_again', 'poked_again'], 'thrown': ['thrown', 'thrown'], 'night': ['night'], 'music, back, good news': ['music', 'back', 'good_news', 'kind']}.items()}
    check('what happens changes it', kinds == {'pats': 'glad', 'poked': 'annoyed', 'thrown': 'hurt', 'night': 'drowsy', 'music, back, good news': 'thrilled'}, kinds)
    m = new(); m.heard("you're stupid"); m.heard('shut up')
    check('mean words hurt, and she knows why', m.kind() == 'hurt' and 'something mean' in m.words(), m.words())
    check('... "you are not stupid" does not', new().heard("you're not stupid") is None)
    m.heard('i am so sorry'); m.heard('i really like you')
    check('sorry and something kind mend it', m.kind() not in ('hurt', 'annoyed', 'down'), m.kind())
    m = after('thrown', 'thrown'); kinds = []
    for minutes in (0, 20, 40, 90, 180):
        t[0] = 1e6 + minutes * 60; kinds.append(m.kind())
    t[0] = 1e6
    check('it fades slowly', kinds[0] == kinds[1] == 'hurt' and kinds[2] == 'down' and kinds[-2:] == ['usual'] * 2, kinds)
    m = after(*['pat'] * 100)
    check('a hundred pats: still within bounds', all(-1 <= x <= 1 for x in m.now()), [round(x, 2) for x in m.now()])
    n = new(); n.load(after('thrown', 'thrown').dump())
    check('kept over a restart', n.kind() == 'hurt'); n.load('nonsense'); check('... and a broken note is her usual self', n.kind() == 'usual')
    words = [f'{k}: {v[0]}' for k, v in pad.KINDS.items()]
    check('moves and faces are ones she has', all(a in feel.REAL for v in pad.KINDS.values() for a in (*v[3], *v[4])) and all(v[1] in (None, *SP['moods']) for v in pad.KINDS.values()), len(words))
    b = {'own': ['dance', 'sit', 'lean', 'sitfloor', 'peek', 'emote', 'lie', 'fly'], 'energy': 0.8, 'boredom': 0.2, 'night': False, 'asleep': False, 'pose': 'stand'}
    first = [feel.fitting(b, (), random, after('thrown', 'thrown').view()['likes'])[0] for _ in range(40)]
    check('hurt, with the choice hers: no dancing', not {'dance', 'emote', 'fly'} & set(first), sorted(set(first)))


def speaking_first(sp):
    print('3e. She speaks first')
    from types import SimpleNamespace as NS
    from alice.mind import first
    sent, said, felt, app = [], [], [], {'name': 'kitty'}
    now = {'app': app, 'away': {'on': False}}
    host = NS(settings={'mind': {'talk_first': 2, 'provider': 'fake'}}, senses=NS(now=lambda: now, is_quiet=lambda: host.quiet), quiet=False, page_ready=True, shown=True, paused=False, big=False, fullscreen=[], focusing=False,
              panel_open=False, send=lambda t, **k: sent.append(k), log=lambda *a, **k: None)
    m = NS(host=host, spec=sp, busy=False, talked=-1e9, option=lambda k: str(host.settings['mind'][k]), in_private=lambda: app['name'] == 'a private app', begin=lambda *a: said.append(a), felt=felt.append, store=lambda: NS(facts=lambda: []))
    f = first.First(m)
    back = {'what': 'away', 'value': False, 'gone_s': 1500}
    f.happened(back); f.due = (f.due[0], 0, *f.due[2:]); f.tick(); f.ready('back', None)
    check('you come back after 25 minutes: she speaks, once', sent == [{'first': 'back'}] and len(said) == 1 and '25 minutes' in said[0][1], said)
    check('... and a short absence is no reason', f.happened({**back, 'gone_s': 60}) is None and f.due is None)
    f.times = []
    def why(**k):
        old = {a: getattr(host, a) for a in k}
        [setattr(host, a, v) for a, v in k.items()]; got = f.why_not(); [setattr(host, a, v) for a, v in old.items()]; return got
    host_off = {'mind': {'talk_first': 0, 'provider': 'fake'}}
    no = {'fullscreen': why(fullscreen=['0x1']), 'quiet hours': why(quiet=True), 'focus session': why(focusing=True), 'hidden': why(shown=False), 'switched off': why(settings=host_off)}
    check('never in fullscreen, quiet hours, a focus session, hidden, switched off', all(k == v for k, v in no.items()) and why() is None, no)
    app['name'] = 'a private app'; a = f.why_not(); app['name'] = 'kitty'; now['away'] = {'on': True}; b = f.why_not(); now['away'] = {'on': False}; m.talked = time.monotonic(); c = f.why_not(); m.talked = -1e9
    check('... nor in a private app, while you are away, while you two talk', (a, b, c) == ('private app', 'you are away', 'you two are talking'), (a, b, c))
    f.times = [time.monotonic() - 3000, time.monotonic() - 2000]
    check('twice an hour at most, if you set 2', f.why_not() == 'enough for this hour')
    f.times = []; f.near = time.monotonic() - first.IGNORED - 5; got = []
    for _ in range(4):
        f.asked = -1e9; f.tick(); x = sent[-1]; got.append((x.get('what'), x.get('step'), bool(x.get('line')))); f.shown(x['kind'], x['step'])
        f.want and f.want.update(at=-1e9)
    check('ignored for 20 minutes: three wishes, each with a line, then she sulks', got == [('want', n, True) for n in (1, 2, 3, 4)] and f.sulks and felt == ['ignored'] and 'sulking' in f.words(), got)
    f.touched('pat'); check('... a pat ends it, with a line', sent[-1].get('what') == 'made_up' and sent[-1]['line'] and not f.sulks and not f.words())
    f.want = {'kind': 'pat', 'step': 1, 'at': 0}; f.happened({'what': 'away', 'value': True}); check('... and so does leaving: nothing is held against you', f.want is None and sent[-1]['line'] is None)
    now['away'] = {'on': False}; f.times = [time.monotonic()] * 2; check('her reactions to your screen count, too; a clever line after one is still allowed', (f.why_not(), f.why_not('remark')) == ('enough for this hour', None))
    f.times = []; f.happened({'what': 'time', 'value': 'night'}); check('late: she waits a little, then says it', f.due[0] == 'late' and f.due[1] > time.monotonic() + 50)
    path = os.path.join(TMP, 'data', 'memory-first.db')
    r = Run(sp, Script(words('[greet, happy] There you are.')), name='first.json', store=store.Store(path))
    r.talk.say('', 'It is 21:50.', first='Speak first: they have just come back.')
    check('her words come without yours, and she remembers them', r.said[-1][1] == 'There you are.' and store.Store(path).chats()[0][2:4] == ('', 'en: There you are.') and 'Speak first' in r.talk.provider.bodies[0][0][-1]['content'], r.said)
    r = Run(sp, Script(providers.Problem('offline', 'x')), name='first2.json'); r.talk.say('', '', first='Speak first: x.')
    check('no network: she says nothing, no note about it', not r.said, r.said)


def remembering(sp):
    print('3c. Her memory')
    path = os.path.join(TMP, 'data', 'memory-test.db')
    st = store.Store(path)
    talk = lambda *a, **k: Run(sp, Script(*a), name=f'm{len(results)}.json', store=store.Store(path), **k)
    r = talk(words('[happy] ja: 物理？ | en: Physics, huh? | how: curious\n[note: They study physics at university]'), words('[none, sad] ja: え… | en: Oh.\n[note: They have a pet dragon]'), words('ja: 了解。 | en: Noted.'), words('Fine.'))
    r.talk.say('i study physics at university'); r.talk.say('my friend broke his arm'); r.talk.say('My name is Quentin. How are you?'); r.talk.say('the password for my bank is ' + MARK)
    facts = [f[1] for f in st.facts()]
    check('a fact you told her is kept, also when the model forgets to', facts == ['They study physics at university', 'They said: "My name is Quentin."'], facts)
    check('one it made up is not', not any('dragon' in f for f in facts))
    check('nothing with a password in it is kept', MARK not in json.dumps(st.chats()) and len(st.chats()) == 3, len(st.chats()))
    check('a fact is not said out loud', not any('note' in x[1] for x in r.said), r.said[0])
    r = talk(words('ok'))
    check('after a restart: the conversation goes on', len(r.talk.turns) == 3 and r.talk.turns[0][0]['content'] == 'i study physics at university' and r.talk.turns[0][1]['content'].startswith('[none, happy]'), r.talk.turns[0][1]['content'][:30])
    r.talk.say("what's my name?")
    sent = r.talk.provider.bodies[0][0][-1]['content']
    check('... and she is told what she remembers, and that it is all', 'My name is Quentin' in sent and 'You remember nothing else' in sent, sent[:200])
    r.talk.say('in a private app', private=True)
    check('in a private app nothing is kept', 'private app' not in json.dumps(st.chats()))
    old = store.Store(os.path.join(TMP, 'data', 'memory-old.db')); now = time.time()
    for i in range(300):
        old.add_chat(f'message {i} about the weather number {i}', 'Mm.', at=now - (300 - i) * 7200)
    for text, days in (('They like green tea', 90), ('They play the cello', 40), ('They are tired today', 0.2), ('Their sister is called Mia', 200), ('They hate mornings', 3), ('They have an exam in maths', 1), ('They saw a film', 100), ('They drink water', 100)):
        old.add_fact(text, at=now - days * 86400)
    old.add_chat('I burned the lasagna completely yesterday', 'Oh no.', at=now - 20 * 86400)
    t = time.time(); f, c = old.find('do you remember the lasagna?'); took = time.time() - t
    check('search by words: an old message among 300 is found', [x[1] for x in c][:1] == ['I burned the lasagna completely yesterday'], f'{took * 1000:.0f} ms')
    check('... and a fact by another form of its word', old.find('do I still play cello?')[0][0][1] == 'They play the cello' and old.find('any sisters?')[0][0][1] == 'Their sister is called Mia')
    f = [x[1] for x in old.find('hmm')[0]]
    check('without a hit: the important and the recent ones first', len(f) == store.FACTS and set(f[:3]) <= {'They have an exam in maths', 'Their sister is called Mia', 'They hate mornings'} and 'They saw a film' not in f, f)
    n = len(old.facts()); old.add_fact('They really like green tea')
    check('the same fact again: one line, not two', len(old.facts()) == n)
    big = len(old.words('lasagna weather message cello tea'))
    check('what goes along with a message stays small', big < 900, f'{big} characters')
    i = next(f[0] for f in st.facts() if 'Quentin' in f[1])
    check('edit: your wording counts', st.edit(i, 'Their name is Quentin Zog') and 'Quentin Zog' in st.words('name'))
    talk(words('Hi Quentin.')).talk.say('quentin here')
    st.delete(next(f[0] for f in st.facts() if 'Quentin' in f[1])); st.delete(st.facts()[0][0])
    raw = b''.join(open(os.path.join(TMP, 'data', x), 'rb').read() for x in os.listdir(os.path.join(TMP, 'data')) if 'test' in x)
    check('deleted: gone from the file too, with the messages it came from', not re.search(rb'Zog|physics', raw), re.findall(rb'.{0,20}(?:Zog|physics).{0,10}', raw)[:2])
    r = talk(words('ok')); st.clear(); r.talk.say('hello there')
    check('everything deleted while she runs: she knows nothing of it any more', 'You remember nothing about them yet' in r.talk.provider.bodies[0][0][-1]['content'] and len(r.talk.provider.bodies[0][0]) == 2)
    check('only you can read the file', os.stat(path).st_mode & 0o777 == 0o600 and os.stat(os.path.dirname(path)).st_mode & 0o777 == 0o700)
    conf = os.path.join(TMP, 'config', 'alice'); os.makedirs(conf, exist_ok=True)
    if not OWN_USED:
        for f, t in (('personality.md', '<!-- # Not this -->\n# Personality: Mira\nx'), ('personality-other.md', '# Alice\ny')):
            open(os.path.join(conf, f), 'w').write(t)
        k = lambda n: tuple(character.current({'mind': {'personality': n}}))[:2]
        check('two personality files: each with its own name and memory', (k(''), k('mira'), k('other'), k('../../etc')) == (('mira', 'Mira'), ('mira', 'Mira'), ('other', 'Alice'), ('mira', 'Mira')), [k(''), k('other')])
        [os.remove(os.path.join(conf, f)) for f in ('personality.md', 'personality-other.md')]


def her_days(sp):
    print('3f. Her diary, yesterday, the surprises')
    from alice.mind import diary, ready
    from alice.parts import days
    path = os.path.join(TMP, 'data', 'memory-days.db'); st = store.Store(path)
    from types import SimpleNamespace as NS
    logged = []
    host = NS(senses=NS(now=lambda: {'app': {'name': 'kitty'}}, app={'cls': 'kitty', 'title': 'x'}), log=lambda *a, **k: logged.append(k))
    m = NS(host=host, busy=False, who=lambda: WHO, store=lambda: st, on=lambda: True, option=lambda k: 'fake', in_private=lambda: False, later=lambda f, *a: f(*a), budget=Budget(os.path.join(TMP, 'days.json')))
    d = diary.Diary(m)
    for w in ('pat', 'pat', 'thrown', 'happy'): d.saw(w)
    st.add_chat('I burned the lasagna', 'ja: え… | en: You burned the lasagna? Chef of the year. | how: teasing'); d.busy = True; d.minute(); d.busy = False; d.save(True)       # (busy: at night it would write today's)
    told = diary.told(json.loads(st.meta('day:' + store.day_of())), [('I burned the lasagna', 'en: Oh.')])
    check('a day is counted and told', 'patted your head twice' in told and 'threw you' in told and 'lasagna' in told, told[:90])
    os.environ['ALICE_DAY_SHIFT'] = '1'
    try:
        d.due(); [t.join(5) for t in threading.enumerate() if t.name == 'diary']
        check('the next day: yesterday stands in her diary, once', len(st.diary()) == 1 and store.days_ago(st.diary()[0][1]) == 1 and not st.metas('day:' + st.diary()[0][1]), st.diary()[:1])
        st.add_joke('the burnt lasagna'); st.give('note', 'x', 'a note about rain')
        r = Run(sp, Script(words('[none, smug] ja: ラザニア。 | en: You burned the lasagna.')), name='yesterday.json', store=store.Store(path)); r.talk.say('what did we do yesterday?')
        sent = r.talk.provider.bodies[0][0][-1]['content']
        check('... and goes along with your next message, with your jokes and the surprise', 'You wrote about yesterday' in sent and 'burnt lasagna' in sent and 'Today you gave them a surprise' in sent, sent[:60])
        check('... and she is told to answer, not to dodge; other questions are left alone', 'Do not dodge' in sent and not feel.YESTERDAY.search('i was tired yesterday') and not feel.YESTERDAY.search('what do you want?'))
        st4 = store.Store(os.path.join(TMP, 'data', 'memory-nodiary.db')); st4.add_chat('i passed my maths exam', 'ja: うん。 | en: Yes.', at=store.clock() - 86400)
        check('... no entry yet: what you said yesterday goes along instead', 'Yesterday they told you: "i passed my maths exam"' in st4.past(), st4.past())
        check('... a joke that comes up again counts', st.jokes()[0][2] == 2)
    finally:
        del os.environ['ALICE_DAY_SHIFT']
    lines = [l for v in (ready.DAYS['lines'], ready.DAYS['surprises']) for l in walk_lines(v)]
    check('ready-made lines: Japanese, a subtitle, how', len(lines) > 80 and all(tools.is_ja(l['ja']) and l['en'] and l['how'] for l in lines), len(lines))
    st2, had = store.Store(os.path.join(TMP, 'data', 'memory-given.db')), []
    while s := days.make(m, 'off', st2, WHO):
        st2.give(s['kind'], s['name'], s['about']); had.append((s['kind'], s['name']))
    check('without a mind: 40 surprises, none twice, no kind twice in a row', len(had) == len(set(had)) == 40 and not any(a[0] == b[0] for a, b in zip(had[:20], had[1:20])), len(had))
    clips = open(os.path.join(ROOT, 'app/defaults/animations.json')).read()
    moves = [*(c for c, _f in days.HABITS.values()), *(s['clip'] for s in ready.DAYS['surprises'] if s['kind'] == 'habit')]
    check('every habit is a clip she has', all(f'"{c.split(":", 1)[1]}"' in clips for c in moves), len(moves))
    say = {'ja': 'はい。', 'en': 'Here.', 'how': 'shy'}
    good = {'note': {'text': 'Eat.\nNow.', 'text_ja': ''}, 'gift': {'item': 'star jar', 'why': 'for you'}, 'drawing': {'caption': 'us', 'things': ['you', 'pot', 'heart']}, 'habit': {'on': 'back', 'move': 'clap', 'text': 'For one week I clap.'},
            'quiz': {'text': 'Who?', 'options': ['a cat', 'you', 'me'], 'right': 2}, 'mission': {'text': 'Drink water.'}, 'question': {}, 'story': {'title': 'Moon', 'sentences': [say] * 5}}
    bad = {'note': {'text': 'my password is x'}, 'gift': {'item': 'a car', 'why': 'x y'}, 'drawing': {'caption': 'us', 'things': ['a car', 'heart']}, 'habit': {'on': 'back', 'move': 'rm -rf', 'text': 'For a week'}, 'quiz': {'text': 'Who?', 'options': ['you'], 'right': 0},
           'mission': {'text': 'see https://x.y'}, 'story': {'title': 'Moon', 'sentences': 'x'}}
    check('what the model makes is taken if it is whole', all(days.checked(k, {**v, **say}) for k, v in good.items()), [k for k, v in good.items() if not days.checked(k, {**v, **say})])
    check('... and dropped if not', not any(days.checked(k, {**v, **say}) for k, v in bad.items()) and not days.checked('note', good['note']))
    from alice import settings as cfg
    file = os.path.join(TMP, 'settings.toml'); os.environ['ALICE_SETTINGS'] = file
    open(file, 'w').write('[mind]\nprovider = "off"      # who answers: "off", "fake" (a pretend mind on this computer)\ntalk_first = 2        # how often (0: never, up to 6): x\n')
    get = lambda: tuple(cfg.load()[0]['mind'][k] for k in ('provider', 'talk_first'))
    cfg.upgrade(file); a = get(); cfg.set_values([('mind', 'provider', 'off'), ('mind', 'talk_first', 2)]); cfg.upgrade(file); b = get(); del os.environ['ALICE_SETTINGS']
    check('settings: the old "off" moves to "auto" once; "off" chosen after that stays', (a, b) == (('auto', 8), ('off', 2)), (a, b))


def walk_lines(x):
    if isinstance(x, dict) and 'ja' in x and 'en' in x:
        yield x
    elif isinstance(x, (dict, list)):
        for v in x.values() if isinstance(x, dict) else x:
            yield from walk_lines(v)


class PretendCloudflare:
    """Answers on 127.0.0.1 like Cloudflare's address for chat, by its plan or by a word in your message."""
    GOOD = {'id': 'x', 'object': 'chat.completion', 'model': 'x', 'usage': {'prompt_tokens': 1500, 'completion_tokens': 40, 'total_tokens': 1540}}

    def __init__(self):
        me = self
        self.seen, self.plan, self.let_go, self.lines, self.gone = [], [], threading.Event(), set(), False

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'          # (connections stay open, as at Cloudflare)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['content-length'])))
                if me.gone:                        # (stopped: a line that was kept open gets no answer either)
                    self.close_connection = True; return
                me.lines.add(self.client_address)
                me.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                status, out, *how = me.plan.pop(0) if me.plan else me.by_word(body)
                if 'slow' in how:
                    me.let_go.wait(20); self.close_connection = True; return
                raw = out if isinstance(out, bytes) else json.dumps(out).encode()
                self.send_response(status)
                if body.get('stream') and 'sse' in how:          # (the answer as it is written, 3 characters at a time; 'half': it breaks off)
                    text, piece = out['choices'][0]['message']['content'], lambda d, stop=None: {'choices': [{'index': 0, 'delta': d, 'finish_reason': stop}]}
                    all_ = [piece({'role': 'assistant', 'content': ''}), *(piece({'content': text[i:i + 3]}) for i in range(0, len(text), 3))]
                    all_ = all_[:len(all_) * 2 // 3] if 'half' in how else [*all_, piece({}, 'stop'), {'choices': [], 'usage': me.GOOD['usage']}, '[DONE]']
                    self.send_header('content-type', 'text/event-stream'); self.send_header('transfer-encoding', 'chunked'); self.end_headers()
                    for x in all_:
                        d = f"data: {x if isinstance(x, str) else json.dumps(x)}\n\n".encode()
                        self.wfile.write(f'{len(d):x}\r\n'.encode() + d + b'\r\n'); self.wfile.flush(); time.sleep(0.01)
                    if 'half' in how:
                        self.close_connection = True; return
                    self.wfile.write(b'0\r\n\r\n'); return
                if 'redirect' in how:
                    self.send_header('location', 'http://127.0.0.1:9/')
                self.send_header('content-length', str(len(raw))); self.end_headers()
                self.close_connection = 'hang up' in how      # (without a word about it)
                if 'half' in how:
                    self.wfile.write(raw[:20]); self.close_connection = True; return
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

    def error(self, code, account=ID):
        """with everything in it that must not get out"""
        return {'success': False, 'result': None, 'messages': [], 'errors': [{'code': code, 'message': f'{KEY} {MARK} /accounts/{account}/ai'}]}

    def by_word(self, body):
        last = body['messages'][-1]
        t = last['content'].split('</situation>')[-1]
        for word, answer in (('wave', (200, self.words('[greet, happy] Hi!'))), ('slowly', (200, b'', 'slow')), ('drip', (200, self.words('x'), 'drip')),
                             ('limit', (429, self.error(3036))), ('wrong key', (401, self.error(10000))), ('broken', (200, b'<html>')), ('explode', (200, self.words('[explode, happy] Boom.')))):
            if word in t:
                return answer
        return 200, self.words('Mm, nice.')

    def stop(self):
        self.gone = True; self.let_go.set(); self.srv.shutdown(); self.srv.server_close()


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
    plan[:] = [(200, srv.words('[greet, happy] Hi!'))]
    r.talk.say('x', 'It is 10:00 (morning).')
    where, h, b = seen[0]
    check('the request is as the docs say', where == f'/client/v4/accounts/{ID}/ai/v1/chat/completions' and h['authorization'] == f'Bearer {KEY}' and b['model'] == '@cf/google/gemma-4-26b-a4b-it'
          and b['chat_template_kwargs'] == {'enable_thinking': False} and b['max_completion_tokens'] == 300 and 'tools' not in b and [m['role'] for m in b['messages']] == ['system', 'user'], sorted(b))
    check('she waves and says it', [d[0] for d in r.did] == ['set_mood', 'greet'] and r.said[-1] == ('she', 'Hi!'))
    used = 1500 * 9091 / 1e6 + 40 * 27273 / 1e6
    check('what it used is counted from its tokens', abs(FREE - r.budget.seen['cloudflare']['neurons'] - (FREE - used)) < 0.01, f'{used:.2f} neurons; left {view()["left"]}')
    n = len(seen); srv.lines.clear()
    plan[:] = [(200, srv.words('a')), (200, srv.words('b')), (200, srv.words('c'), 'hang up'), (200, srv.words('d'))]
    for want in 'abcd':
        r.talk.say('x')
    check('the connection stays open from one message to the next; closed at the other end, another one is opened and nothing is lost', [x[1] for x in r.said[-4:]] == list('abcd') and len(seen) == n + 4 and len(srv.lines) <= 2, len(srv.lines))
    two = '[greet, smug]\nja: 遅い。 | en: Late. | how: teasing\nja: 座りなさいよ、ほら。 | en: Now sit down, come on. | how: bossy, amused, and then a long tail of words'
    at, tell = [], r.talk.tell
    r.talk.tell = lambda who, t: (at.append(time.monotonic()), tell(who, t))
    for _ in 'ab':
        plan[:] = [(200, srv.words(two), 'sse')]; n = len(seen); had = r.budget.seen['cloudflare']['neurons']; r.talk.say('x')
    r.talk.tell = tell
    check('written bit by bit: her first line is said while the rest still comes, each line once', [x['ja'] for x in r.lines[-2:]] == ['遅い。', '座りなさいよ、ほら。'] and len(at) == 4 and at[3] - at[2] > 0.15, [round(b - a, 2) for a, b in zip(at, at[1:])])
    check('... its tokens are counted, the connection stays open', abs(r.budget.seen['cloudflare']['neurons'] - had - used) < 0.01 and len(srv.lines) <= 2 and seen[-1][2]['stream'] is True)
    plan[:] = [(200, srv.words(two), 'sse', 'half')]; n = len(seen); k = len(r.said); r.talk.say('x')
    check('it breaks off after her first line: that one stays, no note, not asked again', [x[1] for x in r.said[k:]] == ['Late.'] and len(seen) == n + 1 and r.talk.turns[-1][1]['content'].startswith('[greet, smug]'), r.said[k:])
    err = srv.error
    for name, answers, tries, want in (
            ("today's free amount is used up (3036)", [(429, err(3036))], 1, None), ('the same as 4006', [(429, err(4006))], 1, None),
            ('... and it goes on after that', [(200, srv.words('Hello'))], 1, 'Hello'),
            ('full (3040), then fine', [(429, err(3040)), (200, srv.words('Hello'))], 2, 'Hello'), ('503 twice', [(503, b'x'), (503, b'x')], 2, None),
            ('wrong key', [(401, err(10000))], 1, 'does not accept the keys'), ('wrong account', [(404, err(7003))], 1, 'does not accept the keys'),
            ('the model costs money now (5035)', [(403, err(5035))], 1, 'paid plan'), ('the model is gone', [(410, err(5028))], 1, 'any more'),
            ('too many at once', [(429, {'error': {'message': KEY, 'code': None}})], 1, None), ('a redirect is not followed', [(307, b'', 'redirect')], 1, None),
            ('no JSON', [(200, b'<html>')], 1, None), ('JSON of another shape', [(200, {'choices': [{'message': 7}]})], 1, None), ('no choices', [(200, {'choices': []})], 1, None),
            ('an answer that breaks off', [(200, srv.words('Hello'), 'half')], 1, None), ('no answer', [(200, b'', 'slow')], 1, ''), ('an answer that drips in', [(200, srv.words('Hello'), 'drip')], 1, ''),
            ('empty', [(200, srv.words(''))], 1, 'nothing to say'), ('no token numbers in it', [(200, {k: v for k, v in srv.words('Hello').items() if k != 'usage'})], 1, 'Hello'),
            ('marks of the model left in it', [(200, srv.words('<|channel>thought\nhm<channel|>Hello<|tool_call>call:act{}'))], 1, 'Hello')):
        plan[:] = answers; n, before, t = len(seen), view()['requests'], time.time()
        had = r.budget.seen['cloudflare']['neurons']
        r.talk.say('x')
        check(name, len(seen) - n == tries == view()['requests'] - before and not plan and (want in r.said[-1][1] if want else r.said[-1][0] == 'she') and '<' not in r.said[-1][1] and time.time() - t < 2.5
              and (r.budget.seen['cloudflare']['neurons'] > had), f'{r.said[-1][0]}: {r.said[-1][1]}')
        if '4006' in name:
            check('... the chat box shows 0 left', view()['left'] == 0)
    srv.stop()
    c.line.get()[0].close()                      # (the one that is still open)
    r.talk.say('x')
    check('offline: she makes a small sound, no error on the screen', r.said[-1][0] == 'she', r.said[-1])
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
        env = {'ALICE_GHOST': '1', 'XDG_STATE_HOME': os.environ['XDG_STATE_HOME'], 'XDG_CONFIG_HOME': os.environ['XDG_CONFIG_HOME'], 'XDG_DATA_HOME': os.path.join(TMP, 'live-data'),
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
        check('"go nowhere": no such place, she answers', wait_for(lambda: len(minds(t, 'answered')) == 1, 10) and wait_for(lambda: events('say', since=t), 3))
        t = type_('crash')
        check('no answer: a note, no error', wait_for(lambda: minds(t, 'failed'), 8) and not events(typ='error'))
        wait_for(lambda: not status()['mind']['busy'], 8)

        print('6. The same copy, with the pretend Cloudflare')
        call('Do', 'test:set mind.provider "cloudflare"')
        check('Cloudflare is on; the chat box has what is left', wait_for(lambda: status()['mind']['provider'] == 'cloudflare', 5) and status()['mind']['left'] == FREE, status()['mind'])
        t = type_('please wave again')
        check('"wave": she waves', wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'greet' and e.get('by') == 'mind'], 10))
        check('... and less is left', wait_for(lambda: status()['mind']['left'] < FREE, 5), status()['mind']['left'])
        stuck = ('no target', 'nothing to climb', 'nothing to lean on', 'nothing to hide behind', 'no active window platform', 'no such surface', 'no window to hang from', 'out of reach')
        chosen = []
        for text in ('Do whatever you feel like', 'überrasch mich', 'your choice', 'haz lo que quieras', 'なんでもいいよ', 'jump'):
            wait_for(lambda: not status()['mind']['busy'], 8)
            t = type_(text)
            got = wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') and e.get('by') == 'mind'], 40 if text != 'jump' else 1.5)      # (in a flight an order waits until she lands)
            time.sleep(1.2)
            chosen.append((got[0]['start'] if got else None, [v for e in events('brain', since=t) for v in e.values() if v in stuck]))
        check('5 times the choice is hers, the model only talks: a real move starts each time, none finds nothing to do', all(w and not x for w, x in chosen[:5]), chosen[:5])
        check('... a message that is no free choice: only words', chosen[5] == (None, []), chosen[5])
        t = now_t() + 0.0005
        call('Do', 'fly')
        up = wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') == 'fly'], 25)
        time.sleep(1.2)
        t = type_('surprise me')
        got = wait_for(lambda: [e for e in events('brain', since=t) if e.get('start') and e.get('by') == 'mind'], 40)
        landed = [e['t'] for e in events('brain', since=t) if e.get('done') == 'fly' or e.get('abort') == 'request']      # (an order waiting: the landing ends the flight as a 'request')
        check('the choice is hers in the middle of a flight: the move starts when she has landed', bool(up and got and landed and landed[0] <= got[0]['t']), (got and got[0]['start'], f"{got[0]['t'] - t:.1f} s later" if got else None))
        for text, why in (('answer slowly', 'timeout'), ('let it drip', 'timeout'), ('limit', 'http-429-3036'), ('wrong key', 'http-401-10000'), ('broken', 'broken-answer')):
            wait_for(lambda: not status()['mind']['busy'], 8)
            t = type_(text)
            got = wait_for(lambda: minds(t, 'failed'), 10)
            time.sleep(2.2)                      # (she goes on after it, too)
            ok, frames = moves(t, now_t()) if got else (False, '')
            check(f'{why}: said, not stuck, her body goes on', got and got[0]['why'] == why and ok and wait_for(lambda: not status()['mind']['busy'], 5), f"{got[0]['seconds'] if got else '-'} s, frames per second {frames}")
            if text == 'limit':
                check('... 0 left in the chat box, and she still makes a sound', status()['mind']['left'] == 0 and wait_for(lambda: events('say', since=t), 3))
        t = type_('explode')
        check('an unknown action: nothing done, she says her words', wait_for(lambda: len(minds(t, 'answered')) == 1, 8) and wait_for(lambda: events('say', since=t), 3) and not [e for e in events('brain', since=t) if e.get('by') == 'mind'])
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
    check("the test version's list: what you typed, what she did, how long", waved.get('orders') and [x['en'] for x in waved['she']] == ['Hi!'] and waved['first_word_s'] <= waved['total_s'] and os.stat(record).st_mode & 0o777 == 0o600, waved)
    files = [os.path.join(d, f) for top in (out, TMP) for d, _s, fs in os.walk(top) for f in fs if not f.endswith(('.png', '.env', 'personality.md')) and os.path.join(d, f) != record and not d.startswith(os.path.join(TMP, 'live-data'))]        # (her memory holds it: that is what it is for)
    txt = ''.join(open(f, errors='replace').read() for f in files)
    check('what you typed is in none of her other files', MARK not in txt and 'please wave' not in txt, f'{len(files)} files, {len(txt) // 1000} kB')
    txt += said_status + open(record).read()
    check('no line of her personality.md is in any of them', not any(x.strip() in txt for x in character.text(WHO).splitlines() if len(x) > 25))
    check('the token, the account id and the address are in none of her files', not any(x in txt for x in (KEY, ID, '/accounts/', 'Bearer ')))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--live', action='store_true')
    p.add_argument('--own', action='store_true')
    p.add_argument('--model', default='models/samples/VRM1_Constraint_Twist_Sample.vrm')
    a = p.parse_args()
    a.sleep_pose, a.films, a.only, a.power = None, False, None, None
    OWN_USED = a.own
    if a.own:                                    # (a link, not a copy)
        os.makedirs(os.path.join(TMP, 'config', 'alice'), mode=0o700, exist_ok=True)
        os.symlink(OWN, os.path.join(TMP, 'config', 'alice', 'personality.md'))
    WHO = character.current({})
    print('personality:', 'your own' if a.own else 'the example', '' if (WHO.path != character.DEFAULT) == a.own else 'WRONG FILE')
    SP = spec()
    budget(); the_tag(SP); talking(SP); alice(SP); remembering(SP); her_days(SP); feeling(); speaking_first(SP); what_is_told(SP); https(SP)
    if a.live:
        live(a)
    print(f'{sum(results)} of {len(results)} passed')
    sys.exit(0 if all(results) else 1)
