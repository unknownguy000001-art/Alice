"""Her mind (Phase 4). Round 4.1: you type to her, a model answers, and she moves through act.js.

    mind.py       the host's side: the chat box, the settings, the thread; nothing here may hold up the main loop
    talk.py       one conversation: what is sent, what comes back (no GTK, so tests run it alone)
    life.py       her own life: plans of 4-6 moves, asked for every few minutes and when something happens (web/js/life.js plays them)
    feel.py       what her body tells her mind; free choices, stunts, announced moves: what the code makes sure of
    store.py      what she remembers: SQLite, one file for each personality
    pad.py        her mood: three numbers that events push and time brings back
    first.py      when she speaks first
    character.py  which personality she has
    apps.py       what common programs are (kitty: a terminal)
    tools.py      her answer as words and moves, checked against act.js's ACTIONS
    providers.py  who answers: Cloudflare Workers AI (free plan) over HTTPS, or a pretend mind on this computer
    budget.py     200 requests and Cloudflare's free neurons a day, counted on disk before each request"""
from .mind import Mind  # noqa: F401
