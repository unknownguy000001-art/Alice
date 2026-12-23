# Docs index

One line per file: what it holds and when to read it. Each fact lives in one file; the others point to it.

## Always

- `docs/status.md`: what is going on now, next steps, owed tests, open items, known bugs. Read at the start of every task.

## By task

| File | What it holds | Read it when |
|---|---|---|
| `docs/architecture.md` | the code map (host, page, data, user files), page↔host messages, D-Bus | changing or finding code |
| `docs/setup.md` | `setup.sh`, the `./alice` commands, the tests (which need the mouse), env vars, tools | running, testing, setting up a machine |
| `docs/conventions.md` | never waiting, privacy, one command/sense path, settings, clips first, licences, tests, git | writing code, adding assets, committing |
| `docs/decisions.md` | dated decisions and why (stack, 72 fps, iGPU, paplay, Phase 4 choices) | before changing anything those touch |
| `docs/roadmap.md` | Phases 0–7: done, next, later (specs for voice, hands, packs, vision) | planning, or starting Phase 5–7 work |
| `docs/mind.md` | her mind as built: chat box, Cloudflare's facts (model, limits, errors, privacy), what is sent, memory, mood, speaking first, the counter, trying it out | anything in `app/alice/mind/` or `chat.js` |
| `docs/voice.md` | her Japanese voice: the way of a line, when the process runs, subtitles only, lips, the six voices | anything in `tools/voice/`, `parts/voice.*`, `talk.js` |
| `docs/phase4-plan.md` | Phase 4 (Mind) rounds 4.1–4.10, rules for every round, research pointers | any Phase 4 round |
| `docs/hyprland.md` | verified Hyprland 0.57.2 and Noctalia facts: hit-testing, Lua syntax, IPC, bar | anything touching Hyprland, Noctalia, the overlay |
| `docs/performance.md` | latest measured CPU/GPU/memory numbers (dated), frame and poll policy | changing frame rates, polls, anything costly |
| `docs/animations.md` | how clips play, where they come from, the still-missing download list | any motion work, new clips |
| `docs/actions.md` | every command she takes (`act.js`, D-Bus `Do`), moods, timers. The one allowed exception to the ~80-line rule: a reference table that `acttest.py` reads | adding or calling an action |
| `docs/screen.md` | what she makes of the window in front (kinds, lines, how often), and how she waits for Claude Code | anything in `screen.py`, `screen.json`, `parts/claude.*` |
| `docs/corner.md` | her bed, desk, lamp and shelf: how they are drawn, when they are there, how to put something on the shelf | anything in `parts/corner*` |
| `docs/day.md` | why she does what she does: her wants, the rooms, coming back, the first minute after a login | anything in `wants.js`, `brain.js` `choose()`, `day.json` |
| `docs/control.md` | what she does on the computer: apps, music, windows, pranks, the stop key, the log; how everything comes back | anything in `parts/control.*`, `app/alice/control/`, `pranks.json` |
| `docs/sound-sources.md` | where her sounds may come from and on what terms | adding sounds or sound packs |
| `docs/changelog.md` | one line per finished round | finding when something landed |

## Outside docs/

| File | What it holds | Read it when |
|---|---|---|
| `CLAUDE.md` | what Alice is, how to run, the main rules | always (loaded first) |
| `README.md` | public intro | editing the public front page |
| `DEPENDENCIES.md` | system packages, project-local pieces, what each person downloads | adding a dependency, setting up |
| `tools/blender/README.md` | the Blender clip tools (convert, edit, sheet, check) | converting or editing clips |
| `tools/motiongen/README.md` | the text-to-motion tool (Kimodo): install, making takes, films of them | generating clips |
| `assets/animations/CREDITS.md` | every clip pack: source, author, terms; which clips play where | adding clips, licence questions |
| `assets/sounds/CREDITS.md` | sound packs and their licences | adding sounds |
| `models/MODELS.md` | the local models and their licences (git-ignored, this PC only) | licence questions about a model |
| `app/defaults/animations.json` | which clip plays for each state (its `_comment` explains the fields) | wiring up a clip |
| `app/defaults/settings.toml` | every option with its default and a comment | any setting |

## Archive

`docs/archive/`: the old `PROGRESS.md`, the original brief (`CLAUDE-brief.md`) and the old reports and notes, kept
unchanged. History only, partly out of date (see the rule in `CLAUDE.md`).
