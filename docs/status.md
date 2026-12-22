# Status (2026-12-22, 23:15)

The handoff file: a new lead can start from here alone. The same text is on `polish-feel` and `mind-4.1`. At the end of every round: replace
what is finished (each finished round becomes one line in `docs/changelog.md`) and keep this file under ~80 lines.
Private details that must not be in this public repo: `~/.local/state/alice-lead/HANDOFF.md` (this laptop only).

## Branches (both pushed as a backup, nothing merged)

| Branch, folder | Last code commit (a commit with this file follows) | What is on it |
|---|---|---|
| `main` | `29633af` | Phases 0-3: body, movement, awareness |
| `polish-feel`, `~/Projects/AI_desktop` | `9258c83` | main + walking by clips, hair and clothes with weight, Solid body part 1, `tools/quick.py` |
| `mind-4.1`, `~/Projects/AI_desktop-mind` (git worktree) | `40a3c92` | `polish-feel` up to `f2374d5` + her mind (4.1 to 4.1f). Without Solid body part 1 and `quick.py` |

`phase-0-spike` to `phase-4-mind` are old and already in `main`. Dry run of `mind-4.1` into `polish-feel`: conflicts in `main.js` (4 small places) and `docs/setup.md`.
Beside the repo, local git without a remote: `~/Projects/alice-audit` (`2761b3b`), `alice-research` (`a9e2349`), `alice-vroid` (`a1d6cc8`), `alice-avatar`
(`8e455e7`, closed). Without git: `alice-clips` (picture sheets of all 449 clips, `index.html`; never put them in git).

## What works

- **Body:** start, turn and walk as one motion; hair and skirts hang and settle on 7 models, also after a model switch. The user approved both (steps 1 and 1.5).
- **Solid body part 1:** she follows the cursor (slider in Touch), uses the hand on its side, reaches only when you stay. The user: "good enough for now".
- **Mind** (`docs/mind.md` on `mind-4.1`), simple versions: chat box, own life in plans of 4-6 moves, reactions in 0.1-0.9 s (one run, pretend mind),
  memory, mood, she speaks first (at most 2 an hour), a personality switch. Last own test: `mindtest --live` 171/171.
  **The user has not seen the evening's last steps yet** (Memory page, new Behaviour rows, speaking first, switch); start: `tools/mindalice start`.
- **`tools/quick.py [folder]`:** 3 s, no desktop; run it before every commit. It caught 3 of the lead's 4 deliberate breaks.

## What is broken or weak

- Letting go of a hand, her arm still sweeps over her face (`cursortest` misses it). With clasped hands she may take the left hand, then swap.
- Capes turn inside out over a raised arm (Lazuli). Aldina floating: skirt open at the back. Raiden seated: skirt ~7 px in the seat (`springtest --moves` 25/27).
  Green hair: the tail floats up while held, coat flaps cut into her shorts. `white-hair-top-hat-girl` has no springs.
- Getting up from a half-finished sit she floats a few px for ~3 s. She dips ~2 cm when she stops after idle 3; a pop of ~12 px getting up from the floor.
- Her mood hardly shows in her face. To answer her you must open the chat box first. Jumps to windows near the top of the screen miss (headroom, `physics.js`).
- No clip for a backflip, cartwheel or handstand; 8 clip files are broken (`alice-clips/left-out.md`, X49-X56).
- Older: the main loop can wait on Hyprland's socket (up to 1 s); ~91% of a core while the cursor moves near her; one monitor only; clips' face tracks are
  dropped; Big Screen has no dragging; hand edits of `sound_choices.toml` need a restart; `pop1.ogg` unused until its licence is clear; no About tab.
- `CLAUDE.md` still says Phase 4 is next; `mind.md` and `decisions.md` on `mind-4.1` are a little over 80 lines; part 1 has no line in `changelog.md` yet.

## Next, in the user's order

1. Hear how the mind feels. Open questions: voice A, B or C (blind test; don't reveal the key before the choice), then set `MODEL` in `providers.py`; raise
   the caps from 200 to 500 requests and 80 to 200 plans a day (not answered)? Which character should she have, now that one idea is cancelled?
2. The older tests, then the merge. The user leaves the merge to the new lead; ask for a yes before `main`. Owed: acttest, hosttest, sensetest, paneltest
   (mouse), staytest, perftest, blendtest, handtest, climbtest, sittest, edgetest, movetest; cursortest on Aldina and Zome and `--cost` on a quiet PC.
3. Split `main.js` in small steps, same behaviour, while nobody else edits it (`AUDIT.md`, part 4).
4. Solid body part 2: body shapes from her skin, arms pushed out every frame, skirt strands in a ring, capes, hair resting on her, sitting, the cursor
   catches a hem, quality levels. Part 3: every clip on every model checked offline. One part per fresh session, then stop for the user.
5. 6-8 calm idles, held 20-40 s (show the list before changing `animations.json`). The rest of step B (touch in 3 levels, throwing, her voice), step C
   (clip library instead of the Moves tab, "Tell Claude" feedback, git-ignored `docs/taste.md`).
6. Waiting for the user: clip numbers from the sheets; `vesper.vrm`, made by hand in VRoid; hand tests of rounds 3.4-3.8; does Noctalia show a mic light?

The user's full words for 4 and 5: `polish-P2.md`, `polish-P3.md`, `polish-B.md`, `polish-C.md` in `~/.local/state/alice-lead/`.

## The user's decisions

- Never merge without a yes; push only after an approved step and a leak check. Ask before installs, sudo, downloads over 200 MB, new skills, and tests that use
  the screen or mouse. Never delete or change files outside your own project folder. Show a worker's question to the user, never answer it for them.
- At most 2 copies of Alice, 6 GB of memory free, one heavy job at a time (the laptop froze on 2026-12-22, cause unknown). Two workers never edit the same file.
- The mind costs $0: Cloudflare's free plan, stop at 9,500 neurons a day. Keys only in `~/.config/alice/secrets.env`: never read, print or log them.
- She may use the actions and moods of `act.js`, nothing else. Personality files stay private; the repo has a neutral example.
- She is honest that she is an AI, invents no memories, causes no guilt. Memory can be seen, edited and deleted; nothing from private apps.
- Amitaro is her only voice: audio never in the repo, credit and a link to the terms, "all-ages use only". Read the terms again before training a voice.
- Tests: only what the change can break; the full set before a merge. Audit approved: drop `blendtest` and `stucktest`, a fresh session checks "fixed".
- Not now: Hebbian links, mind cubes, Mind Scan, local AI. The realistic avatar is closed. No VRoid plugin.

## What the user liked and disliked on 2026-12-22 (from their messages)

- **Liked:** walking with weight and a short clean stop; turning before she walks; the calmer hair and clothes, after three rounds; the five ideas in
  `alice-research/1-alive.md`; the chat box works; short reports (15 lines at most), one film, the weakest thing named.
- **Disliked, body:** hair that floats, a skirt that flies up or sticks out, hands and arms through her body, the wrong hand across her chest, following the cursor
  too little, a full-body laugh or "knocked over" from one poke, the springy sway in the air, the 25 s wait, pops and chimes, the realistic avatar style.
- **Disliked, mind:** sounding like a polite assistant; "Watch me!" for a backflip she can't do; "do whatever you feel like" without a real choice; answers that take
  7-15 s. Late in the evening the user cancelled one character idea. No word yet on the evening's steps, so ask.
- **Disliked, work:** "fixed", "can't" or "ok" without proof: they saw the stuck skirt while `./alice check` said ok. Look at every film first.
