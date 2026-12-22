#!/usr/bin/env python3
"""Her mind (app/alice/mind/) without a network, without a cost and without the mouse. No real key is ever looked at: the
test has its own config and state folders.

    python3 tools/mindtest.py            the parts, in a second or two
    python3 tools/mindtest.py --live     also a copy of her that nobody sees, with the pretend mind (start it with
                                         heavy.sh when others are at work): a message goes in, she answers and moves

1. The 200 a day: counted before sending, over a restart, with several copies at once, a damaged file, a clock turned back.
2. The tool: made from act.js's ACTIONS, and what the model may not do with it.
3. A conversation with the pretend mind, which refuses what the real API would refuse.
4. The HTTPS part against a server on this computer: headers, retries, errors, redirects; the key is in no error and no log."""
import argparse, http.client, http.server, json, multiprocessing, os, re, subprocess, sys, tempfile, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix='alice-mindtest-')
os.environ['XDG_CONFIG_HOME'], os.environ['XDG_STATE_HOME'] = os.path.join(TMP, 'config'), os.path.join(TMP, 'state')
sys.path[:0] = [os.path.join(ROOT, 'app'), os.path.join(ROOT, 'tools')]
from alice.mind import mind, providers, tools  # noqa: E402
from alice.mind.budget import CAP, Budget, Spent  # noqa: E402
from alice.mind.talk import CHARS_MOST, ROUNDS, Talk  # noqa: E402

KEY = 'test-key-QUOKKA-0815'
MARK = 'ZEBRA-7731'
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
            b.take('claude'); got += 1
        except Spent:
            pass
    q.put(got)


def budget():
    print('1. 200 a day')
    path = os.path.join(TMP, 'n', 'count.json')
    q, ps = multiprocessing.Queue(), []
    for _ in range(4):
        ps.append(multiprocessing.Process(target=spend, args=(path, 80, q))); ps[-1].start()
    got = sum(q.get() for _ in ps)
    [p.join() for p in ps]
    check('four copies at once ask 320 times: 200 go through', got == CAP == 200, got)
    check('a restart gives nothing new', raises(lambda: Budget(path).take('claude'), Spent))
    check('the pretend mind has a count of its own', not raises(lambda: Budget(path).take('fake'), Spent))
    day = ['2031-01-02']
    b = Budget(os.path.join(TMP, 'n', 'days.json'), today=lambda: day[0])
    [b.take('claude') for _ in range(CAP)]
    day[0] = '2031-01-01'
    check('the clock turned back: still none left', raises(lambda: b.take('claude'), Spent))
    day[0] = '2031-01-03'
    check('the next day: again', not raises(lambda: b.take('claude'), Spent) and b.view('claude')['requests'] == 1)
    for bad in ('', '{"day": "2031-01-03"}', '{"day": "2031-01-03", "by": {"claude": {"requests": -5, "usd": 0}}}'):
        with open(path, 'w') as f:
            f.write(bad)
        if not raises(lambda: Budget(path).take('claude'), Spent):
            check('a damaged count: nothing is sent', False, bad); return
    check('a damaged count: nothing is sent', True)
    os.chmod(os.path.dirname(path), 0o500)
    check('a folder that can not be written: nothing is sent', raises(lambda: Budget(os.path.join(os.path.dirname(path), 'new.json')).take('claude'), Spent))
    os.chmod(os.path.dirname(path), 0o700)


