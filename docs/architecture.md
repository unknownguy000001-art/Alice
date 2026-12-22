# Architecture: what is built (Phases 0–3)

Stack (b), chosen in Phase 0 (`docs/decisions.md`): a Python host (GTK4 + gtk4-layer-shell, PyGObject) shows one
full-screen transparent layer surface with a WebKitGTK 6 WebView. The page runs three.js + three-vrm (versions:
`DEPENDENCIES.md`). Why a layer surface: `docs/hyprland.md`.

## Processes

`./alice` → transient systemd user unit `alice` → `app/run.py` (re-execs with `LD_PRELOAD=libgtk4-layer-shell.so`;
with `render.gpu = "igpu"` hides NVIDIA from EGL/GLX/Vulkan) → `app/alice/host.py` + WebKit's web process.
Helpers, each its own process: the sound player (`python3 -m alice.sound NAME` feeding `paplay`), her ear
(`listen.py` reading `parec --monitor-stream`), the model scan (`python3 -m alice.models`), ffmpeg conversions.

## Host (`app/alice/`)

| File | What |
|---|---|
| `host.py` | layer surface, WebView, page bridge, input region (her box + the panel), world refresh and polls, screencast detection, settings watcher, tray actions, D-Bus control, page-crash recovery, JSON log |
| `hypr.py`, `world.py`, `noctalia.py` | Hyprland sockets (requests, event stream); platforms from monitors/clients/layers; Noctalia's socket (never waits) |
| `settings.py`, `panel.py` | defaults + user TOML merge with type checks, upgrades (`CHANGED`, `RETIRED`), paths; what is on the settings panel (15 tabs) |
| `tray.py`, `models.py` (+ `modelcheck.py`), `memory.py` | tray (SNI + dbusmenu on Gio D-Bus, Do menus); model library and model check in its own process; memory figures |
| `senses.py` | **what she notices** (Phase 3): every sense reports here; `now()`, last 200 events, in memory only; `Private` / `Secrets` |
| `media.py`, `laptop.py`, `idle.py` | MPRIS players (async) + notification monitor; charger, battery, temperature; away time (ext-idle-notify) |
| `reactions.py` | checks `app/defaults/reactions.toml` with the user's file over it |
| `sound.py`, `listen.py`, `timers.py` | her sound (packs, per-action choices, player); her ear (beat / calm / none); alarms, timers, focus sessions |
| `mind/` | **her mind** (Phase 4): the chat box's host side, the conversation, the tool, who answers, the daily counter (`docs/mind.md`) |
| `app/check.py` | `./alice check`: asks D-Bus `Status` and compares with the desktop |

## Page (`app/web/js/`)

| File | What |
|---|---|
| `main.js`, `bridge.js`, `scheduler.js` | renderer, canvas placement, input (drag/throw/poke/hover), frame loop, stats; page↔host bridge; frame scheduling |
| `physics.js` | `Body`: ground / air / held / hang / climb / fly, platforms, riding windows, aimed jumps |
| `brain.js` | `Brain`: drives (energy, boredom, attention), activities as generators (`*do_name`) |
| `act.js` | **the one command interface**: `do`, `go_to`, `set_mood`, `say`, `look`; `ACTIONS` (list: `docs/actions.md`) |
| `react.js` | picks reactions to senses and plays them through `act.js`, within the strength limits |
| `motion.js`, `clips.js`, `procedural.js`, `avatar.js` | `Animator` (mixer, cross-fades, dead blending, look-at, face, moods); FBX/VRMA retarget; code-made fallback poses; VRM 0.x/1.0 load |
| `gait.js` | walking: turn, start, walk loop (and stop) as one motion; the clips move her; what the joins need is measured from the clips |
| `springs.js`, `hangs.js` (+ `springbench.js`, `whipbench.js`) | hair, skirt, sleeves, ribbons, ears, tails, accessories: steps the model's spring bones, with weight (`docs/animations.md`); the benches are for `tools/springtest.py` |
| `handbench.js`, `seambench.js` | a made-up cursor that moves like a hand, and how far clothes are pulled apart: for `tools/cursortest.py` |
| `ledge.js`, `ik.js`, `legs.js`, `upper.js` | hands on edges and pull-ups; two-bone IK; seated legs; upper-body overlay |
| `follow.js` | how she follows the cursor with her whole body (`interact.follow_mouse`) |
| `handhold.js`, `blush.js`, `drape.js`, `talk.js` | hand holding; cheeks; hair and skirt lying on edges; speech bubbles |
| `chat.js` | the chat box: your words to the host, her answers into her bubble, her orders to `act.js` |
| `panel.js` (+ `panel.css`), `sheet.js` | the settings panel; contact sheets for `tools/clipsheet.py` |
| `app/web/build-html.mjs` | writes `index.html` and `sheet.html` (import map + CSP hash; inline CSS/JS is blocked) |

## Data

- Repo defaults (`app/defaults/`): `settings.toml` (168 options in 17 sections on 2026-12-22), `animations.json` (clip per state; its
  `_comment` explains every field), `messages.json` (her lines, English + Japanese), `reactions.toml` (16 reactions),
  `sounds.json` (default pack), `springs.json` (what a hanging part is, by its name; `springs/`: per model).
- User files: `~/.config/alice/` holds `settings.toml` (the source of truth), `reactions.toml`, `alarms.toml`,
  `sound_choices.toml`, `model_choices.toml` (hair and clothes weight, breeze per model), `state.json`, `sounds/<pack>/` (private packs; `_cache/` converted files). Log:
  `~/.local/state/alice/alice.jsonl` (previous run `.1`), stdout/stderr in `alice.out`. Caches: `~/.cache/alice/`.
  Pictures of her: `~/Pictures/Alice/`. Sound library: `~/Music/alice-sounds/`.

## Interfaces

- **Page → host** (`postMessage`, `host.on_message`): `ready`, `rect`, `evt`, `stats`, `error`, `menu`, `attach`,
  `dismiss`, `picture`, `portrait`, `sound`, and for the panel `panel`, `panelrect`, `set`, `set-many`, `panel-do`, `mind`.
- **Host → page** (`aliceReceive`, `host.send`): `world`, `settings`, `command`, `cursor`, `screencast`, `desktop`, `power`,
  `bigscreen`, `sense`, `reactions`, `aware`, `music`, `focus`, `timers`, `ring`, `missed`, and for the panel `panel`,
  `panel-state`, `models`, `suggest`, `note`, `chat`, `sound-actions`, `sound-library`, `sound-said`.
- **D-Bus** `dev.alice.<unit>`, object `/dev/alice/Control`, interface `dev.alice.Control`: `Toggle()`, `Do(s)` (one line,
  e.g. `"climb route=front"`, the same path as the menus), `Status()` (JSON). Commands: `docs/actions.md`.
- Everything that makes her *do* something goes through `act.js`; reflexes (dragged, poked, patted, thrown, falling,
  catching an edge, dancing to music) do not.
