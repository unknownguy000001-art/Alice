# Alice: an AI desktop companion

A 3D anime companion (a VRM model) that lives on the user's Linux desktop: she walks, jumps, climbs and flies around
the screen, sits on windows, notices what the user is doing, talks by voice, lives by her own plans and does small things on
the computer within fixed limits. Built new for Hyprland/Wayland. Body, movement, awareness and a first mind are built; now
she gets her voice, her house and her surprises.

**The user's private vision, `~/.config/alice/vision.md`, wins over every file here.** Read it first; never quote or commit it.
What it changed: `docs/decisions.md`, "The vision (2026-12-22)".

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

Every other test moves the pointer, types or opens windows: only on a hidden desktop. All tests: `docs/setup.md`.

## Main rules

- Don't stop to ask the user: decide, note it in one line, go on. What truly needs them (a password, money, an account) goes
  into `~/Projects/alice-needs-you.md`, and the work continues with the next best way.
- Biggest visible change first. Done means a film somebody looked at; "can't" means three real tries. If something doesn't make
  her more alive, more fun or faster, don't build it.
- Every move needs a reason. No random animations, no jogging, no body jiggle. Lazuli is the model to make perfect; the others
  only have to keep working.
- Never take the mouse or keyboard while the user is at the laptop: test on a hidden copy or a hidden desktop. At most 2 copies of
  Alice, 6 GB of memory free, one heavy job at a time.
- No `sudo` and no system packages by yourself. Never edit `~/.config/hypr` or any other file of the user's outside the project.
- Few tests: `tools/quick.py`, she starts, she doesn't freeze, the changed thing works.
- Hyprland syntax changes between versions: check it against the installed version (`docs/hyprland.md`).
- The repo is public. Never commit secrets, memory databases, logs, screenshots, or models, clips, sounds or voices
  without redistribution rights, nor the user's private words. Stage files by name; leak check before every push, never a force
  push. Git, licence and privacy rules: `docs/conventions.md`; read it before committing.
- Clips first, code second for any motion problem (`docs/conventions.md`).
- Her body never waits on anything, the LLM included. No arbitrary shell from the LLM: only defined tools.
- Keep it fast: profile CPU and GPU, keep idle usage low (`docs/performance.md`).
- Trust the code over the docs. When they disagree, fix the doc and tell the user.
- Keep `setup.sh` and `DEPENDENCIES.md` current, so a fresh checkout works.

## Handoff between sessions

- `docs/status.md` replaces `PROGRESS.md`. At the end of every round, REPLACE the finished items in `docs/status.md`
  (each finished round becomes one line in `docs/changelog.md`) and keep `docs/status.md` under ~80 lines.
- Several workers: one folder, one branch and its own files each; two never edit the same file. The lead merges and films.

## Docs

- A new fact goes into the one file `docs/index.md` names for its topic; other files point to it.
- When a doc passes ~80 lines or two files repeat a fact, tell the user and offer to split or merge them.
