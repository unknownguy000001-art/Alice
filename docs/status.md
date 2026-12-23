# Status (2026-12-23)

The handoff file: a new lead can start from here alone. At the end of every round: replace what is finished (each finished round becomes one
line in `docs/changelog.md`) and keep this file under ~80 lines. Private details: `~/.local/state/alice-lead/HANDOFF.md` (this laptop only).

**The goal now:** the ten points under "Finished means" in the user's private vision (`~/.config/alice/vision.md`). The lead decides, merges and
pushes without asking, after a film somebody looked at and a leak check.

## Where it stands (2026-12-23, evening)

All four branches (`voice`, `mind`, `home`, `body`) are merged into `polish-feel` and pushed to `main`; the user has her running. Voices: Opal (default), Pearl, Rose,
chosen by the user by ear: don't rebuild them (`docs/voice.md`). Films: `~/.local/share/alice-films/` (`merge/`, `mind-3/`, `body-3/`, `home-*/`), `~/.local/state/alice-lead/films/`.

| # | Point | State | Proof, seen by the lead, and what is missing |
|---|---|---|---|
| 1 | Login: wakes, greets by voice, surprise | done | `merge/login.mp4`: greets at 25 s, surprise at 55 s, both spoken (then as Pearl) |
| 2 | An hour without repeats, freezes, random moves | open | no hour was run. On the real screen 22 minutes without a gap over 1.3 s |
| 3 | Reacts to 10 real things in under 2 s | done | `films/react-real.mp4`: 11 real pages in a real Firefox; face after 1-1.5 s, words 2 s later until her lines are ready-made |
| 4 | Waits for Claude Code | **broken** | `films/claude-real.mp4`: a real session worked 57 s and ended, she did nothing. The cause is known, see below |
| 5 | Lips and mood | half | `films/mouth.mp4`: shapes, pauses and faces fit; needs a film with sound |
| 6 | Remembers yesterday | done | `mind-3/yes.mp4`, before the merge |
| 7 | App, music, prank, stop key | done | `keep/voice/control-2/final.mp4`, before the merge |
| 8 | Hands, cape, hair in ten poses | done | `body-3/ten.png`, `merge/ten.mp4`; lying is the weakest |
| 9 | One short settings page | done | `films/panel-short.png`, before the merge ("Which voice" is new on it) |
| 10 | Merged, pushed, fresh checkout starts | half | merged and pushed; the fresh checkout is not repeated, nor `voices.py clips` (voices.json) |

## What is broken or weak

- **Point 4, next to fix** (`parts/claude.py`): in a plain kitty window Claude Code 2.1.357 puts no sign before its title any more ("20-second sleep test"), and she
  waits for that sign. Better: `~/.claude/sessions/PID.json` says `status` `busy` or `idle`. Read only that, every 2-3 s; the window is the one whose process is an
  ancestor of PID; leave out sessions under herdr (its list covers them). Then update `docs/screen.md` and film it with `lab/real/claude.sh`.
- Live lines start 1.6-2.6 s late (5-8 s for the first ones after a start); of about 480 ready-made lines 168 exist, for Opal (she makes them herself while idle, or `voices.py lines opal`).
- `hosttest` and `sensetest` were not run in full after the merge.
- In the hidden lab her picture can stall for minutes; never seen on the real screen. Rising from the desk her skirt lies on its edge for half a second.
- Faces: bored and sleepy look alike at real size, worried and shocked too.
- Jumps to windows near the top of the screen miss (headroom, `physics.js`); one monitor only. No clip for a backflip, cartwheel or handstand.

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
