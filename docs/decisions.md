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

## Mind (Phase 4, the user's answers of 2026-12-21, changed 2026-12-22)

- **2026-12-22 The mind costs $0, no paid API** (replaces Claude Sonnet and Haiku). Chat runs on Cloudflare Workers AI, free plan,
  model `@cf/google/gemma-4-26b-a4b-it`, through its OpenAI-compatible address, with reasoning off. The backend stays switchable
  (`providers.py`), but only this one is built, beside the pretend mind for tests; a local model comes in round 4.9.
- **2026-12-22 The free amount** is 10,000 neurons a day. Requests stay under about 2,500 tokens, actions included. The chat box
  shows what is left today; when it runs out she says so in a short line and never freezes.
- **2026-12-22 She can use every action and mood in `act.js`, nothing else:** no shell, no files, no other apps.
- **Keys:** `~/.config/alice/secrets.env` (chmod 600), `ALICE_CF_ACCOUNT_ID` and `ALICE_CF_API_TOKEN`. Only the app loads them:
  never read, printed or logged by anyone else, never in the repo or settings.toml.
- **Language:** she answers in the user's language.
- **What she may send:** what the user types, the app class (never for private apps), idle time, time of day. New on 2026-12-22
  (round 4.1): what kind of app that is ("a terminal"), her own pose, place and tiredness, and which moves are possible. Off by
  default: window titles, song titles, notification texts. Never in Phase 4: screenshots, the clipboard.
- **2026-12-22 Her own life (round 4.1b):** she plans what she does next by herself, at most 80 of the 200 requests a day, a slider for how active.
  Newly sent, also without the user typing: her place, pose and tiredness, her last moves, the time, the app class and kind, what has just
  happened (back after n minutes, another app, music started or stopped, evening). Never a title, never a private app. Nothing while they are away.
- **2026-12-22 We stop at 9,500 neurons a day,** chat included.
- **Cap:** 200 requests a day, hard. It comes before the free amount is used up: 200 of the largest requests are ~6,100 neurons.
- **2026-12-22 Memory:** SQLite in `~/.local/share/alice/`, a file for each personality, no new packages. With each message up to 6 facts, 2 old
  messages of the user and the last exchanges go to Cloudflare, also when she speaks first; nothing else of it. Nothing from private apps.
  The user can see, change and delete everything; deleted means gone from the file. Only what is in it counts as a memory.
- **2026-12-22 Also newly sent:** her mood in words, with the reason ("they threw you across the screen").
- **2026-12-22 She may speak first,** a few times an hour at most, never in fullscreen; a slider with off.
- **Python only** (NumPy; `kernel.py` is the one math boundary). No Rust.
- **2026-12-22 Personality:** the user's own version is private: `~/.config/alice/personality.md`, only on their laptop, never in the repo,
  its text never in docs, tests, logs or commit messages. The repo has a short neutral example (`app/defaults/personality.md`). For every
  personality: no guilt-tripping, no made-up memories, honest that she is an AI when asked, no unlock levels.
- **2026-12-22 Words match moves:** she only says she does a move if she does it; when the choice is left to her, she always makes a real move.
- **2026-12-22 The user is on Cloudflare's Free plan** and has agreed that the chat messages go there. Real requests in tests: only with the user's yes, each time.

## Docs

- **2026-12-21 Lean docs:** `docs/index.md` + small topic files; `docs/status.md` and `docs/changelog.md` replace
  `PROGRESS.md`; old docs are in `docs/archive/`.
