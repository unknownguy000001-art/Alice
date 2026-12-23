"""Who answers. Each provider takes a conversation in the common OpenAI shape and gives back an Answer, or raises Problem; what
is special about a service stays in its class. To add one: a class with `name`, FREE, ready(), cost() and ask(), and a line in make().

Cloudflare: Workers AI over plain HTTPS from the standard library (no package to install). Read in Cloudflare's docs on 2026-12-22:
  address, shape      https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/
  model, thinking off https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/ (and its sync-input.json)
  neurons, free limit https://developers.cloudflare.com/workers-ai/platform/pricing/
  error codes         https://developers.cloudflare.com/workers-ai/platform/errors/
Fake: a pretend mind on this computer, for tests and for trying the chat box: no network. It refuses a conversation that a real
service could refuse (a tool result without its call and so on)."""
import http.client, json, os, random, re, socket, ssl, stat, threading, time
from collections import namedtuple

HOST = 'api.cloudflare.com'
ACCOUNT, TOKEN = 'ALICE_CF_ACCOUNT_ID', 'ALICE_CF_API_TOKEN'
CONNECT_S, TOTAL_S = 8, 30       # to reach the server; for the whole answer, however slowly it drips in
MOST_BYTES = 1_000_000
MAX_OUT = 300                    # tokens of one answer (her bubble holds one to three sentences)

# words: what she says. call: (name, arguments as they came) or None. stop: 'done', 'cut' (too long) or 'refused'.
# used: (tokens in, tokens out) or None if the answer doesn't say
Answer = namedtuple('Answer', 'words call stop used')


def tokens(*things):
    """About how many tokens this is; rather too many than too few: 3.5 bytes each. (Counted by the real model on 2026-12-22, nine
    requests of 1,570 to 1,850 tokens: 3.7 to 4.0 bytes each.)"""
    return sum(len(x if isinstance(x, bytes) else json.dumps(x, ensure_ascii=False).encode()) for x in things) * 2 // 7 + 1


class Problem(Exception):
    """No answer. str(): a sentence for the chat box, never a text from outside. what: a word for the log.
    again: seconds to wait before one more try, None: don't. out: the free amount of the day is used up.
    unknown: it may have been answered all the same, so it counts in full."""
    def __init__(self, text, what, again=None, out=False, unknown=False):
        super().__init__(text)
        self.what, self.again, self.out, self.unknown = what, again, out, unknown


class Closed(Exception):
    """a connection kept from before turned out to be closed"""


def read_keys(path):
    """(account id, token) from secrets.env. Read for each request and kept nowhere; no message holds anything from the file."""
    where = path.replace(os.path.expanduser('~'), '~', 1)
    try:
        with open(path) as f:
            if stat.S_IMODE(os.fstat(f.fileno()).st_mode) & 0o077:
                raise Problem(f'Other users can read {where}, so it is not used. Run: chmod 600 {where}', 'key-open')
            lines = f.read(10_000).splitlines()
    except FileNotFoundError:
        raise Problem(f'No Cloudflare keys yet. They go into {where} (see docs/setup.md).', 'no-key') from None
    except (OSError, UnicodeDecodeError):
        raise Problem(f'{where} can not be read.', 'key-unreadable') from None
    got = {}
    for line in lines:
        name, eq, value = line.strip().removeprefix('export ').partition('=')
        if eq and (value := value.strip().strip('"\'').strip()):
            got[name.strip()] = value
    for name in (ACCOUNT, TOKEN):
        if name not in got:
            raise Problem(f'{where} has no line {name}=…', 'no-key')
    if not re.fullmatch(r'[0-9a-fA-F]{32}', got[ACCOUNT]):          # (it goes into the web address)
        raise Problem(f'{ACCOUNT} in {where} does not look like an account id (32 characters, 0-9 and a-f).', 'key-odd')
    if not re.fullmatch(r'[\x21-\x7e]+', got[TOKEN]):
        raise Problem(f'{TOKEN} in {where} has a character that can not be in a token.', 'key-odd')
    return got[ACCOUNT], got[TOKEN]


