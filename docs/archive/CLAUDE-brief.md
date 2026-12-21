# AI Desktop Companion — Project Brief

A 3D anime AI companion that lives on my Linux desktop with her own body: she walks, jumps, climbs and flies around the screen, sits on windows, understands what I'm doing, talks to me by voice, acts on her own, and can control my computer within limits I set.

Inspiration: Mate-Engine (VRM desktop pet) and Kyndred's "Yuki" videos (sits on windows, reacts to being muted, opens apps, spams notifications). Goal: go further than both. Build it new for Hyprland/Wayland; reuse ideas, not Mate-Engine's Unity code or its copyrighted default avatar.

---

## My machine (verified)

- Lenovo LOQ 15 laptop: i5-12450HX, 23 GiB RAM, 23 GiB swap
- Hybrid graphics: Intel UHD (Alder Lake-S) + **NVIDIA RTX 3050 Laptop, 6 GB VRAM**
- CachyOS, **Hyprland 0.57.2**, Noctalia shell (Quickshell-based bar, top, 26 px reserved), fish shell, tmux
- One monitor: eDP-1, 1920x1080 @ 144 Hz, **scale 1.5**, so the logical desktop is 1280x720. `hyprctl` reports logical coordinates.
- I also boot this project from a second SSD, so everything stays inside this repo and must work on a fresh checkout (a setup script plus a list of dependencies).

**Constraints that follow:**
- 6 GB VRAM can't hold avatar rendering + a local LLM + STT + TTS at once. STT runs on the CPU, local LLMs stay small (3–4B, quantized), and heavy thinking/vision goes to the cloud.
- Render the overlay on the Intel iGPU by default (transparent windows on NVIDIA under Wayland can be buggy), and keep CUDA for AI. Test both.
- Hyprland config syntax changes between versions. **Check the syntax for 0.57 (window rules, IPC events) against the installed version; don't assume older syntax.**
- When a fullscreen game or video is running, she hides or sleeps and drops to ~0 GPU.

---

## Architecture

### 1. Body (renderer + overlay)
- One fullscreen, transparent, always-on-top overlay per monitor. **Clicks pass through everywhere except her body** (input region follows her silhouette/bounding box).
- Loads VRM 0.x and 1.0 models with MToon, spring bones (hair/skirt), expressions and visemes.
- Smooth animation blending (no snapping between clips) and a locked 60 fps target, with an option for 144.
- Candidate stacks, to be compared in Phase 0:
  - (a) three.js + @pixiv/three-vrm in a webview (Tauri/WebKitGTK or Electron) with Hyprland window rules
  - (b) a GTK4 + gtk4-layer-shell window hosting the webview (true layer-shell overlay, real input regions)
  - (c) Godot 4 with a VRM addon
  
  Pick by what actually gives transparency + click-through + smooth fps on THIS machine.

### 2. Physics world
- Platforms = screen bottom + top edges of every visible window, updated live from the Hyprland IPC event socket (open/close/move/resize/workspace change). Respect the 26 px Noctalia bar.
- Gravity, falling, landing, jumping between windows, climbing window sides, hanging from ledges, flying/floating, sitting on edges with legs over the front, peeking from behind windows.
- If her window closes or moves, she falls or rides it.
- She can move windows herself (`hyprctl dispatch movewindowpixel` etc.), e.g. push a window, ride it — permission-gated.
- I can drag her, throw her (with momentum) and poke her (reactions).

### 3. Body brain (no AI, always running)
- A behaviour system (utility AI or state machine) driven by mood, energy, boredom and attention: wander, nap, follow the cursor, sit near my active window, explore, get bored and fly around, sleep at night.
- Runs cheaply every frame/tick and never waits on the LLM.

### 4. Awareness
- Level 1 (always on): focused app/class/title, time in an app, idle time, time of day, now playing (`playerctl`), battery, workspace.
- Level 2 (events): her audio stream muted or volume changed (`pactl subscribe` / `wpctl`; her stream must show up in the mixer under her name), notifications, devices plugged in, low battery.
- Level 3 (optional, cloud): occasional screenshots (`grim`) to a vision model. Needs a **blocklist** (password managers, banking, private chats), a pause hotkey and a visible indicator while it's on.

### 5. Mind (LLM)
- Provider-agnostic backend: local (Ollama / llama.cpp, small model) and cloud (OpenAI-compatible + Anthropic API), switchable in settings, with a "local only" mode.
- Tool calling for computer actions. Structured output for emotion + animation + speech.
- Proactive: event triggers + timers start conversations. I set a talkativeness slider and quiet hours.
- Memory: SQLite of facts I tell her + rolling conversation summaries, per character.
- API keys live in `~/.config/<app>/secrets.env` (chmod 600), never in the repo or logs.

