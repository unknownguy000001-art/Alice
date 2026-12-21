# Alice

An AI desktop companion for Linux. A 3D anime character (any VRM model you supply) lives on your Hyprland desktop: she
walks, jumps, climbs and flies around the screen, sits on and rides your windows, sleeps, dances to your music, and
notices what is going on (the app you are in, your battery, notifications, being muted). You can drag, throw, poke and
pat her. Clicks pass through everywhere except her body.

Work in progress: body, movement and awareness work; chat with an LLM, voice, and computer control (behind permission
tiers and a kill switch) come next.

## How it is built

- A Python host (GTK4 + gtk4-layer-shell) shows one transparent, full-screen layer surface on Hyprland's overlay layer;
  its input region follows her body, so the rest of the screen stays clickable.
- Inside it, a WebKitGTK page renders her with three.js and @pixiv/three-vrm (VRM 0.x and 1.0, spring bones,
  expressions) on the integrated GPU.
- Her world comes from Hyprland's IPC (window tops are platforms) and D-Bus (tray, media players, notifications).

## Run it

Needs Hyprland 0.57 (its config is Lua) on Arch/CachyOS. The packages are listed in `DEPENDENCIES.md`.

```
./setup.sh     # fetches the JS packages and a sample model; prints any missing pacman packages
./alice        # start her (./alice stop, ./alice check, ./alice log)
```

Settings: right-click her (or the tray icon) → Settings, or `~/.config/alice/settings.toml`.

## Licence

The code is MIT (`LICENSE`). Animation clips, avatars and sounds are not in this repository: each person downloads
them, and each comes with its own terms (`assets/animations/CREDITS.md`, `assets/sounds/CREDITS.md`).