class Line:
    """Connections kept open between requests: a new one costs 0.2 to 0.7 s each time (measured 2026-12-22). The chat box opens one
    before you have finished typing (warm)."""
    KEEP_S = 50                                  # an idle one is not trusted for longer

    def __init__(self, connect):
        self.new, self.idle, self.lock = connect, [], threading.Lock()

    def get(self):
        """(an open connection or a new, unconnected one, was it open already)"""
        with self.lock:
            while self.idle:
                c, t = self.idle.pop()
                if time.monotonic() - t < self.KEEP_S and c.sock is not None:
                    return c, True
                c.close()
        return self.new(), False

    def put(self, c):
        with self.lock:
            self.idle.append((c, time.monotonic()))
            while len(self.idle) > 2:
                self.idle.pop(0)[0].close()

    def warm(self):
        """call it from a thread: one open connection, if there is none that will last a while"""
        with self.lock:
            if any(time.monotonic() - t < self.KEEP_S / 2 for _c, t in self.idle):
                return
        c = self.new()
        try:
            c.connect()
        except (OSError, http.client.HTTPException):
            c.close(); return
        self.put(c)


def clean(words):
    """her words without the model's own marks, should the server have left some in"""
    if not isinstance(words, str):
        return ''
    words = re.sub(r'<\|channel>.*?(<channel\|>|$)', '', words, flags=re.S)
    return re.split(r'<\|', words)[0].strip()


