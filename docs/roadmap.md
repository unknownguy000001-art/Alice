# Roadmap: Phases 0–7

Goal: a 3D anime companion on the Linux desktop (Hyprland/Wayland) that walks, jumps, climbs and flies around the screen,
sits on windows, notices what the user does, talks by voice, acts on her own, and controls the computer within limits
the user sets. Inspired by Mate Engine and Kyndred's "Yuki" videos; ideas are reused, not code or the default avatar.
What landed when: `docs/changelog.md`. What is going on now: `docs/status.md`.

**Limits that shape the later phases:** 6 GB of VRAM can't hold her rendering + a local LLM + STT + TTS at once, so STT
runs on the CPU, local LLMs stay small (3–4B, quantized), and heavy thinking and vision go to the cloud. While a
fullscreen game or video runs she hides and draws nothing.

## Done

- **Phase 0, feasibility (2026-12-18):** overlay proven; stack (b) chosen (`docs/decisions.md`).
- **Phase 1, body (2026-12-18):** VRM 0.x/1.0, idle/walk/fall, window tops as platforms, drag and throw, tray, settings file.
- **Phase 2, movement (2026-12-20):** jump, climb, hang, fly, sit, lie, lean, peek, sleep; the body brain; fullscreen
  hiding; the life layer; Mate Engine parity; the settings panel.
- **Phase 3, awareness (2026-12-21):** senses (apps, away, battery, temperature, time of day, music, notifications),
  reactions and their strength, her own sound stream and packs, her ear, alarms, timers and focus sessions.

## Next

- **Phase 4, mind:** `docs/phase4-plan.md` (its decisions: `docs/decisions.md`).

## Later

### Phase 5, voice
- STT on the CPU: faster-whisper or whisper.cpp. Push-to-talk, default `SUPER+ALT+T` (configurable, checked against
  existing binds); a wake word maybe later.
- TTS, pluggable per character: Japanese VOICEVOX (its credit shown in the UI), English Kokoro, optional cloud TTS,
  optional GPT-SoVITS-style cloning only of voices the user may use (`docs/conventions.md`).
- Lip sync from visemes or audio loudness; subtitles, speech and thought bubbles; English or Japanese per character.
- Ideas: HeadTTS (Kokoro with phoneme timestamps and visemes; licence not checked yet); VOICEVOX `audio_query` gives
  every vowel's timing, which maps straight onto the VRM visemes a/i/u/e/o; small head nods driven by her voice's
  loudness (the additive layers in `motion.js`).

### Phase 6, hands
- Tools: open, close, move, focus windows; switch workspaces (`hyprctl dispatch`, Lua syntax: `docs/hyprland.md`);
  notifications (`notify-send`, shown by Noctalia); typing (`wtype` / `ydotool`); clipboard (`wl-copy` / `wl-paste`);
  volume (`wpctl`); media (`playerctl`); open URLs and files; screenshots. She may move windows herself (push one,
  ride it), permission-gated.
- Three permission tiers in a config file the user edits: **free** (notify, media, open apps), **ask** (typing into
  windows, moving or closing windows, running commands), **never** (deleting files, sudo, sending messages as the user,
  payments, passwords). Every action is logged; a kill-switch hotkey freezes her and cancels all actions. No arbitrary
  shell from the LLM: only the defined tools. Mood and memory never change a tier.
- Ideas: virtual props in her own scene (a ball, a swing, a shelf) that collide with the windows' rectangles (touches no
  window, so no permission needed). References for app control, both listed as MIT (check their LICENSE files first):
  `hypruse` (github.com/IlyasKhallouki/hypruse), `agent-sh/computer-use-linux`.

### Phase 7, character packs and vision
- Packs are plain text in `characters/<id>/`: `model.vrm` (user-supplied, git-ignored), `personality.md`, `voice.json`
  (engine, voice id, language, speed, pitch), `expressions.json` (emotion → VRM expression), `animations.json`
  (optional overrides), `pack.json` (name, credits, licence notes). A picker in the tray and the panel; hot-swap without
  a restart; a guide for writing packs.
- Vision (awareness level 3, optional, cloud): an occasional `grim` screenshot to a vision model, behind a blocklist
  (password managers, banking, private chats: today's `private_apps` / `private_titles`), a pause hotkey, and a visible
  indicator while it is on.
- Ideas: combo actions when two characters run at once (waving at each other, reacting when one is picked up); UI
  languages; several instances (`ALICE_UNIT` / `ALICE_SETTINGS` already allow it); tinting her light from the desktop
  (needs screen capture, so the vision rules apply).
