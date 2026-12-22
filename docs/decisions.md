# Decisions (dated; newest at the end of each part)

A decision is changed only by the user or by their vision file. When one changes, edit its line and add the new date.

## The vision (2026-12-22): wins over every older line below

The whole text is private (`~/.config/alice/vision.md`). What it decides for the code:

- **Work:** decide without asking; commits, merges and pushes also to `main` after a leak check; downloads from official pages up to 30 GB in
  total, 40 GB of disk left free; packages only inside the project. Needs the user: `~/Projects/alice-needs-you.md`.
- **Body:** only Lazuli is made perfect. Anime style, no jiggle, every move with a reason, long calm idles as the base, big moves rare. This
  replaces "Mate Engine parity is the goal" and "special clips play by themselves, rarely".
- **Home:** the desktop is her house, each workspace a room, and she has a corner of her own (bed, desk, lamp, a shelf that fills up).
- **Voice:** Japanese with English subtitles, designed from a written description (Irodori-TTS), never cloned from a real person; backup
  AivisSpeech. It replaces the pops and chimes, and "Amitaro is her only voice". The RTX is for the voice: no local language model beside it.
- **Mind:** Cloudflare's free plan, stopped below 9,500 neurons a day; that is the only limit, the 200 requests a day are gone. Her own
  behaviour goes on without it. Ready-made reactions at once, the clever line after.
