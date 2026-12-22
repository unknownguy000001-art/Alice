"""What her mind may use in a day: at most CAP requests, and Cloudflare's free amount (counted in "neurons"). Every single HTTP
request counts (retries, tool rounds and failed ones too) and is written to disk before it is sent; one file is shared by every
copy of her. A file that can't be read or written means no request. The day is Cloudflare's own (it starts at 00:00 UTC) and
never goes back, so turning the clock back gives nothing new.

The neurons are OUR count, made from the token numbers in each answer: an estimate. Cloudflare's own number is on its dashboard
only, and other programs on the same account are not in ours."""
import datetime, fcntl, json, os

CAP = 200
UTC = datetime.timezone.utc


class Spent(Exception):
    """No request now; str() is a sentence for the chat box. out: today's are used up (she says that one herself)."""
    def __init__(self, text, out=False):
        super().__init__(text)
        self.out = out


def fresh_at():
    """when the next day starts, on your clock"""
    now = datetime.datetime.now(UTC)
    return datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time(), UTC).astimezone().strftime('%H:%M')


def used_up():
    return f"That's all my talking for today, my words are used up. I can chat again after {fresh_at()}."


def _new():
    return {'requests': 0, 'neurons': 0.0, 'out': False}


class Budget:
    def __init__(self, path, today=lambda: datetime.datetime.now(UTC).date().isoformat()):
        self.path, self.today = path, today
        self.seen = {}                            # provider -> its numbers, as last read (for the chat box, no waiting)
        self.day = ''
        try:
            self._locked(lambda d: None)
        except (Spent, OSError):
            pass

    def _locked(self, change):
        """read the file, change(day) it, write it back whole; one copy of her at a time"""
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        with open(self.path + '.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                with open(self.path) as f:
                    d = json.load(f)
                if not (isinstance(d, dict) and datetime.date.fromisoformat(d['day']) and isinstance(d['by'], dict)
                        and all(type(x['requests']) is int and x['requests'] >= 0 and x['neurons'] >= 0 and type(x['out']) is bool for x in d['by'].values())):
                    raise ValueError
            except FileNotFoundError:
                d = {'day': '', 'by': {}}
            except (ValueError, KeyError, TypeError):
                raise Spent(f'Her request counter is damaged, so nothing is sent. Delete {self.path} to start it again.') from None
            if self.today() > d['day']:
                d = {'day': self.today(), 'by': {}}
            try:
                if change(d['by']) is not None:
                    with open(self.path + '.tmp', 'w') as f:
                        json.dump(d, f); f.flush(); os.fsync(f.fileno())
                    os.replace(self.path + '.tmp', self.path)
            finally:
                self.seen, self.day = {k: dict(v) for k, v in d['by'].items()}, d['day']

    def take(self, who, neurons=0.0, free=None, plans=None):
        """Call before every request, with the most it can cost. Raises Spent if today's are used up (or can't be counted).
        plans: this one is a plan of her own (life.py), and there are at most so many of those in a day."""
        def one(by):
            x = by.setdefault(who, _new())
            if x['requests'] >= CAP or (free is not None and x['neurons'] + neurons > free):
                raise Spent(used_up(), out=True)
            if plans is not None:
                if x.get('plans', 0) >= plans:
                    raise Spent('no more plans today')
                x['plans'] = x.get('plans', 0) + 1
            x['requests'] += 1
            x['neurons'] = round(x['neurons'] + neurons, 3)
            return x
        try:
            self._locked(one)
        except OSError as e:
            raise Spent(f'Her request counter can not be written ({e.strerror}), so nothing is sent.') from None

    def settle(self, who, change=0.0, out=None):
        """After a request: what it really used, against what take() put down. out: whether Cloudflare says that today's
        free amount is used up (None: it said nothing about it)."""
        def add(by):
            x = by.setdefault(who, _new())
            x['neurons'], x['out'] = max(0.0, round(x['neurons'] + change, 3)), x['out'] if out is None else out
            return x
        try:
            self._locked(add)
        except (OSError, Spent):
            pass

    def view(self, who, free=None):
        """for the chat box: {requests, cap, left: neurons left of the free amount (an estimate; None: this mind has no such limit)}"""
        x = self.seen.get(who) if self.today() <= self.day else None
        x = x or _new()
        return {'requests': x['requests'], 'cap': CAP, 'free': free, 'left': None if free is None else 0 if x['out'] else max(0, round(free - x['neurons']))}