### 6. Voice
- STT: faster-whisper or whisper.cpp on the CPU. Push-to-talk default `SUPER+ALT+T` (configurable), with an optional wake word later.
- TTS, pluggable per character:
  - Japanese: VOICEVOX (show the required credit in the UI)
  - English: Kokoro
  - Optional cloud TTS
  - Optional GPT-SoVITS-style cloning **only of voices I have permission to use** — no voice cloning of real voice actors/anime characters.
- Lip sync from visemes or audio amplitude. Subtitles/speech bubbles and thought bubbles.
- She speaks English or Japanese (per character, switchable).

### 7. Hands (computer control) + safety
- Tools: open/close/move/focus windows, switch workspaces (`hyprctl dispatch`), notifications (`notify-send`, shown by Noctalia), typing (`wtype`/`ydotool`), clipboard (`wl-copy`/`wl-paste`), volume (`wpctl`), media (`playerctl`), open URLs/files, screenshots.
- Three permission tiers, editable in a config file:
  - **free**: notify, media, open apps
  - **ask**: typing into windows, moving/closing windows, running commands
  - **never**: deleting files, sudo, sending messages as me, payments, passwords
- Every action is logged. **Kill-switch hotkey** freezes her and cancels all actions.
- No arbitrary shell execution from the LLM — only the defined tools.

### 8. Character packs
```
characters/<id>/
  model.vrm            # body (user-supplied; never committed if licensed personal-only)
  personality.md       # who she is, speech style, likes, quirks, relationship to me
  voice.json           # engine, voice id, language, speed, pitch
  expressions.json     # emotion -> VRM expression mapping
  animations.json      # optional per-character overrides
  pack.json            # name, credits, license notes
```
- Character picker in the tray/settings, hot-swap without restarting.
- Packs are plain text so I (or Claude) can write/edit them easily.
- `characters/` model files are git-ignored by default.

### 9. Animations
- Needed: idle variants, walk, run, jump, fall, land, climb, hang, fly, float, sit (edge + ground), sleep, wave, dance, drag/held, thrown, poked, emotional reactions.
- Sources: Mixamo (retarget FBX to VRM humanoid), VRoid motion packs (.vrma), Booth. Write a retarget/convert script. Track each clip's source and license in `assets/animations/CREDITS.md`.

---

## Build phases (do ONE phase per session; stop and let me test at the end of each)

- **Phase 0 — Feasibility spike.** Prove the overlay on this machine: transparent, always on top, click-through except on a test model, 60+ fps, iGPU vs dGPU. Compare stacks (a)/(b)/(c), then recommend one with evidence. No feature work yet.
- **Phase 1 — Body.** Load a VRM, idle + walk + fall, window tops as platforms via Hyprland IPC, drag and throw, tray icon, settings file.
- **Phase 2 — Movement.** Jump, climb, hang, fly, sit with legs over the edge, sleep, plus the body-brain behaviour system so she moves on her own. Fullscreen-app detection, so she hides.
- **Phase 3 — Awareness.** Level 1 + Level 2 signals, with reactions (muted → she notices, etc.).
- **Phase 4 — Mind.** LLM backend (local + cloud), chat bubble UI, emotions → expressions/animations, memory, proactive talking.
- **Phase 5 — Voice.** STT push-to-talk, TTS engines, lip sync, Japanese/English.
- **Phase 6 — Hands.** Tool system with permission tiers, action log and kill switch.
- **Phase 7 — Packs + vision.** Character packs and picker, pack-writing guide, optional screen vision with blocklist.

---

## Repository

- GitHub: https://github.com/unknownguy000001-art/Alice (public, MIT, branch `main`), owned by my active `gh` account `unknownguy000001-art`. I have a second gh account (`snietsk6205`) — never use it for this repo.
- The repo is **public**: anything committed is visible to everyone. Secrets, memory databases, logs, screenshots and model/voice files are git-ignored and must stay out.
- Push after each working step. Use a branch per phase (`phase-0-spike`, `phase-1-body`, …) and merge into `main` when I've tested it.

## Working rules for Claude Code

- **Clips first, code second:** for any motion problem, first find a real clip (Mate Engine, Quaternius, Mixamo, Booth, VRoid), fix or adapt it in Blender with the `tools/blender` scripts if needed, and use runtime code only to place her in the world (hands on edges, feet on surfaces, look-at) and for subtle procedural overlays (breathing, sway, eye darts, voice nods). If a needed clip must be downloaded by me, give me an exact list instead of faking it with code.
- Commit to git after each working step with clear messages. Keep a `PROGRESS.md` with what's done, what's next and known bugs, so a new session can resume.
- Ask before installing system packages (`pacman`/`paru`) or editing my Hyprland/Noctalia config — show the exact change. Never edit `~/.config/hypr` directly without asking; prefer a separate sourced file.
- Write a `setup.sh` + `DEPENDENCIES.md` so the project works on my other SSD.
- Test things on the real desktop and tell me exactly what to look at when you need my eyes.
- Keep it fast: profile CPU/GPU, and keep idle usage low.
- Never commit secrets, models I don't have redistribution rights to, or third-party voices.