def the_tool(sp):
    print('2. The tool')
    t = tools.tool(sp)
    acts = t['input_schema']['properties']['action']['enum']
    check('every action of act.js but `say`', set(acts) == set(sp['actions']) - {'say'}, len(acts))
    check('every action is explained', set(acts) <= set(tools.WHAT), sorted(set(acts) - set(tools.WHAT)))
    check('no clip names offered', not {'clip', 'text', 'line', 'surface'} & set(t['input_schema']['properties']))
    check('the same bytes every time', json.dumps(t) == json.dumps(tools.tool(spec())))
    window = lambda n: 'org.example.Editor' if n == 'editor' else None
    o = lambda **kw: tools.orders(sp, kw, window)
    check('words, face and movement in one', o(say='Hi', mood='happy', action='climb', to='editor') == ('Hi', [('set_mood', {'name': 'happy'}), ('climb', {'to': 'org.example.Editor'})], None))
    check('go_to: the place under its own name', o(action='go_to', to='BAR')[1] == [('go_to', {'surface': 'bar'})])
    bad = [o(action='rm -rf'), o(action='say', text='x'), o(action='climb', to=MARK), o(action='dance', clip='x'), o(action='dance', command='ls'), o(mood='evil'),
           o(action='sit', seconds={'a': 1}), o(to='bar'), tools.orders(sp, 'sit', window), o(say=['x'])]
    check('what it may not do is refused', all(b[2] and not b[1] for b in bad), [b[2] for b in bad if not b[2]])
    check('... without repeating a place it made up', MARK not in bad[2][2])


class Run:
    """a conversation without her: what was said, what she was told to do"""
    def __init__(self, sp, provider, model='claude-sonnet-5-5', act=None, name='talk.json'):
        self.said, self.did, self.log, self.slept = [], [], [], []
        self.budget = Budget(os.path.join(TMP, name))
        self.talk = Talk(provider, model, self.budget, sp, 'You are a test.', act or (lambda w, o: self.did.append((w, o))), lambda n: None,
                         lambda who, t: self.said.append((who, t)), lambda **kw: self.log.append(kw), self.slept.append)


class Script:
    """a provider that says what it is told to, one after the other"""
    name = 'fake'

    def __init__(self, *answers):
        self.answers, self.bodies = list(answers), []

    def ready(self):
        pass

    def ask(self, body):
        self.bodies.append(json.loads(json.dumps(body)))
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


def answer(*content, stop='end_turn'):
    return {'content': list(content), 'stop_reason': stop, 'usage': {'input_tokens': 1000, 'output_tokens': 100}}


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
    r.act = None
    no = Run(sp, providers.Fake(), act=lambda w, o: 'climb: nothing to climb', name='b.json')
    no.talk.say('climb')
    check('her body refuses: the reason reaches the model', no.talk.messages[-2]['content'][0].get('is_error') and 'nothing to climb' in no.talk.messages[-2]['content'][0]['content'])
    for i in range(400):
        r.budget = r.talk.budget = Budget(os.path.join(TMP, f'long{i // 50}.json'))
        r.talk.say(('wave ' if i % 3 else 'tell me ') + 'x' * 150)
        if r.said[-1][0] != 'she':
            break
    check('400 messages later: still valid, and not longer than it may be', r.said[-1][0] == 'she' and r.talk.size() < CHARS_MOST * 1.5, (r.said[-1], r.talk.size()))
    use = {'type': 'tool_use', 'id': 'a', 'name': 'act', 'input': {'action': 'climb', 'to': 'nowhere'}}
    s = Script(answer(use, stop='tool_use')); r = Run(sp, s, name='c.json')
    r.talk.say('x')
    check(f'a model that never stops trying: {ROUNDS} requests', len(s.bodies) == ROUNDS and r.talk.messages[-1]['role'] == 'assistant', len(s.bodies))
    r = Run(sp, Script(answer({**use, 'input': {'action': 'dance'}}, stop='max_tokens')), name='d.json')
    r.talk.say('x')
    check('an answer that was cut off moves nothing', not r.did)
    s = Script(answer({'type': 'text', 'text': 'no'}, stop='refusal'), answer({'type': 'text', 'text': 'ok'})); r = Run(sp, s, name='e.json')
    r.talk.say('x'); r.talk.say('y')
    check('a refusal: a line of ours, and the talk goes on', r.said[0][1].startswith("I'd rather") and r.said[-1] == ('she', 'ok'))
    r = Run(sp, Script(answer({**use, 'input': {'say': 'hop', 'action': 'dance'}}, stop='tool_use')), name='f.json')
    r.talk.say('x', newer=lambda: True)
    check('you wrote something new meanwhile: the old order is not done', not r.did and not r.said and r.talk.waiting[0]['is_error'])
    s = Script(providers.Problem('later', 'http-529', 0.5)); r = Run(sp, s, name='g.json')
    r.talk.say('x')
    check('overloaded: one more try, both counted', len(s.bodies) == 2 == r.budget.view('fake')['requests'] and r.slept == [0.5] and r.said == [('note', 'later')] and not r.talk.messages)
    s = Script(providers.Problem('slow', 'timeout')); r = Run(sp, s, name='h.json')
    r.talk.say('x')
    check('no answer in time: not sent twice', len(s.bodies) == 1)
    s = Script(answer({'type': 'text', 'text': 'ok'})); r = Run(sp, s, name='i.json')
    [r.budget.take('fake') for _ in range(CAP)]
    r.talk.say('x')
    check('201: not sent, and she says why', not s.bodies and 'tomorrow' in r.said[0][1], r.said)
    r = Run(sp, providers.Fake(), name='j.json')
    r.talk.say(MARK + ' wave')
    check('the log has numbers only', MARK not in json.dumps(r.log) and 'Hi hi' not in json.dumps(r.log), r.log[0])
    who = mind.personality()
    check('the notes in personality.md are not sent', '<!--' not in who and 'made up' not in who and who.startswith('# Alice'), f'{len(who)} characters')


