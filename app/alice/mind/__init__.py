"""Her mind (Phase 4). Round 4.1: you type to her, a model answers, and she moves through act.js.

    mind.py       the host's side: the chat box, the settings, the thread; nothing here may hold up the main loop
    talk.py       one conversation: what is sent, what comes back, the tool rounds (no GTK, so tests run it alone)
    tools.py      the one tool the model gets, made from act.js's ACTIONS
    providers.py  who answers: Claude over HTTPS, or a pretend mind on this computer
    budget.py     200 requests a day, counted on disk before each one
    cost.py       what a day costs: python3 -m alice.mind.cost (from app/)"""
from .mind import Mind  # noqa: F401
