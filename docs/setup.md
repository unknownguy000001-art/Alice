# Setup, run, test

## Fresh checkout (also the second SSD)

`./setup.sh`, safe to re-run. It never installs system packages: it prints the `pacman` line for what is missing
(the package list and what each is for: `DEPENDENCIES.md`). Then it:
- installs the npm packages and generates `index.html` for `app/web` (and the Phase 0 page in `spike/web`);
- fetches the godot-vrm addon and the pixiv sample VRM into `models/samples/` (git-ignored);
- adds Blender's VRM add-on if Blender is installed;
- imports her sounds (`tools/import_sounds.py`) and clips (`tools/import_clips.py`) from `~/Downloads`, then lists the
  clips still missing (she falls back to code-made poses for those);
- converts Mate Engine's clips and avatars if a clone exists (`$MATE_ENGINE_DIR`, default `~/Projects/mate-engine`).

What each person downloads by hand: `DEPENDENCIES.md` and `docs/animations.md`.

## Run her

```
./alice            # start (a transient systemd user unit; never run her as a terminal child)
./alice stop | restart | status | log | settings | toggle
./alice check      # does everything work? exit code 1 if not. After a restart this, not the log, says she is fine
```

Settings: `~/.config/alice/settings.toml` (or the panel: right-click her or Tray → Settings…). Her model: Tray → Model,
or `[avatar] model` (relative to the repo, absolute, or `~/…`); a missing file is logged and she keeps the current one.

## Tests

Each test starts its own instance (own unit, settings and log) and plays sounds at volume 0, so your Alice and your
settings are not touched. **Mouse-free and quick** (fine to run any time):

```
python3 tools/sensetest.py      # senses, reactions, ear, timers, privacy marker (--rules: 2 s, without her)
python3 tools/acttest.py        # the command interface; fails if docs/actions.md and act.js disagree
python3 tools/hosttest.py       # tray, windows, settings watcher, main loop never stalls, page crashes
python3 tools/memtest.py        # memory while idle and switching models (--resize: wheel and Size slider)
python3 tools/walktest.py       # walking: foot sliding, speed, turn + start, interruptions; unseen (about 1 min)
python3 tools/springtest.py     # hair and clothes on every model: same motion at 16-144 fps, calm, a quick turn, a landing, cost; unseen (1 min). --moves: her real moves with pictures (10 min)
python3 tools/springtest.py --hang   # how far long hair hangs from straight down, joints without weight; unseen (15 s)
python3 tools/switchtest.py     # skirt and hair after a model switch (idle, turned, walking, dragged), another size, chibi, hide, crash; unseen (6-12 min; --quick)
python3 tools/armtest.py        # hands and forearms against her body and clothes, how her body, skirt and long hair move with a made-up cursor; unseen (4 min)
#   At most 2 copies of her at once (--jobs, never more than 2; yours counts too), one test script at a time: 7 at once came just before a freeze (2026-12-22).
#   `tools/copies.py`, in every test: a copy starts only with 6 GB of memory available and fewer than 2 running; her output goes to `<her log>.out` in spike/results/.
python3 tools/soundcheck.py     # every file of every sound pack and action resolves and decodes
python3 tools/paneltest.py --static   # every option is on exactly one panel tab (no mouse)
```

**Everything else runs on the real desktop**: it opens test windows and some move the real pointer or type
(clicktest, worldtest, lifetest, movetest, staytest, perftest, handtest, paneltest, and parts of cliptest, edgetest,
blendtest). Warn the user and wait for an OK before running them:

| Test | Checks |
|---|---|
| `spike/clicktest.py alice` | click-through: 4 checks with a virtual pointer |
| `tools/worldtest.py` | platforms, riding windows, falling, throws |
| `tools/lifetest.py --films`, `movetest.py` | life layer (idles, look-at, sway, face, sleep); every activity, screenshots |
| `tools/edgetest.py [--all-models]`, `climbtest.py`, `sittest.py`, `stucktest.py` | edges and hands, climbing, sitting, never stuck |
| `tools/bartest.py`, `blendtest.py`, `handtest.py`, `cliptest.py` | the bar shown/hidden, interruptions, hand holding, clip menus |
| `tools/paneltest.py [--shots]` | the settings panel with a real mouse and keyboard |
| `tools/staytest.py` | asleep 4 min + sitting 4 min, still responding (the freeze test) |
| `tools/perftest.py` | CPU/GPU per state, ~12 min (method: `docs/performance.md`) |

## Environment variables

| Variable | Use |
|---|---|
| `ALICE_SETTINGS`, `ALICE_LOG`, `ALICE_UNIT`, `ALICE_SECONDS` | another settings file, log, unit name, run time (tests) |
| `ALICE_SOUND=1` | tests play sound audibly |
| `ALICE_SYS`, `ALICE_EAR_FILE` | a pretend laptop (`/sys`) for tests; feed her ear a file (tests only) |
| `ALICE_SOUND_LIBRARY` | another sound library folder (default `~/Music/alice-sounds/`) |
| `MATE_ENGINE_DIR`, `ALICE_BLENDER_LOG=1` | where the Mate Engine clone is; show Blender's own output |
| `ALICE_GHOST=1` | draws her too faint to see and lets clicks through: tests nobody has to watch |
| `ALICE_PICTURES` | where pictures of her go (tests; default `~/Pictures/Alice`) |
| `ALICE_PTRACE=1` | lets gdb attach to a hang: `gdb -p PID -batch -ex "thread apply all bt"` |

## Tools

Showing her moves live, three times each, recorded: `tools/showtest.py` (`docs/conventions.md`, "Live tests").
Clips: `tools/blender/README.md` (convert, edit, contact sheets), `tools/import_clips.py`, `tools/clipsheet.py`,
`tools/mate_engine/`. Sounds: `tools/import_sounds.py`, `tools/make_sound_pack.py` (private packs; `--list`),
`tools/soundcheck.py`. Test helpers: `tools/fakeplayer.py` (a fake media player), `tools/synth.py` (made-up music and
voice), `spike/tools/vpointer.py` (virtual pointer and keyboard, no root).