def https(sp):
    print('4. The HTTPS part, against this computer')
    seen, plan = [], []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['content-length'])))
            seen.append((self.path, dict(self.headers), body))
            status, head, out = plan.pop(0)
            self.send_response(status)
            for k, v in head.items():
                self.send_header(k, v)
            raw = json.dumps(out).encode() if not isinstance(out, bytes) else out
            self.send_header('content-length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    path = os.path.join(TMP, 'secrets.env')
    c = providers.Claude(path, connect=lambda: http.client.HTTPConnection('127.0.0.1', srv.server_port, timeout=3))
    r = Run(sp, c, name='k.json')
    r.talk.say('x')
    check('no key: nothing sent, nothing counted', not seen and r.budget.view('claude')['requests'] == 0 and 'No API key' in r.said[0][1])
    with open(path, 'w') as f:
        f.write(f'# mine\nOTHER=1\n{providers.KEY_NAME}="{KEY}"\n')
    os.chmod(path, 0o644)
    r.talk.say('x')
    check('a key file others can read: not used', not seen and 'chmod 600' in r.said[-1][1])
    os.chmod(path, 0o600)
    good = {'content': [{'type': 'text', 'text': 'Hello'}], 'stop_reason': 'end_turn', 'usage': {'input_tokens': 10, 'cache_creation_input_tokens': 2000,
            'cache_creation': {'ephemeral_1h_input_tokens': 1500, 'ephemeral_5m_input_tokens': 500}, 'cache_read_input_tokens': 1000, 'output_tokens': 50}}
    plan[:] = [(200, {}, good)]
    r.talk.say('x')
    h = {k.lower(): v for k, v in seen[0][1].items()}
    check('the request is as the docs say', seen[0][0] == '/v1/messages' and h['x-api-key'] == KEY and h['anthropic-version'] == providers.VERSION and seen[0][2]['model'] == 'claude-sonnet-5-5'
          and not {'temperature', 'top_p', 'top_k'} & set(seen[0][2]))
    want = (10 * 2 + 500 * 2.5 + 1500 * 4 + 1000 * .1 + 50 * 10) / 1e6
    check('what it cost is added up', abs(r.budget.view('claude')['usd'] - want) < 1e-6, f'${want:.5f}')
    err = lambda t, **kw: {'type': 'error', 'error': {'type': t, 'message': f'{KEY} {MARK}', **kw}}
    for name, answers, tries in (('529, then fine', [(529, {}, err('overloaded_error')), (200, {}, good)], 2), ('401', [(401, {}, err('authentication_error'))], 1),
                                 ('429 with a long wait', [(429, {'retry-after': '60'}, err('rate_limit_error'))], 1),
                                 ('429, the spending limit', [(429, {}, err('rate_limit_error', details={'error_code': 'enforced_spend_limit_reached'}))], 1),
                                 ('x-should-retry: false', [(500, {'x-should-retry': 'false'}, err('api_error'))], 1),
                                 ('a redirect is not followed', [(307, {'location': 'http://127.0.0.1:9/'}, b'')], 1), ('no JSON', [(200, {}, b'<html>')], 1)):
        plan[:] = answers; n, before = len(seen), r.budget.view('claude')['requests']
        r.talk.say('x')
        check(name, len(seen) - n == tries == r.budget.view('claude')['requests'] - before and not plan, r.said[-1][1])
    srv.shutdown(); srv.server_close()
    r.talk.say('x')
    check('nobody there', 'can not be reached' in r.said[-1][1])
    txt = json.dumps([r.said, r.log])
    check('the key and the text of errors are in no message and no log line', KEY not in txt and MARK not in txt)
    check('only one address in the code, and it is Anthropic', re.findall(r'HTTPSConnection\((\w+)', open(providers.__file__).read()) == ['HOST'] and providers.HOST == 'api.anthropic.com')


def live(a):
    print('5. A copy of her, unseen, with the pretend mind')
    import lifetest
    from lifetest import events, now_t, run, wait_for
    out = os.path.join(ROOT, 'spike', 'results', 'mindtest')
    lifetest.OUT, lifetest.LOG, lifetest.SETTINGS = out, os.path.join(out, 'alice.jsonl'), os.path.join(out, 'settings.toml')

    class Life(lifetest.Life):
        env = {'ALICE_GHOST': '1', 'XDG_STATE_HOME': os.environ['XDG_STATE_HOME'], 'XDG_CONFIG_HOME': os.environ['XDG_CONFIG_HOME']}
    L = Life(a)
    L.results = results
    dest = 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', L.unit)

    def call(method, *args):
        return run(['gdbus', 'call', '--session', '--dest', dest, '--object-path', '/dev/alice/Control', '--method', f'dev.alice.Control.{method}', *args], timeout=5).stdout

    def status():
        t = call('Status').strip()
        return json.loads(eval(t)[0]) if t else {}                       # noqa: S307 (gdbus prints a Python tuple)

    def type_(text):
        t = now_t(); call('Do', f'chat text="{text}"'); return t
    try:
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
        check('"go nowhere": refused, asked again, answered', wait_for(lambda: len([e for e in events(typ='mind', since=t) if e.get('event') == 'answered']) == 2, 10)
              and wait_for(lambda: events('say', since=t), 3))
        t = type_('think about it')
        time.sleep(1)
        check('while she thinks her frames go on', len([s for s in L.stats(t)]) >= 1 and status()['mind']['busy'])
        wait_for(lambda: not status()['mind']['busy'], 8)
        t = type_('crash')
        check('no answer: a note, no error', wait_for(lambda: [e for e in events(typ='mind', since=t) if e.get('event') == 'failed'], 8) and not events(typ='error'))
        call('Do', 'chat close')
        check('closed: the keyboard is given back', wait_for(lambda: status().get('keyboard') == 'NONE' and not status()['mind']['open'], 5))
        s = status()
        check('the main loop never waited', s['stalls'] == 0, f"{s['stalls']} stalls, at most {s['late'] * 1000:.0f} ms late")
        errs = events(typ='error')
        check('no errors', not errs, errs[:2])
    finally:
        L.stop()
    txt = ''.join(open(os.path.join(d, f), errors='replace').read() for top in (out, TMP) for d, _s, fs in os.walk(top) for f in fs if not f.endswith(('.png', 'secrets.env')))
    check('what you typed is in none of her files', MARK not in txt and 'please wave' not in txt, f'{len(txt) // 1000} kB')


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
