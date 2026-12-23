# Changelog

One line per finished round, newest last: date · branch · what landed. Rounds up to 2026-12-21 are described in full
in the archived `PROGRESS.md` and phase reports (`docs/archive/`).

- 2026-12-18 · `phase-0-spike` · Phase 0: transparent click-through overlay proven; stacks (a) Electron, (b) WebKit
  layer-shell, (c) Godot compared; (b) chosen.
- 2026-12-18 · `phase-1-body` · Phase 1: VRM load, idle/walk/fall, window tops as platforms from Hyprland IPC, drag and
  throw, tray, settings file, frame policy, screencast cap. Tested by the user and merged.
- 2026-12-19 · `phase-2-movement` · Round 1: clips for every state; jump, climb, hang, fly, sit, sleep; the body brain;
  fullscreen hiding and the hide hotkey.
- 2026-12-19 · `phase-2-movement` · Round 2: freeze fix (SIGUSR1 → D-Bus control), downloaded clip packs, `.vrma`
  loading, the life layer.
- 2026-12-19 · `phase-2-movement` · Round 3: poke and hard fall fixed, Mate Engine clips converted locally, windows
  redesign (lean, peek, dangle, lie, dance, hover), power modes.
- 2026-12-19 · `phase-2b-mate-parity` · Round 4: hands on edges, climbs that always end, the whole desktop, Mate
  Engine-style dragging, flying, Mate Engine parity features, frame rates 144/n.
- 2026-12-19 · `phase-2b-mate-parity` · Round 5: contact-anchored climbing (`ledge.js`), seated legs (`legs.js`), the bar
  shown/hidden live.
- 2026-12-20 · `phase-2b-mate-parity` · Round 6: Blender tools, Quaternius clips, hands while hanging, hand holding, dead
  blending, `drape.js`, `act.js`, the settings panel in her overlay, the special-workspace crash. Phase 2 merged.
- 2026-12-20 · `phase-3` · 3.0: memory check (resizing piled up GPU buffers).
- 2026-12-20 · `phase-3` · 3.1: resize fix, memory in her log, recovery after a page crash.
- 2026-12-20 · `phase-3` · 3.2: senses part 1, the Awareness tab, private titles.
- 2026-12-20 · `phase-3` · 3.3: `reactions.toml`, strength Focus / Cozy / Playful.
- 2026-12-20 · `phase-3` · 3.4: music titles without waiting, notifications as a D-Bus monitor, Do Not Disturb.
- 2026-12-20 · `phase-3` · 3.5: her own sound stream (`paplay`), sounds, she notices being muted.
- 2026-12-20 · `phase-3` · 3.6: her ear (beat / calm / none) on the music app's own stream.
- 2026-12-20 · `phase-3` · 3.7: alarms, timers, focus sessions.
- 2026-12-21 · `phase-3` · 3.8: sound packs and picker, per-sound options, muted/unmuted sounds, the music nod.
- 2026-12-21 · `phase-3` · Round A: per-action sound backend, sound library, preview.
- 2026-12-21 · `phase-3` · Round B: per-action sound picker on the Sound tab, sounds for hard wall hits.
- 2026-12-21 · `phase-3` · Sound fix: Test always plays, files prepared at start, `tools/soundcheck.py`. Phase 3 merged.
- 2026-12-21 · `phase-4-mind` · Phase 4 planned (nothing built).
- 2026-12-21 · `docs-lean-base` · Docs reorganised: `docs/index.md` + topic files; old docs archived.
- 2026-12-22 · `polish-feel` · Movement, step 1: `tools/motiongen` and 12 takes; walking by clips (`gait.js`), Moves tab rows, `tools/walktest.py`, `tools/showtest.py`.
- 2026-12-22 · `polish-feel` · Movement, step 1.5, approved: hair and clothes with weight (`springs.js`), calm long skirts, hands stay out of her, clean model switches, skirt tucked in while she floats; sliders per model, `tools/springtest.py`, `armtest.py`, `switchtest.py`.
- 2026-12-22 · `mind-4.1` · 4.1 to 4.1f: chat, plain-word answers with a tag, her own life, quick reactions, memory (SQLite), mood, speaking first, personality switch; `tools/mindtest.py`.
- 2026-12-22 · `polish-feel` · Solid body part 1: she follows the cursor, takes the hand on its side; `tools/quick.py`.
- 2026-12-23 · `main` · The vision's rules; her mind and the new body in one place; `main.js` split into ten parts with a plug-in place (`parts/`); tests stay on the desktop they were started from.
- 2026-12-23 · `main` · She reacts to what is on the screen and waits for Claude Code; Japanese lines with subtitles; 16 faces; the short settings page.
- 2026-12-23 · `polish-feel` · Her voice runs: six designed voices and a page to compare them; `./alice do`.
- 2026-12-23 · `mind` · The surprise card keeps clear of the chat box; yesterday's diary is there 2 s after a login and nothing of the day is lost at shutdown; her own lines carry tags for her voice.
- 2026-12-23 · `body` · No hand over her face in waves, greetings and gestures; hair and skirt fall and land softly; she kneels on the floor with her skirt down; soft shadows where she touches things.
- 2026-12-23 · `main` · Voice, mind, home and body together: three voices (Opal is hers), her corner and first minute, surprises and yesterday, small deeds and pranks, clean hands and skirt.
