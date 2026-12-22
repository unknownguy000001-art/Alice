# Status (2026-12-23)

The handoff file: a new lead can start from here alone. At the end of every round: replace what is finished (each finished round becomes one
line in `docs/changelog.md`) and keep this file under ~80 lines. Private details: `~/.local/state/alice-lead/HANDOFF.md` (this laptop only).

**The goal now:** the ten points under "Finished means" in the user's private vision (`~/.config/alice/vision.md`). The lead decides, merges and
pushes without asking, after a film somebody looked at and a leak check.

## Stopped on purpose on 2026-12-23, 00:50 (the laptop moved to faster internet)

Everything is committed and pushed; no worker, lab, watcher or copy of Alice is running. `main` = `3854e4a` (body, awareness, mind 4.1, `main.js`
split). `polish-feel` is ahead of it: her Japanese + English mind, 16 faces, calm standing, the short settings page. It goes into `main` after a
film of the whole of her (`films/1-faces.mp4` was cut off by the stop: film again) and a leak check.

| Worker, branch, folder | Task (`~/.local/state/alice-lead/tasks/`) | State | Next step |
|---|---|---|---|
| voice, `~/Projects/AI_desktop-voice` | `voice-1.md` | code, lines, lips, small installer done; the model was never run, no sound heard yet | download (below), then six voices, the page, timing, a film with sound. Then `voice-2.md` (control, pranks, stop key) |
| body, `~/Projects/AI_desktop-body` | `body-2.md` (start with `--effort high`) | round 1 (faces) merged; round 2 only just begun | hands, cape, hair, skirt in her ten poses |
| mind, `~/Projects/AI_desktop-mind` | `mind-2.md` | round 1 merged; round 2 begun, WIP | daily surprise, diary, yesterday, slow-Cloudflare filler, provider "auto" |
| home, `~/Projects/AI_desktop-home` | `home-1.md` | screen reactions and Claude Code reactions written, NOT merged, last films not looked at by the lead | finish, film, merge into `polish-feel`. Then `home-2.md` (her corner), `home-3.md` (her day) |
| lead, `polish-feel`, `~/Projects/AI_desktop` | the goal text in `HANDOFF.md` | | merge home, film the tour, fix the weakest thing, `main` |

Last commit of each branch: `git branch -v`. Each worker's own note, films and scripts: `~/.local/state/alice-lead/keep/<name>/` (`NOTE.md` first).
**To go on:** `cd ~/.local/state/alice-lead; ./lab.sh start` (hidden desktop), `./worker.sh NAME FOLDER_SUFFIX EFFORT TASKFILE` (a fresh worker
session), `./watch-all.sh` under a Monitor (says who is finished), `./lab.sh job FOLDER SCRIPT` (one film or test at a time; `lab/tour.sh` = the
whole of her in a minute). Fresh sessions: tell them to read their `NOTE.md` first.

## Waiting for a download (not on a phone hotspot: `setup.sh` refuses there)

`~/Projects/AI_desktop-voice/tools/voice/setup.sh` gets all of it; the Python packages (PyTorch) seem to be in uv's cache already.

| What | Size | From |
|---|---|---|
| Irodori-TTS v5 Small, INT8 (needed) | 1.4 GB | https://huggingface.co/Aratako/Irodori-TTS-v5-Small-Quantized |
| its fast codec (needed) | 0.15 GB | https://huggingface.co/Aratako/Semantic-DACVAE-Japanese-32dim-Fast-Decoder |
| Irodori-TTS v5 Small MF, 4 steps (to compare speed; `setup.sh judge`) | 4.8 GB | https://huggingface.co/Aratako/Irodori-TTS-v5-Small-MF |
| Whisper small (to check the six voices; `setup.sh judge`) | ~1 GB | https://huggingface.co/openai/whisper-small |

## The ten points of "Finished means"

None is proven completely. A point counts only with a film or log the lead looked at.

| # | Point | So far |
|---|---|---|
| 1 | Login: wakes, greets by voice, surprise | nothing yet; the kick on one leg at the start is gone |
| 2 | An hour without repeats or random moves | calm standing: 12 idles seen on film (`films/idles.mp4`); the dice in `brain.js` are still there |
| 3 | Reacts to 10 real things in under 2 s | written on `home`, not checked by the lead |
| 4 | Waits for Claude Code | written on `home`, not checked by the lead |
| 5 | Lips and mood | mood: 16 faces seen in close-up and at real size (`~/.local/share/alice-films/body-1/`); lips only with made-up sounds |
| 6 | Remembers yesterday | memory works in tests; diary and yesterday not built |
| 7 | App, music, prank, stop key | not begun (`voice-2.md`) |
| 8 | Hands, cape, hair in ten poses | not begun (`body-2.md`) |
| 9 | One short settings page | built and seen (`films/panel-short.png`); the voice, pranks and corner rows do nothing until those parts land |
| 10 | Merged, pushed, fresh checkout starts | a fresh clone of `3854e4a` was set up in 2.5 min and started with an empty profile (`films/fresh.png`); repeat at the end |

## What is broken or weak (seen in the film of the merged version)

- Landing on a window, her hair wraps around her whole face. Seated on an edge, the skirt turns up and shows its lining.
- Faces: bored and sleepy look alike at real size, worried and shocked too; the pat clip hides her face for 2.5 s.
- Letting go of a hand, her arm sweeps over her face. With clasped hands she may take the left hand, then swap. Capes turn inside out over a raised arm.
- Getting up from a half-finished sit she floats a few px for ~3 s; a pop of ~12 px getting up from the floor.
- Jumps to windows near the top of the screen miss (headroom, `physics.js`).
- The main loop can wait on Hyprland's socket (up to 1 s); ~91% of a core while the cursor moves near her; one monitor only.
- 8 clip files are broken (`alice-clips/left-out.md`). No clip for a backflip, cartwheel or handstand.

## The user's decisions that stay

- At most 2 copies of Alice, 6 GB of memory free, one heavy job at a time (the laptop froze on 2026-12-22, cause unknown).
- The mind costs $0. Keys only in `~/.config/alice/secrets.env`: never read, print or log them. Personality files stay private.
- She is honest that she is an AI, invents no memories, causes no guilt. Memory can be seen, edited and deleted; nothing from private apps.
- Not now: Hebbian links, mind cubes, Mind Scan, local AI. The realistic avatar is closed. No VRoid plugin.

## What the user liked and disliked on 2026-12-22 (from their messages)

- **Liked:** walking with weight and a short clean stop; turning before she walks; the calmer hair and clothes, after three rounds; the five ideas in
  `alice-research/1-alive.md`; the chat box works; short reports (15 lines at most), one film, the weakest thing named.
- **Disliked, body:** hair that floats, a skirt that flies up or sticks out, hands and arms through her body, the wrong hand across her chest, following the cursor
  too little, a full-body laugh or "knocked over" from one poke, the springy sway in the air, the 25 s wait, pops and chimes, the realistic avatar style.
- **Disliked, mind:** sounding like a polite assistant; "Watch me!" for a backflip she can't do; "do whatever you feel like" without a real choice; answers that take
  7-15 s. Late in the evening the user cancelled one character idea. No word yet on the evening's steps, so ask.
- **Disliked, work:** "fixed", "can't" or "ok" without proof: they saw the stuck skirt while `./alice check` said ok. Look at every film first.
