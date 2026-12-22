"""Who answers. Both take the body of a Messages API request and give back its answer as a dict, or raise Problem.

Claude: plain HTTPS from the standard library (no package to install). Facts read from Anthropic's docs on 2026-12-22:
  models and prices   https://platform.claude.com/docs/en/about-claude/pricing
  thinking off        https://platform.claude.com/docs/en/build-with-claude/thinking/turn-off
  errors, retries     https://platform.claude.com/docs/en/api/errors
Fake: a pretend mind on this computer, for tests and for trying the chat box: no network, no cost. It answers in the same
shape and refuses a request the real API would refuse (orphaned tool results, history that was changed)."""
import hashlib, http.client, json, os, re, ssl, stat

HOST, PATH, VERSION = 'api.anthropic.com', '/v1/messages', '2026-10-21'
KEY_NAME = 'ALICE_ANTHROPIC_API_KEY'
TIMEOUT_S = 60
MOST_BYTES = 4_000_000

# usd per million tokens: input, cache write 5 min, cache write 1 h, cache read, output. body: what this model needs in a
# request so that it answers fast (Sonnet 5.6 can't answer without thinking first; low effort is its fastest)
MODELS = {
    'claude-sonnet-5-5': {'usd': (2.00, 2.50, 4.00, 0.10, 10.00), 'body': {'thinking': {'type': 'between_tools'}, 'output_config': {'effort': 'low'}}},
    'claude-sonnet-5-6': {'usd': (2.00, 2.50, 4.00, 0.10, 10.00), 'body': {'output_config': {'effort': 'low'}}},
    'claude-haiku-5-5': {'usd': (0.10, 0.125, 0.20, 0.01, 0.50), 'body': {'thinking': {'type': 'disabled'}, 'output_config': {'effort': 'low'}}},   # (up to 100k tokens)
}


def usd(model, usage):
    """what an answer cost, from its token counts"""
    p, u = MODELS[model]['usd'], usage or {}
    n = lambda d, k: d.get(k) or 0
    wrote = u.get('cache_creation') or {}
    hour = n(wrote, 'ephemeral_1h_input_tokens')
    return (n(u, 'input_tokens') * p[0] + max(0, n(u, 'cache_creation_input_tokens') - hour) * p[1] + hour * p[2]
            + n(u, 'cache_read_input_tokens') * p[3] + n(u, 'output_tokens') * p[4]) / 1e6


class Problem(Exception):
    """No answer. str(): a sentence for the chat box. what: a word for the log (never a text from outside).
    again: seconds to wait before one more try, None: don't."""
    def __init__(self, text, what, again=None):
        super().__init__(text)
        self.what, self.again = what, again


def read_key(path):
    """The key from secrets.env. It is read for each request and kept nowhere; no message contains anything from the file."""
    where = path.replace(os.path.expanduser('~'), '~', 1)
    try:
        with open(path) as f:
            if stat.S_IMODE(os.fstat(f.fileno()).st_mode) & 0o077:
                raise Problem(f'Other users can read {where}, so it is not used. Run: chmod 600 {where}', 'key-open')
            lines = f.read(10_000).splitlines()
    except FileNotFoundError:
        raise Problem(f'No API key yet. It goes into {where} (see docs/setup.md).', 'no-key') from None
    except (OSError, UnicodeDecodeError):
        raise Problem(f'{where} can not be read.', 'key-unreadable') from None
    for line in lines:
        name, eq, value = line.strip().removeprefix('export ').partition('=')
        value = value.strip().strip('"\'')
        if eq and name.strip() == KEY_NAME and value:
            if not re.fullmatch(r'[\x21-\x7e]+', value):
                raise Problem(f'The key in {where} has a character that can not be in a key.', 'key-odd')
            return value
    raise Problem(f'{where} has no line {KEY_NAME}=…', 'no-key')


class Claude:
    name = 'claude'

    def __init__(self, key_path, connect=None):
        """connect: tests only (a server on this computer)"""
        self.key_path = key_path
        self.connect = connect or (lambda: http.client.HTTPSConnection(HOST, timeout=TIMEOUT_S, context=ssl.create_default_context()))

    def ready(self):
        """raises Problem if there is no usable key (before a request is counted)"""
        read_key(self.key_path)

    def ask(self, body):
        data = json.dumps(body).encode()
        head = {'content-type': 'application/json', 'anthropic-version': VERSION, 'user-agent': 'alice-companion', 'x-api-key': read_key(self.key_path)}
        c = self.connect()
        try:                                       # (http.client follows no redirects: the key goes to HOST and nowhere else)
            c.request('POST', PATH, data, head)
            r = c.getresponse()
            raw = r.read(MOST_BYTES)
            status, wait, retry = r.status, r.getheader('retry-after'), r.getheader('x-should-retry')
        except TimeoutError:                       # (it may have been answered and paid: not sent twice)
            raise Problem('No answer within a minute.', 'timeout') from None
        except ssl.SSLError:
            raise Problem('No safe connection to Anthropic.', 'tls') from None
        except (OSError, http.client.HTTPException) as e:
            raise Problem('Anthropic can not be reached. Is the network up?', type(e).__name__, 1.0) from None
        finally:
            c.close()
        try:
            answer = json.loads(raw)
            if not isinstance(answer, dict):
                raise ValueError
        except ValueError:
            answer = {}
        if status == 200 and isinstance(answer.get('content'), list):
            return answer
        raise self.failed(status, answer, wait, retry)

    @staticmethod
    def failed(status, answer, wait, retry):
        """an error answer as a Problem. Its message may repeat parts of the request, so it is neither logged nor shown."""
        e = answer.get('error') if isinstance(answer.get('error'), dict) else {}
        details = e.get('details') if isinstance(e.get('details'), dict) else {}
        limit = details.get('error_code') == 'enforced_spend_limit_reached'
        text = {400: 'Anthropic refused the request (400).', 401: 'Anthropic does not accept the API key (401).', 402: 'There is a billing problem with the API account (402).',
                403: 'The API key is not allowed to do this (403).', 404: 'Anthropic does not know this model (404).',
                429: 'The spending limit of the API account is reached.' if limit else 'Too many requests at once (429). Try again in a moment.',
                529: 'Anthropic is overloaded (529). Try again in a moment.'}.get(status, f'Anthropic answered with an error ({status}).')
        again = None
        if (status in (408, 409, 429) or status >= 500) and not limit and retry != 'false':
            try:
                again = float(wait) if wait else 1.0
            except ValueError:
                again = 1.0
            again = again if 0 <= again <= 8 else None        # (longer than that: tell the user instead)
        return Problem(text, f'http-{status}', again)


