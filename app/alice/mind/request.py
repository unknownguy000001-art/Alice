"""One request that fills in a form (a tool call): her plans (life.py), her diary (diary.py), the surprises (parts/days.py). For a thread of
its own; counted before it is sent, once more after a hiccup, never a text of yours or hers in the log."""
import json, time

from . import providers
from .budget import Spent
from .providers import Problem


def form(name, what, fields, needed=None):
    """fields: {name: (type or schema, description)}"""
    kinds = {k: {**({'type': t} if isinstance(t, str) else t), **({'description': d} if d else {})} for k, (t, d) in fields.items()}
    return {'type': 'function', 'function': {'name': name, 'description': what, 'parameters': {'type': 'object', 'properties': kinds, 'required': needed or list(fields)}}}


def fill(mind, provider, system, user, tool, kind, max_out=providers.MAX_OUT, patience=14, **more):
    """(what the model filled in as a dict or None, why not). kind: how the log calls it"""
    from .mind import cfg
    log = lambda **kw: mind.later(lambda: mind.host.log('mind', event=kind, **kw))
    t = time.monotonic()
    took = lambda: round(time.monotonic() - t, 2)
    try:
        who = providers.make(provider, cfg.CONFIG_DIR, time.sleep)
        who.ready()
        messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]
        size = providers.tokens(messages, tool)
        most = who.cost(size, max_out)
        who.total_s, who.max_out = patience, max_out
        for again in (True, False):              # (once more after a hiccup; both are counted)
            mind.budget.take(who.name, most, who.FREE, own=True)
            try:
                a = who.ask(messages, tool, 'must'); break
            except Problem as e:
                mind.budget.settle(who.name, 0 if e.unknown else who.cost(size, 0) - most, out=e.out or None)
                if not again or e.out or e.what.startswith(('key', 'no-key', 'http-4')):
                    raise
                log(ok=False, why=e.what, again=True, seconds=took()); time.sleep(1)
        mind.budget.settle(who.name, who.cost(*a.used) - most if a.used else 0, out=False)
        got = a.call[1] if a.call and a.stop != 'cut' else None
        if isinstance(got, str):
            try:
                got = json.loads(got)
            except ValueError:
                got = None
        got = got if isinstance(got, dict) else None
        log(provider=who.name, ok=bool(got), seconds=took(), **getattr(who, 'timing', {}), **(dict(zip(('tokens_in', 'tokens_out'), a.used)) if a.used else {}), **more)
        return got, None if got else 'no usable answer'
    except (Problem, Spent) as e:
        why = getattr(e, 'what', 'used up')
        log(ok=False, why=why, seconds=took())
        return None, why
