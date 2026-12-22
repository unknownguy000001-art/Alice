# Status (2026-12-23)

The handoff file: a new lead can start from here alone. At the end of every round: replace what is finished (each finished round becomes one
line in `docs/changelog.md`) and keep this file under ~80 lines. Private details: `~/.local/state/alice-lead/HANDOFF.md` (this laptop only).

**The goal now:** the ten points under "Finished means" in the user's private vision (`~/.config/alice/vision.md`). The lead decides, merges and
pushes without asking, after a film somebody looked at and a leak check.

## Branches

| Branch, folder | What is on it |
|---|---|
| `main` | everything finished: body, awareness, her mind (4.1), `main.js` in ten parts, the plug-in place `parts/` |
| `polish-feel`, `~/Projects/AI_desktop` | the lead's branch: merges the workers, then goes into `main` |
| `voice`, `body`, `mind`, `home`: `~/Projects/AI_desktop-<name>` | one worker each, own files only |

The lead's tools and the workers' tasks, not in git: `~/.local/state/alice-lead/` (`lab.sh` the hidden desktop, `worker.sh`, `watch-all.sh`, `tasks/`, `films/`).
What the parts agree on (lines, lips, faces, reasons): `docs/architecture.md`.

## Running now

- **voice:** Irodori-TTS, six designed voices, lips, her lines in Japanese and English.
- **body:** sixteen faces from Lazuli's own shapes, eyes that follow what matters.
- **mind:** answers in Japanese + English, her character, neurons instead of 200 requests.
- **home:** reactions to the screen within a second, Claude Code working / done.

## Next

1. Her corner (bed, desk, lamp, shelf), then her day: reasons instead of dice, calm idles, the first minute after login.
2. Control: open a liked app, music, tidy, pranks that undo themselves, one stop key, a log. Surprises, diary, yesterday.
3. Hands, cape, hair in the ten poses she uses most.
4. Settings: one short page, the rest under "Advanced". A fresh checkout that starts.

## What is broken or weak (seen in the film of the merged version)

- Landing on a window, her hair wraps around her whole face. Seated on an edge, the skirt turns up and shows its lining.
- `set_mood angry` still looks like a smile: her mood hardly shows in her face.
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
