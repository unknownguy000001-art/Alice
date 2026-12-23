# Status (2026-12-23)

The handoff file: a new lead can start from here alone. At the end of every round: replace what is finished (each finished round becomes one
line in `docs/changelog.md`) and keep this file under ~80 lines. Private details: `~/.local/state/alice-lead/HANDOFF.md` (this laptop only).

**The goal now:** the ten points under "Finished means" in the user's private vision (`~/.config/alice/vision.md`). The lead decides, merges and
pushes without asking, after a film somebody looked at and a leak check.

## Stopped on purpose on 2026-12-23, 01:35 (the user shut the laptop down for the night)

Everything is committed and pushed; no worker, lab, queued job or copy of Alice is running. `main` = `51d43f3`: also the screen and Claude Code
reactions, Japanese lines, subtitles, 16 faces, the short settings page. `polish-feel` is ahead with `./alice do`, a slimmer `setup.sh` and her
six voices. Below, "the lead" means a film the lead looked at; "the worker" means only the worker did.

| Branch, folder `~/Projects/AI_desktop-<name>` | State | Next step |
|---|---|---|
| `polish-feel` (`~/Projects/AI_desktop`) | the voice is installed here (git-ignored); the engine and the voices page ran, but she has never spoken in the running app | film a close-up of her mouth with sound; then merge the four branches, one at a time, a film after each |
| `voice` (control) | apps, music, tidy, pranks, stop key, log: built, most of it seen by the worker | `j7.sh`, `j8.sh`, `j6.sh` in `keep/voice/control`; unproven: a crash in the middle of a prank, the 10 s limit |
| `body` | skirt, cape, letting go, landing: better in bench pictures. The last commit is WIP (contact shadows, arm guard), never looked at | bench `arms pops sit`, a real film; not into `main` before that |
| `mind` | surprises, diary, wishes, provider "auto": built, seen with the pretend mind | the card beside the chat box; prove "yesterday" in the running app |
| `home` | her corner: bed, desk, lamp, shelf. The lead saw the bed film: good. The last commit is WIP | the corner over a window (furniture was missing), waking up, the desk; then `home-3.md` (her day, login) |

**To go on:** each worker's `NOTE.md` in `~/.local/state/alice-lead/keep/<name>/` (body: `~/.local/share/alice-films/body-2/`) is the truth about its
branch. `cd ~/.local/state/alice-lead; ./lab.sh start`, `./worker.sh NAME FOLDER_SUFFIX EFFORT TASKFILE`, `./watch-all.sh` under a Monitor,
`./lab.sh job FOLDER SCRIPT` (`lab/tour.sh` = the whole of her in a minute), `./leak.sh BRANCH` before a push. Expect merge conflicts in
`host.py`, `panel.py`, `act.js`, `brain.js`: several branches touch them.

**Voice, measured:** INT8 0.9 s for a 4.4 s line, 1.7 GB of graphics memory; MF 0.1 s, 3.3 GB (4.9 while loading); loading takes ~20 s. MF is used when it
is there. Open: fall back to INT8 when the card is busy (a game); the packages' watermark model is not installed. `docs/voice.md` lacks these numbers.

## The ten points of "Finished means"

Films without a folder: `~/.local/state/alice-lead/films/`.

| # | Point | State | Proof and what is missing |
|---|---|---|---|
| 1 | Login: wakes, greets by voice, surprise | not yet | the pieces are on `home`, `mind`, `voice`; never seen together |
| 2 | An hour without repeats or random moves | not yet | `idles.mp4`: calm standing. No hour was run; the dice in `brain.js` are still there |
| 3 | Reacts to 10 real things in under 2 s | done | `react.mp4`, the lead: 10 of 10, 0.4 to 1.4 s, fitting faces (made-up window titles, not a real browser) |
| 4 | Waits for Claude Code | done | `claude.mp4`, the lead: sits, bored line, yawn, jumps "It's done!" (an imitated terminal, not a real session) |
| 5 | Lips and mood | half | 16 faces seen; lips never seen with her real voice |
| 6 | Remembers yesterday | half | `keep/mind`: passes in mindtest, never shown in the running app |
| 7 | App, music, prank, stop key | half | `keep/voice/control/p1`-`p5.mp4`, the worker; not merged |
| 8 | Hands, cape, hair in ten poses | half | `~/.local/share/alice-films/body-2/`; no close-ups of a real film |
| 9 | One short settings page | half | `panel-short.png`; some rows do nothing until their branches are merged |
| 10 | Merged, pushed, fresh checkout starts | half | `fresh.png` was made from `3854e4a`; four branches are open, repeat at the end |

## What is broken or weak

- On `main` (better on `body`): landing on a window, her hair wraps around her face; seated, the skirt turns up; letting go, her arm sweeps over her face.
- Faces: bored and sleepy look alike at real size, worried and shocked too; the pat clip hides her face for 2.5 s.
- Pops: landing 53 px, poke 33 px (measured in a film with dropped frames). Getting up from a half-finished sit she floats a few px for ~3 s.
- Jumps to windows near the top of the screen miss (headroom, `physics.js`). Flying down to the floor looks like a tumble.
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