- **What may be sent:** the active app, its window title and the music, but never of a private app (password managers, banks, mail, messages,
  private browser windows, the user's own list). Screenshots never leave the laptop.
- **She speaks first** and reacts 6-10 times an hour, more when ignored, quiet in fullscreen, calls and focus time. The slider stays.
- **What she may do:** fixed tools only (open an installed app, music and volume, move, tidy, minimize and restore windows, switch workspace
  when the user isn't typing), with a log, and one key that stops everything. Never: close windows, delete or change files, send, buy, type,
  touch passwords. Pranks put everything back within 10 seconds.
- **Settings:** one short page with what matters, the rest under "Advanced".
- **Honest:** says she is an AI when seriously asked, claims no move or memory she doesn't have, no guilt when the user leaves.

## Body and desktop (Phases 0–2)

- **2026-12-18 Stack (b):** a GTK4 layer-shell host (Python) running three.js + three-vrm in WebKitGTK 6. The only stack with
  native click-through on Hyprland (input region on a layer surface); three-vrm renders VRM 0.x and 1.0 correctly; Godot
  rendered see-through skin and crashed 2 of 8 starts; Electron needed `no_focus` polling. Fallback: the same page in
  Electron. Evidence: `docs/archive/phase0-report.md`.
- **2026-12-18 72 fps, not 60:** 60 on the 144 Hz panel alternates 14/21 ms frames (judder); 72 = 144/2 paces evenly. All
  rates are 144/n; 144 only while dragged (the iGPU can't hold it otherwise). Replaces the brief's "locked 60 fps".
- **2026-12-18 Render on the Intel iGPU** with NVIDIA hidden from EGL/GLX/Vulkan (`render.gpu = "igpu"`), so the RTX 3050
  stays asleep for AI work.
- **2026-12-18 WebKit feature `PreferPageRenderingUpdatesNear60FPS` off:** otherwise WebKit picks 72 on 144 Hz and halves
  it in the power-saver profile. Env vars did not help (the web process is sandboxed).
- **2026-12-18 One full-screen surface + input region:** a body-sized surface moved by margins saved little and cost
  Hyprland more.
- **2026-12-18 Start her with `systemd-run --user`** (`./alice`), never as a terminal child: Hyprland swallows terminals.
- **2026-12-19 Control over D-Bus, never signals** (the SIGUSR1 freeze, `docs/conventions.md`).
- **2026-12-19 Mate Engine parity is the goal for the body;** its assets are used locally, its code never (`docs/conventions.md`).
- **2026-12-20 Clips first, code second** for every motion problem (`docs/conventions.md`).
- **2026-12-20 `assets/animations/` stays fully git-ignored, CC0 clips included.** A commented line at the end of the clip
  rules in `.gitignore` would un-ignore `cc0/` only.
- **2026-12-20 Keep all Quaternius clips:** stand idles, walks and poke reactions also play by themselves, rarely; the special
  ones are rare extras or menu-only. The "climb clip backwards" way down was removed. Keep `hand_notice_px` at 60.
- **2026-12-20 The settings panel lives inside her overlay** (HTML/CSS), not a GTK window, so Hyprland never tiles it and no
  window rule is needed (the old item A8 was dropped).
- **2026-12-22 Walking, the user's choice of takes:** start take 1, turn left take 1, turn right take 1: weight and anticipation
  (the knee bend at the start of the clips stays). Stopping: no clip, a short clean stop as before. All takes stay on the Moves tab.
- **2026-12-22 The clips move her, not the other way round** (`gait.js`): her place comes from the turn, start and stop clips' own
  travel, and in the walk loop from the foot on the ground, so her feet don't slide.
- **2026-12-22 Walking approved** by the user after the live test.
- **2026-12-22 Our own spring steps instead of three-vrm's** (`springs.js`): its update depends on the frame rate and most models have
  gravity 0. Only hair, skirt, sleeves, ribbons, ears, tails and accessories get weight; a part whose name doesn't tell stays as the
  model has it. Must work for any model; weights and breeze are kept per model.
- **2026-12-20 Noctalia's bar state is polled every 250 ms in-process:** Noctalia has no event or hook for it.

## Awareness (Phase 3)

- **2026-12-20 Phase 3 rules:** one sense path, the privacy marker test, one shared reaction limit, her night = quiet hours
  (one pair of hours, two switches: "she sleeps then", "she is quiet then"), never waiting.
- **2026-12-20 Her ear** analyses only the allowed music app's own stream (never the whole output, never the microphone),
  only while it plays, and keeps nothing. With "She listens" off she dances whenever an allowed app plays.
- **2026-12-20 Her sound player uses `paplay`, not `pw-cat`:** pw-cat reads its input inside its audio thread, so a pause
  in her sounds waits there. An open stream keeps the sound chip awake, so `[sound] keep_open = "mains"`.
- **2026-12-20 Alarms are one-off** (no repeat days, snooze or labels); Tray → "Set an alarm" opens the panel.
- **2026-12-21 Per-action sound choices live in `~/.config/alice/sound_choices.toml`,** not settings.toml (settings.py
  rejects unknown keys); the old `[sound]` on/off switches are retired.
- **2026-12-21 Phase 3 merged into `main`** by the user's decision, with some tests still owed (`docs/status.md`).

## Mind (Phase 4, the user's answers of 2026-12-21)

- **Models:** chat on Claude Sonnet 5.5; background jobs (memory extraction, emotion scoring, diary) on Claude Haiku 5.5.
  Both selectable; the backend is switchable (cloud now, a local model in round 4.9). Prices and API parameters are
  **not** written in the docs: round 4.1 reads the current model IDs and parameters from docs.claude.com when it builds.
- **Key:** `~/.config/alice/secrets.env` (chmod 600), variable `ALICE_ANTHROPIC_API_KEY` (never `ANTHROPIC_API_KEY`).
  Never in the repo, logs or settings.toml.
- **Language:** she answers in the user's language.
- **What she may send:** what the user types, the app class (never for private apps), idle time, time of day. Off by
  default: window titles, song titles, notification texts. Never in Phase 4: screenshots, the clipboard.
- **Cap:** 200 requests a day, hard.
- **Memory database:** in `~/.local/share/alice/`.
- **Python only** (NumPy; `kernel.py` is the one math boundary). No Rust.
- **Personality:** `personality.md` is drafted in round 4.1: a slowly growing bond, no unlock levels, no guilt-tripping.

## Docs

- **2026-12-21 Lean docs:** `docs/index.md` + small topic files; `docs/status.md` and `docs/changelog.md` replace
  `PROGRESS.md`; old docs are in `docs/archive/`.
