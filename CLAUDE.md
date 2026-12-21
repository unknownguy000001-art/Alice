# Alice: an AI desktop companion

A 3D anime companion (a VRM model) that lives on the user's Linux desktop: she walks, jumps, climbs and flies around
the screen, sits on windows, notices what the user is doing, and will talk by voice, act on her own and control the
computer within limits the user sets. Built new for Hyprland/Wayland. Phases 0–3 (body, movement, awareness) are done;
Phase 4 (mind) is next.

Before any task, read docs/index.md, then only the files it points to for that task. Never read the whole docs folder or docs/archive/.

## The machine

- Lenovo LOQ 15: i5-12450HX, 23 GiB RAM, 23 GiB swap; Intel UHD iGPU + NVIDIA RTX 3050 Laptop (6 GB VRAM).
- CachyOS, Hyprland 0.57.2, Noctalia shell (bar at the top, 26 px), fish, tmux. One monitor: eDP-1, 1920x1080 @ 144 Hz,
  scale 1.5.
- The project also boots from a second SSD: everything stays inside this repo and must work on a fresh checkout.

## Run and test

```
./setup.sh                 # fresh checkout: npm packages, sample model, imports; prints missing pacman packages
./alice                    # start her; also: stop, restart, check, log
./alice check              # after any restart: does everything work?
python3 tools/sensetest.py; python3 tools/acttest.py; python3 tools/hosttest.py    # quick and mouse-free
```

Every other test moves the pointer, types or opens windows: warn the user first. All tests: `docs/setup.md`.

## Main rules

- One phase per branch, one round per session. Stop at the end of each round for the user's test, and say exactly
  what to look at on the real desktop.
- Ask before installing system packages (`pacman`/`paru`) or changing the Hyprland or Noctalia config, and show the
  exact change. Never edit `~/.config/hypr` directly; prefer a separate sourced file.
- Hyprland syntax changes between versions: check it against the installed version (`docs/hyprland.md`).
- The repo is public. Never commit secrets, memory databases, logs, screenshots, or models, clips, sounds or voices
  without redistribution rights. Stage files by name. Git, licence and privacy rules: `docs/conventions.md`; read it
  before committing.
- Clips first, code second for any motion problem (`docs/conventions.md`). If the user must download a clip, give an
  exact list instead of faking it in code.
- Her body never waits on anything, the LLM included. No arbitrary shell from the LLM: only defined tools.
- Keep it fast: profile CPU and GPU, keep idle usage low (`docs/performance.md`).
- Trust the code over the docs. When they disagree, fix the doc and tell the user.
- Keep `setup.sh` and `DEPENDENCIES.md` current, so a fresh checkout works.

## Handoff between sessions

- `docs/status.md` replaces `PROGRESS.md`. At the end of every round, REPLACE the finished items in `docs/status.md`
  (each finished round becomes one line in `docs/changelog.md`) and keep `docs/status.md` under ~80 lines.
- The user's prompts start with "Read CLAUDE.md first".

## Docs

- A new fact goes into the one file `docs/index.md` names for its topic; other files point to it.
- When a doc passes ~80 lines or two files repeat a fact, tell the user and offer to split or merge them.