class Cloudflare:
    name = 'cloudflare'
    MODEL = '@cf/google/gemma-4-26b-a4b-it'
    FREE = 9_500                                 # neurons a day: we stop below the Free plan's 10,000 (after those it answers with an error, it never charges)
    IN, OUT = 9091 / 1e6, 27273 / 1e6            # neurons per token

    AGAIN, GIVE_UP = 2.0, 12.0                   # seconds without an answer: talk.py asks once more beside it (most take 0.6 to 1.6 s; now and then one never comes); then it stops waiting
    timing, max_out = {}, MAX_OUT

    LINE = Line(lambda: http.client.HTTPSConnection(HOST, timeout=CONNECT_S, context=ssl.create_default_context()))

    def __init__(self, key_path, connect=None, total_s=TOTAL_S):
        """connect: tests only (a server on this computer)"""
        self.key_path, self.total_s = key_path, total_s
        self.line = Line(connect) if connect else self.LINE

    def ready(self):
        """raises Problem if there are no usable keys (before a request is counted)"""
        read_keys(self.key_path)

    def cost(self, tokens_in, tokens_out):
        return tokens_in * self.IN + tokens_out * self.OUT

    def body(self, messages, tool=None, how='may', stream=False):
        """tool: a function she may ('may') or must call; None: words only"""
        call = {'tools': [tool], 'tool_choice': {'may': 'auto', 'must': 'required'}[how], 'parallel_tool_calls': False} if tool else {}
        return {'model': self.MODEL, 'messages': messages, **call, 'max_completion_tokens': self.max_out, 'chat_template_kwargs': {'enable_thinking': False}, 'stream': stream,
                **({'stream_options': {'include_usage': True}} if stream else {})}

    def ask(self, messages, tool=None, how='may', on_text=None):
        """on_text(all of her words so far): called while the answer is still being written, from this thread"""
        account, token = read_keys(self.key_path)
        data = json.dumps(self.body(messages, tool, how, bool(on_text)), ensure_ascii=False).encode()
        head = {'content-type': 'application/json', 'user-agent': 'desktop-companion/1.0', 'authorization': f'Bearer {token}'}
        path = f'/client/v4/accounts/{account}/ai/v1/chat/completions'
        while True:
            c, was_open = self.line.get()
            try:
                status, raw = self.send(c, path, data, head, was_open, on_text)
                break
            except Closed:                         # (it had been closed at the other end: nothing was answered. Once more, on another one)
                continue
        try:
            got = raw if isinstance(raw, dict) else json.loads(raw)
            got = got if isinstance(got, dict) else {}
        except ValueError:
            got = {}
        if status != 200:
            raise self.failed(status, got)
        return self.read(got)

    def send(self, c, path, data, head, was_open, on_text=None):
        """one request over this connection, which stays open if it can: (status, the bytes of the answer, or a streamed one put together)"""
        late, sent, keep = threading.Event(), False, False
        t0, timing = time.monotonic(), {}          # seconds: until connected, then until the answer began, then until all of it was here
        step = lambda k: timing.__setitem__(k, round(time.monotonic() - t0 - sum(timing.values()), 2))
        try:                                       # (http.client follows no redirects: the token goes to HOST and nowhere else)
            if not was_open:
                c.connect()
            step('connect')
            sock = c.sock

            def cut():                             # (a timeout on the socket would start again with every byte that drips in)
                late.set()
                try:
                    socket.socket.shutdown(sock, socket.SHUT_RDWR)
                except OSError:
                    pass
            sock.settimeout(self.total_s)
            timer = threading.Timer(self.total_s, cut); timer.daemon = True; timer.start()
            try:
                sent = True
                c.request('POST', path, data, head)
                r = c.getresponse()
                step('wait')
                status = r.status
                if on_text and status == 200 and 'event-stream' in (r.getheader('content-type') or ''):
                    raw = self.stream(r, on_text, lambda: step('first'))
                else:
                    raw = r.read(MOST_BYTES)
                step('read')
                self.timing = timing
                if r.length and not late.is_set():     # (less came than was announced)
                    raise http.client.IncompleteRead(b'')
                keep = r.isclosed() and not r.will_close
            finally:
                timer.cancel()
            if late.is_set():
                keep = False
                raise TimeoutError
            return status, raw
        except ssl.SSLError as e:
            if was_open and 'wait' not in timing and not late.is_set() and not isinstance(e, TimeoutError):
                raise Closed from None
            raise (self.slow() if late.is_set() else Problem('No safe connection to Cloudflare.', 'tls', unknown=sent)) from None
        except (OSError, http.client.HTTPException, ValueError) as e:       # (their texts can hold the address: only the kind is used)
            if was_open and 'wait' not in timing and not late.is_set() and isinstance(e, (ConnectionError, http.client.NotConnected)):
                raise Closed from None
            if late.is_set() or (sent and isinstance(e, TimeoutError)):
                raise self.slow() from None
            raise Problem('Cloudflare can not be reached. Is the network up?' if not sent else 'The connection to Cloudflare broke off.', type(e).__name__, unknown=sent) from None
        finally:
            self.line.put(c) if keep else c.close()

    @staticmethod
    def stream(r, on_text, began):
        """the answer as it is written: server-sent events, "data: {...}" lines. The same shape as an answer that comes whole."""
        words, stop, used, size, ended = '', None, None, 0, False
        while raw := r.readline(MOST_BYTES):
            size += len(raw)
            if size > MOST_BYTES:
                break
            if not raw.startswith(b'data:'):
                continue
            data = raw[5:].strip()
            if data == b'[DONE]':
                ended = True
                r.read(MOST_BYTES)                 # (to its end: then the connection can be used again)
                break
            try:
                got = json.loads(data)
                choice = (got.get('choices') or [{}])[0]
                more = (choice.get('delta') or {}).get('content') or ''
            except (ValueError, AttributeError, IndexError, TypeError):
                continue
            used, stop = got.get('usage') or used, choice.get('finish_reason') or stop
            if more and isinstance(more, str):
                if not words:
                    began()
                words += more
                on_text(clean(words))
        if not ended and not stop:                 # (it broke off)
            raise http.client.IncompleteRead(b'')
        return {'choices': [{'message': {'content': words}, 'finish_reason': stop}], 'usage': used}

    @staticmethod
    def slow():
        return Problem("That took too long, so I stopped waiting. Try again in a moment.", 'timeout', unknown=True)

    @staticmethod
    def read(got):
        """the answer of the service as an Answer; Problem if it is not one"""
        try:
            choice = got['choices'][0]
            m = choice['message']
            words, calls = clean(m.get('content')), m.get('tool_calls') or []
            call = (calls[0]['function']['name'], calls[0]['function']['arguments']) if calls else None
        except (KeyError, IndexError, TypeError, AttributeError):
            raise Problem('Cloudflare sent an answer that makes no sense. Try again.', 'broken-answer', unknown=True) from None
        u = got.get('usage') if isinstance(got.get('usage'), dict) else {}
        used = (u.get('prompt_tokens'), u.get('completion_tokens'))
        stop = {'length': 'cut', 'content_filter': 'refused'}.get(choice.get('finish_reason') if isinstance(choice.get('finish_reason'), str) else '', 'done')
        return Answer(words, call, stop, used if all(type(x) is int and x >= 0 for x in used) else None)

    @staticmethod
    def failed(status, got):
        """an error answer as a Problem. Its text may repeat parts of the request, so only its numbers are looked at."""
        said = [*(got['errors'] if isinstance(got.get('errors'), list) else []), got.get('error'), got]
        codes = {int(x['code']) for x in said if isinstance(x, dict) and re.fullmatch(r'\d{1,6}', str(x.get('code')))}
        what = f'http-{status}' + ''.join(f'-{c}' for c in sorted(codes))
        if codes & {3036, 4006}:                 # (3036 in the docs; people report 4006 for the same thing)
            return Problem("Cloudflare's free amount for today is used up.", what, out=True)
        if 3040 in codes:
            return Problem('Cloudflare is full right now. Try again in a moment.', what, again=1.5)
        if 5035 in codes:
            return Problem('Cloudflare wants a paid plan for this model now, so she stays quiet. Nothing was charged.', what)
        if codes & {5007, 5028, 3042} or status == 410:
            return Problem('Cloudflare does not have this model any more.', what)
        if status in (401, 403) or codes & {6003, 6111, 7003, 9109, 10000}:
            return Problem(f'Cloudflare does not accept the keys ({status}). Check the two lines in secrets.env.', what)
        if status == 429:
            return Problem('Too many requests at once (429). Try again in a moment.', what)
        if status >= 500 or status == 408:
            return Problem(f'Cloudflare has a problem right now ({status}). Try again in a moment.', what, again=1.0)
        return Problem(f'Cloudflare answered with an error ({status}).', what)