class Fake:
    """Rules instead of a model. The word it finds in your message decides; 'think' takes 3 s, 'crash' fails."""
    name = 'fake'
    RULES = [            # (words, the tool's input)
        (('wave', 'hello', 'hi ', 'hallo'), {'say': 'Hi hi! *waves*', 'action': 'greet', 'mood': 'happy'}),
        (('dance',), {'say': 'Watch this!', 'action': 'dance'}), (('jump',), {'say': 'Hop!', 'action': 'jump'}),
        (('climb',), {'say': 'Up I go.', 'action': 'climb'}), (('fly',), {'say': 'Wheee!', 'action': 'fly'}),
        (('sleep',), {'say': 'Mmh... good night.', 'action': 'sleep', 'minutes': 1}), (('sit',), {'say': 'A little break.', 'action': 'sit', 'seconds': 20}),
        (('walk', 'left'), {'say': 'A few steps, then.', 'action': 'stroll', 'dir': 'left'}), (('floor', 'down'), {'say': 'Coming down.', 'action': 'go_to', 'to': 'floor'}),
        (('bar',), {'say': 'To the bar!', 'action': 'go_to', 'to': 'bar'}), (('hand',), {'say': 'Here, take it.', 'action': 'holdhand'}),
        (('sad',), {'say': 'Oh...', 'mood': 'sad'}), (('juggle',), {'say': 'Look, I juggle!', 'action': 'climb', 'route': 'roof'}),
        (('nowhere',), {'say': 'Off I go!', 'action': 'go_to', 'to': 'a window nobody has'}),
    ]

    def __init__(self, sleep=lambda s: None):
        self.sleep, self.n = sleep, 0

    def ready(self):
        pass

    @staticmethod
    def sign(body, before):
        """as a real thinking block: only good after exactly what it was made after"""
        return hashlib.sha256(json.dumps([body['system'], body['tools'], before], sort_keys=True).encode()).hexdigest()

    def check(self, body):
        """what the real API would refuse"""
        def no(why):
            raise Problem(f'(pretend mind) the request is wrong: {why}', 'http-400')
        ms, open_ids = body['messages'], []
        if not ms or ms[0]['role'] != 'user' or ms[-1]['role'] != 'user':
            no('the conversation must start and end with the user')
        for i, m in enumerate(ms):
            blocks = [{'type': 'text', 'text': m['content']}] if isinstance(m['content'], str) else m['content']
            if not blocks or any(b['type'] == 'text' and not b['text'].strip() for b in blocks):
                no('an empty text')
            if i and ms[i - 1]['role'] == m['role']:
                no('two messages in a row from one side')
            if m['role'] == 'user':
                got = [b['tool_use_id'] for b in blocks if b['type'] == 'tool_result']
                if sorted(got) != sorted(open_ids) or [b['type'] for b in blocks[:len(got)]] != ['tool_result'] * len(got):
                    no('tool results do not match the calls')
            else:
                open_ids = [b['id'] for b in blocks if b['type'] == 'tool_use']
                if any(b['type'] == 'thinking' and b['signature'] != self.sign(body, ms[:i]) for b in blocks):
                    no('a thinking block is bound to a different conversation')

    def ask(self, body):
        self.check(body)
        self.n += 1
        last = body['messages'][-1]['content']
        results = [b for b in last if b['type'] == 'tool_result']
        word = f"{last[-1]['text'].lower()} " if last[-1]['type'] == 'text' else ''
        self.sleep(3 if 'think' in word else 0.4)
        if 'crash' in word:
            raise Problem('(pretend mind) no answer.', 'http-500')
        content, stop = [{'type': 'thinking', 'thinking': '', 'signature': self.sign(body, body['messages'])}], 'end_turn'
        rule = next((given for words, given in self.RULES if any(w in word for w in words)), None)
        if not word and results:
            content.append({'type': 'text', 'text': "Hm, that doesn't work here." if any(b.get('is_error') for b in results) else 'Done!'})
        elif rule:
            content.append({'type': 'tool_use', 'id': f'toolu_fake{self.n}', 'name': 'act', 'input': dict(rule)}); stop = 'tool_use'
        else:
            content.append({'type': 'text', 'text': "I'm only the pretend mind, so I don't understand much. Try: wave, dance, sit, jump, fly, climb, sleep, walk left."})
        size = len(json.dumps(body)) // 3
        return {'type': 'message', 'role': 'assistant', 'content': content, 'stop_reason': stop, 'usage': {'input_tokens': size, 'output_tokens': 40}}
