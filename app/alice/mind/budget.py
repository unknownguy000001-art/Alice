"""At most CAP requests a day, whatever happens: every single HTTP request counts (retries and tool rounds too), is written
to disk before it is sent, and one file is shared by every copy of her. A file that can't be read or written means no
request. The day never goes back, so turning the clock back gives nothing new."""
import datetime, fcntl, json, os

CAP = 200


class Spent(Exception):
    """No request now; str() is a sentence for the chat box."""


class Budget:
    def __init__(self, path, today=lambda: datetime.date.today().isoformat()):
        self.path, self.today = path, today
        self.seen = {}                            # provider -> {requests, usd}, as last read (for the chat box, no waiting)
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
                        and all(type(x['requests']) is int and x['requests'] >= 0 and x['usd'] >= 0 for x in d['by'].values())):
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
                self.seen = {k: dict(v) for k, v in d['by'].items()}

    def take(self, who):
        """Call before every request. Raises Spent if today's are used up (or can't be counted)."""
        def one(by):
            x = by.setdefault(who, {'requests': 0, 'usd': 0.0})
            if x['requests'] >= CAP:
                raise Spent(f'That was request {CAP} of {CAP} for today. She can talk again tomorrow.')
            x['requests'] += 1
            return x
        try:
            self._locked(one)
        except OSError as e:
            raise Spent(f'Her request counter can not be written ({e.strerror}), so nothing is sent.') from None

    def paid(self, who, usd):
        """what an answered request cost, from its token counts (for show; the cap counts requests)"""
        def add(by):
            x = by.setdefault(who, {'requests': 0, 'usd': 0.0})
            x['usd'] = round(x['usd'] + usd, 6)
            return x
        try:
            self._locked(add)
        except (OSError, Spent):
            pass

    def view(self, who):
        return {'requests': 0, 'usd': 0.0, **self.seen.get(who, {}), 'cap': CAP}