class Fake:
    """Rules instead of a model. The word it finds in your message decides; 'think' takes 3 s, 'stall' 9 s, 'crash' fails."""
    name, FREE = 'fake', None
    TOOLS = {'diary': {'entry': 'You said hello to me and I pretended not to care. You were in the browser for ages. I like it when you come back.', 'jokes': []}}
    PLANS = [{'mood': 'happy', 'steps': [{'do': 'stroll'}, {'do': 'lean', 'seconds': 25}, {'do': 'climb'}, {'do': 'sit', 'seconds': 40}, {'do': 'gesture'}], 'ja': 'ここ、いい眺め。', 'en': 'Nice up here.', 'how': 'pleased', 'say_at': 4},
             {'mood': 'relaxed', 'steps': [{'do': 'look', 'at': 'you'}, {'do': 'dangle', 'seconds': 40}, {'do': 'fly'}, {'do': 'stand', 'seconds': 25}, {'do': 'emote'}]},
             {'mood': 'happy', 'steps': [{'do': 'visit', 'seconds': 45}, {'do': 'greet'}, {'do': 'peek', 'seconds': 12}, {'do': 'dance'}, {'do': 'sitfloor', 'seconds': 40}]}]
    RULES = [            # (words in your message, what it answers)
        (('wave', 'hello', 'hi ', 'hallo'), '[greet, happy] ja: やっほー！ | en: Hi hi! *waves* | how: bright, teasing\nja: 遅かったじゃん。 | en: You took your time. | how: mock scolding'), (('dance',), '[dance, happy] ja: 見ててね！ | en: Watch this! | how: excited'),
        (('jump',), '[jump, happy] ja: よっと！ | en: Hop! | how: lively'), (('climb',), '[climb, happy] ja: 登っちゃお。 | en: Up I go. | how: playful'), (('fly',), '[fly, happy] ja: わーい！ | en: Wheee! | how: joyful'),
        (('sleep',), '[sleep, tired] ja: んー…おやすみ。 | en: Mmh... good night. | how: sleepy, quiet'), (('sit',), '[sit, relaxed] ja: ちょっと休憩。 | en: A little break. | how: calm'),
        (('walk', 'left'), '[stroll left, happy] ja: ちょっと歩くね。 | en: A few steps, then. | how: light'), (('floor', 'down'), '[go_to floor, neutral] ja: 降りるよ。 | en: Coming down. | how: plain'), (('bar',), '[go_to bar, happy] ja: 上まで行くよ！ | en: To the bar! | how: lively'),
        (('hand',), '[holdhand, happy] ja: はい、手。 | en: Here, take it. | how: soft'), (('sad',), '[none, sad] ja: そっか… | en: Oh... (sigh) | how: gentle'), (('juggle',), '[climb roof, happy] Look, I juggle!'), (('nowhere',), '[go_to nowhere, happy] ja: いってきます！ | en: Off I go! | how: lively'),
        (('i like ',), '[none, happy] ja: 私も！ | en: Me too! | how: happy\n[note: They like {rest}]'), (('remember', 'know about me'), '[none, happy] en: {memory}'),
        (('open something',), '[open_app something, smug] ja: はいはい。 | en: Fine, fine. | how: teasing'), (('next song',), '[media next, happy] ja: はいはい。 | en: Fine, fine. | how: teasing'), (('prank',), '[prank carry, smug] ja: ふふ。 | en: Hehe. | how: smug'),       # (what she does on the computer: her body has the words)
    ]

    def __init__(self, sleep=lambda s: None):
        self.sleep, self.n = sleep, 0

    def ready(self):
        pass

    def cost(self, tokens_in, tokens_out):
        return 0.0

    @staticmethod
    def check(messages):
        """what a real service could refuse"""
        def no(why):
            raise Problem(f'(pretend mind) the request is wrong: {why}', 'http-400')
        if [m['role'] for m in messages[:2]] != ['system', 'user'] or messages[-1]['role'] != 'user':
            no('it must begin with system and user, and end with the user')
        for before, m in zip([None, *messages], messages):
            if m['role'] == before_role(before):
                no('two messages in a row from one side')
            if not m['content'].strip():
                no('an empty text')

    def ask(self, messages, tool=None, how='may', on_text=None):
        self.check(messages)
        self.n += 1
        if tool:
            self.sleep(0.4)
            name = tool['function']['name']
            return Answer('', (name, json.dumps(random.choice(self.PLANS) if name == 'plan' else self.TOOLS.get(name, {}))), 'done', (tokens(messages, tool), 150))
        note, _, you = messages[-1]['content'].rpartition('</situation>')
        word = you.lower().strip() + ' '
        self.sleep(3 if 'think' in word else 9 if 'stall' in word else 0.4)
        if 'crash' in word:
            raise Problem('(pretend mind) no answer.', 'http-500')
        used = (tokens(messages), 40)
        if 'Speak first' in note:
            return self.write('[look, happy] ja: ねえ、ちょっと考えてたんだけど。 | en: Hey, I just had a thought. | how: teasing', on_text, used)
        rule = next((given for words, given in self.RULES if any(w in word for w in words)), None)
        if rule:
            memory = re.search(r'You remember[^\n]*', note)
            return self.write(rule.replace('{rest}', word.partition('i like ')[2].strip(' .!')).replace('{memory}', memory[0] if memory else "I don't remember anything yet."), on_text, used)
        return self.write("ja: 今の私はただの練習用。 | en: I'm only the pretend mind. Try: wave, dance, sit, jump, fly, climb, sleep, walk left. | how: flat", on_text, used)

    def write(self, words, on_text, used):
        """a piece at a time, as a real one does"""
        for i in range(12, len(words), 12) if on_text else ():
            on_text(words[:i]); self.sleep(0.03)
        return Answer(words, None, 'done', used)


def before_role(m):
    return m and m['role']


NAMES = ('fake', 'cloudflare')
FREE = {'fake': Fake.FREE, 'cloudflare': Cloudflare.FREE}


def has_keys(config_dir):
    """are both of your keys there? (only looked at, for [mind] provider = "auto")"""
    try:
        read_keys(os.path.join(config_dir, 'secrets.test.env' if test_port() else 'secrets.env'))
        return True
    except Problem:
        return False


def make(name, config_dir, sleep):
    if name == 'fake':
        return Fake(sleep)
    if port := test_port():                      # tests: a pretend Cloudflare on this computer, with made-up keys of its own
        return Cloudflare(os.path.join(config_dir, 'secrets.test.env'), lambda: http.client.HTTPConnection('127.0.0.1', port, timeout=CONNECT_S), total_s=6)
    return Cloudflare(os.path.join(config_dir, 'secrets.env'))


def test_port():
    p = os.environ.get('ALICE_MIND_TEST_PORT', '')
    return int(p) if re.fullmatch(r'\d{1,5}', p) else None
