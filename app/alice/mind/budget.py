"""What her mind may use in a day: Cloudflare's free amount, counted in "neurons", and nothing else (the 200 requests are gone since
2026-12-22). Every single HTTP request counts (retries and failed ones too) and is written to disk before it is sent; one file is
shared by every copy of her. A file that can't be read or written means no request. The day is Cloudflare's own (it starts at
00:00 UTC) and never goes back, so turning the clock back gives nothing new.

Talking to her always finds something left: her own plans and first words stop RESERVE below the limit, and their share grows with the
hours of the day, so the evening isn't empty.

The neurons are OUR count, made from the token numbers in each answer: an estimate. Cloudflare's own number is on its dashboard
only, and other programs on the same account are not in ours."""
import datetime, fcntl, json, os

RESERVE = 1500                   # neurons that only an answer to you may use
EARLY = 600                      # her own share right after midnight; the rest of it comes evenly over the day
UTC = datetime.timezone.utc


class Spent(Exception):
    """No request now; str() is a sentence for the chat box. out: nothing is left for this now (she says nothing about it)."""
    def __init__(self, text, out=False):
        super().__init__(text)
        self.out = out


def fresh_at():
    """when the next day starts, on your clock"""
    now = datetime.datetime.now(UTC)
    return datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time(), UTC).astimezone().strftime('%H:%M')


def own_share(free, now=None):
    """how much may be used by now before her own plans and first words have to wait"""
    now = now or datetime.datetime.now(UTC)
    most = free - RESERVE
    return min(most, EARLY + (most - EARLY) * (now.hour * 60 + now.minute) / 1380)      # (all of it from 23:00 UTC on)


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

    def take(self, who, neurons=0.0, free=None, own=False):
        """Call before every request, with the most it can cost. Raises Spent if there is no room for it (or it can't be counted).
        own: nobody asked for this one, it is a plan of hers (life.py) or she speaks first (first.py)."""
        def one(by):
            x = by.setdefault(who, _new())
            if free is not None and (x['neurons'] + neurons > (own_share(free) if own else free) or own and x['out']):
                raise Spent('Nothing left for now.', out=True)
            if own:
                x['own'] = x.get('own', 0) + 1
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
        """for the chat box: {requests, free, left: neurons left of the free amount (an estimate; None: this mind has no such limit)}"""
        x = self.seen.get(who) if self.today() <= self.day else None
        x = x or _new()
        return {'requests': x['requests'], 'free': free, 'left': None if free is None else 0 if x['out'] else max(0, round(free - x['neurons']))}
