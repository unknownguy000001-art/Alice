"""Her newer abilities, each in a file of its own here (and app/web/js/parts/NAME.js on the page), so that they can be built side by side.

voice: how she sounds. control: apps, music, windows, pranks, the stop key, the log of what she did. corner: her own place and her day.
claude: what Claude Code is doing. days: surprises, the diary.

A file has a class Part(host) with whichever of these it needs. Never slow: they run in the main loop (slow work: a thread, a process).
  heard(msg)              a message from its page file (send('NAME', {...}))        page()       her page is ready (also after a crash)
  sense(e)                something she noticed (senses.py)                         settings()   the settings changed
  order(what, options)    a Do order (D-Bus, menus): True if it was this part's     status()     for ./alice check, a small dict
  rects()                 where clicks are for it: [{x, y, width, height}]          stop()       she quits, or the stop key: put everything back
To its page file: host.send('NAME', ...). To another part: host.parts.get('NAME') (None if it failed to start)."""
import importlib, sys

NAMES = ('voice', 'control', 'corner', 'claude', 'days')


class Parts:
    def __init__(self, host):
        self.host, self.all = host, {}
        for n in NAMES:
            try:
                part = importlib.import_module(f'{__name__}.{n}').Part
                self.all[n] = part(host)
            except Exception:  # noqa: BLE001 (one that fails never takes the others, or her, with it)
                host.log.exception(*sys.exc_info())

    def get(self, name):
        return self.all.get(name)

    def tell(self, how, *args):
        """calls that method of every part that has it; the answers by name"""
        out = {}
        for n, p in self.all.items():
            f = getattr(p, how, None)
            if f:
                try:
                    out[n] = f(*args)
                except Exception:  # noqa: BLE001
                    self.host.log.exception(*sys.exc_info())
        return out

    def order(self, what, options):
        return any(self.tell('order', what, options).values())

    def rects(self):
        return [r for rs in self.tell('rects').values() for r in rs or ()]
