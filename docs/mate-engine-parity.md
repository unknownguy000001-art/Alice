# Mate Engine parity

Goal (2026-12-19): Alice has everything Mate Engine has (features, settings, interactions, animations, models),
rebuilt for Hyprland/Wayland. This file is the checklist: what each Mate Engine feature does and how it feels,
whether Alice has it, and when it gets built. Keep it updated as items land.

**Studied:** a full clone of <https://github.com/shinyflvre/Mate-Engine> at commit `2c5ea6b` ("Prepare 3.4
Features", 2026-01-20, still the latest on 2026-12-19) in `~/Projects/mate-engine`: every script in
`Assets/MATE ENGINE - Scripts/` (avatar handlers, settings, tools, VRM loader, APIs), the three Animator
Controllers (the main scene uses **`AvatarAnimatorControllerV2 1`**), the inspector values in
`Mate Engine Main.unity`, the UI strings (`Languages (UI)_en`), the animation folders, avatars, sounds and DLC
folders. Numbers below come from the controller and the scene, not from guesses.

**Licence rules (Alice stays MIT).** Mate Engine's code is under the "MateEngine Pro License" (copyleft:
derivatives must use the same licence), so Alice's code is written from scratch: Mate Engine was read to
learn *what* each feature does, its options and timings, never copied or translated line by line. Its assets
(animations, models, sounds, textures) are © Shiny, "personal, educational, or non-commercial use is allowed,
attribution required", no separate redistribution: they stay on this PC (converted by `setup.sh` from the local
clone, git-ignored) and are credited to Shiny in `assets/animations/CREDITS.md` and in the tray's About menu.

**Status:** done · partial · missing. **When:** *now* (body, movement, interactions, looks, settings, models:
this round, `phase-2b-mate-parity`), *P3*–*P7* (a later phase), *skip* (with the reason).

---

## 1. Animation system (Animator Controller `AvatarAnimatorControllerV2 1`)

Four layers: Base (body), Face (expression clips), Speak (mouth while a message streams), Eat, Locomotion
(walking, override layer). Transitions are fixed-duration cross-fades:

| State | Clip(s) | In / out (s) | Notes |
|---|---|---|---|
| Intro | PET_INTRO (plays once at start) | → Idle 1.0 at its end | She drops in / appears. |
| Idle | blend tree of 20 idles (`IdleIndex`), speeds 0.4–1 (e.g. PET_IDLE ×0.4, PET_IDLE_9 ×0.75, PET_IDLE_10 ×0.85) | — | Changes idle every `idleSwitchTime` (scene: 10 s) by sliding `IdleIndex` over `idleTransitionTime` (1 s). Husbando: 9 HUS_IDLE clips ×0.65. |
| Drag | PET_DRAGGING (HUS_DRAG) | in 0.25 from anything (0.3 from Sitting); out → Idle 0.25 | Face layer → FACE_DRAG in 0.2, back 0.2. Drag starts on mouse-down on her and lasts at least 0.30 s. |
| WindowSit | 14 sit/lie clips by `WindowSitIndex` (random at snap) | from Drag 0.25; back to Drag 0.2 | PET_SIT_01…07, sit 1, BETA_PET_WINDOW_LAY ×2. |
| Hide Left / Right | PET_HIDE_SHOW_LOOP_LEFT / _RIGHT | from Drag 0.25; back 0.25 | Peeking from behind the screen edge. |
| Head Pat | PET_LAUGHING + FACE_SMILE | in 0.25, out 1.0 | Triggered by rubbing her head (see §2). |
| Intime Region | PET_POSE_3 + FACE_INTIME | in 0.25 (face 0.2), out 0.5 | Cursor resting on her middle: a shy reaction. |
| Sitting | (bubble/taskbar seat clip) | in 0.45, out 0.45 | Taskbar sit; Space while dragging (§2). |
| Sleeping | PET_SLEEPING ×0.6 | in 1.0, out 0.45 | After `sleepTimer` idle (scene 30 s, off by default). |
| Dance | 14 dances (`DanceIndex`) | in 0.5, out 1.0 | Music playing in an allowed app (§3). |
| Big Screen / Screen Saver / Alarm | BIG_SCREEN_01, SCREEN_SAVER_01–04 chained by exit times | 0.4–2.0 | §3. |
| Custom Dance / Wait | mod dances, PET_IDLE_12 while waiting | 1.0–2.0 | §8. |
| Walk Left / Right (Locomotion layer) | PET_WALK_LEFT / _RIGHT | in 1.0, out 0.5 | §3. |
| Talk (Speak layer) | PET_TALKING | 0.05 | While a bubble streams text. |
| Face Loop (Face layer) | FACE_IDLE_1 | — | Idle face; Hair Stroke face FACE_HAIR_STROKE. |

| Feature | Status in Alice | When |
|---|---|---|
| Cross-faded loops + one-shots, weights normalized (no T-pose blends) | done (`motion.js`) | — |
| Idle cycling: Mate Engine switches every 10 s with a 1 s blend; Alice 10–25 s with 2.5 s | done: `[life] idle_switch_time` 10 s, `idle_transition_time` 1 s (Mate Engine's values) | done |
| **Per-clip playback speeds from the blend tree** (many idles at ×0.4, sleep ×0.6) | done: Mate Engine's speeds in animations.json (idles ×0.4–0.85, sleep ×0.6, window lay ×2, dance 7 ×1.25) | done |
| Drag blend 0.25 in / 0.25 out, face FACE_DRAG | done: 0.25 s in and out | done |
| Intro clip at start (PET_INTRO) | done: `intro` state (PET_INTRO), once at start and on a model load, 1 s blend into idle; `[avatar] intro` | done |
| Face layer clips (FACE_IDLE_1, FACE_DRAG, FACE_SMILE, HoverFace, FACE_INTIME) | partial: Alice drives expressions by code (face layer per state); the face clips are blendshape tracks the converter drops | now (map to expressions) |
| Speak layer (mouth moves while a bubble streams) | done: procedural mouth (aa/oh) while a bubble types out | done (real lip sync P5) |
| Husbando mode (male clip set) | done: `[avatar] style = "masculine"` uses `idle_m`/`held_m`/`sit_m`/`dance_m` (HUS_* clips, idles ×0.65) | done |

## 2. Interactions

| Feature (Mate Engine) | What it does / feel | Status in Alice | When |
|---|---|---|---|
| **Drag** | Left mouse down on her → Drag clip (0.25 s blend). Her app window follows the cursor exactly (the OS drags it), so the grabbed spot never lags. | done (round 4): the grabbed bone stays under the cursor every frame; no position spring | done |
| Drag sway (`AvatarSwayController`) | While dragged, her body leans against the motion: lean from the filtered window velocity (×1 per px/frame, max 45° sideways, 20° forward/back), a spring at 0.75 Hz with damping 0.5 about the hips in world space; arms and legs lag the other way (max 35°, lag rate 6/s); fades in 8/s, out 16/s; off while window-sitting. | done: critically damped swing from the cursor speed (1° per px/frame, max ±34°), hair/skirt follow | done |
| Spring bones react to window moves (`AvatarGravityController`) | Hair/skirt get an external force opposite to the window's move (×0.35). | done differently: Alice's model moves in world space, so springs feel the motion | — |
| Throw | Not in Mate Engine (the window stops where you let go). | done (Alice extra): release speed from the cursor | now: use the cursor's real speed (fix 5) |
| **Window sitting** (`AvatarWindowHandler`, setting "Window and Taskbar Sitting", off by default) | Drag her for ≥0.5 s with her hips within 130 px of a window's top edge (and not under another window there): she snaps onto that edge and sits (random WindowSit clip, 0.25 s blend), smoothed into place (SmoothDamp 0.075 s); stays seated after release and rides the window when it moves (same fraction along it); drag her more than 16 px up/down to unsnap (0.275 s cooldown, a guard zone of 150 px so she doesn't re-snap at once). Maximized/fullscreen/minimized windows don't count. Windows above the seat window hide the parts of her behind them (occluder quads). `windowSitYOffset` slider. | done: hips within reach of a window top after 0.5 s held and 10 px moved → sits, slides along, rides it; let go → stays seated; 0.275 s re-snap cooldown; `[interact] window_sit_drag` | done |
| Taskbar sitting | Same snap onto the Windows taskbar. | — (Alice's equivalent: the screen bottom, and the bar's lower edge as a ledge) | now (the bar edge as a ledge); the bottom already works |
| **Edge hiding** (`AvatarHideHandler`) | Drag her so her hand is within 12 px of the screen's left/right edge: she snaps half behind the edge and plays PET_HIDE_SHOW_LOOP (peeks in and out), following the cursor's height (smoothed 0.1 s); drag 24 px away to unsnap (0.3 s cooldown). | done: a hand within 12 px of a screen side → hides behind it and peeks, follows the cursor up/down; 24 px back out unsnaps; let go → clings, then climbs down; `[interact] edge_hide_drag` | done |
| **Head pat** (`PetVoiceReactionHandler`, "Head" region) | Rub the cursor over her head (radius 0.12 m around the head bone): 540° of circling, or 180 px of wiggling with ≥3 direction changes, within 0.6 s windows → Head Pat (PET_LAUGHING, smile face, a voice line), cooldown 0.5 s. Also while window-sitting (face only). No click needed. | done: 540° circling or 150 px wiggle with 3 turns, 0.6 s reset, 0.5 s cooldown; laughs (0.25 s in, 1 s out), hearts; `[interact] head_pat` | done |
| Hover regions + voice lines | Hover regions on bones with voice clips; "Intimate Down" (spine, 0.06 m) → shy pose PET_POSE_3. | done: shy reaction (PET_POSE_3) when the cursor rests on her middle; the old hover reaction elsewhere; `[interact] shy_hover` | done |
| **Hand holding** (`HandHolder`) | Bring the cursor near her hand (0.07 m + 0.03 margin) while she idles: her hand reaches for it with IK (blend in 0.5 s, out 0.6 s, reach up to 1.75 m, elbow hint) and follows it (speed 10). Setting "Hand Tracking". | done, and goes further: in any pose on a surface she notices the cursor (60 px), looks, smiles and reaches out, her fingers close round it, she blushes, walks along when led, swings your hands when still, and lets go with a wave or a pout; Tray > Do > Hold my hand; `[interact] hand_holding`, `hand_notice_px` | done |
| Mouse tracking (`AvatarMouseTracking`) | Head yaw ±45°, pitch ±30° (smoothing 10), spine ±15° by the cursor's x across the screen (smoothing 25, fade 5), eyes ±12°; blends head 0.7, spine 0.5, eye 1 (sliders); only in allowed states (Idle, Hover…). | done (look-at; head 45° max, eyes the rest) | now: blends as settings (`head_blend`, `spine_blend`, `eye_blend`) |
| Scroll wheel resizes her (`AvatarScaleController`) | Wheel over her: size ±0.1 per notch, smoothed; saved as "Avatar Size". | done: 10 % a notch, eased, saved to `avatar.height`; `[interact] scroll_resize` | done |
| Right-click radial menu (Tasty Pie Menu) | Right-click opens a pie menu at her head (follows the head), items: settings, models, chibi, big screen, dance, AI chat… | done: right-click on her opens the tray menu as a popover at the cursor (GTK PopoverMenu) | done |
| Chibi mode (`ChibiToggle`) | Toggle: armature ×0.6, head ×2 (big head, small body), feet put back on the ground, a sound + sparkle particles (4 s). | done: body ×0.6, head ×2, feet on the ground, sparkles; Tray → Chibi mode, `[avatar] chibi` | done |
| Bubble sit (`AvatarBubbleHandler`) | While dragging, press Space: she sits in a floating seat object attached to her (Sitting state). | missing | later (a right-click "sit in the air while held" item; low value) |
| Drag sounds (`AvatarDragSoundHandler`) | A sound on drag start and stop, pitch randomized (−40 %…+20 %). | missing | P3 (her own mixer stream; `docs/future-ideas.md`) |
| Food system (`AvatarFoodController`, Steam early access) | Middle-click near her head: a food item follows the cursor, she eats it (Eat layer). | missing; the eat/drink clips are empty in the public repo | skip now (no clips, Steam-only); maybe P3 as an interaction with our own clips |
| Movement/hand tracking blocked while a menu is open (`MenuActions`) | She stays where she is while a menu is open. | done: while the settings panel is open she starts nothing by herself; orders, dragging and poking still work | done |

## 3. Movement and life

| Feature | What it does / feel | Status in Alice | When |
|---|---|---|---|
| Locomotion (`AvatarLocomotionController`, off by default) | Walks left/right along the taskbar in random cycles (250–550 px, "Randomizer" pause up to 10 s), moving its window 2 px/frame, turning at the screen edges; Walk layer blends 1 s in, 0.5 s out. | done and more (walk, jump, climb, hang, fly, ride windows) | — |
| **Dance to music** (`AvatarAnimatorController`) | Every 2 s: if an app in the allowed list plays audio above the threshold (0.2), she dances (14 dances, 0.5 s in, 1 s out); optional switching every 15 s (2 s blend); drag stops it. Settings: "Avatar Can Dance", "Start Dancing Vol. Threshold", allowed apps list (from running apps), dance change/transition time. | done: `pactl subscribe` + MPRIS (no polling, no audio read): an allowed app's open, unpaused, unmuted stream → she dances (0.5 s in, 1 s out), a new dance every 15 s (2 s blend), drag stops it a while; `[dance]`. No volume threshold (levels aren't read) | done |
| Sleep after idle (`AvatarSleepController`, off by default) | After 30 s in Idle she sleeps (PET_SLEEPING ×0.6, 1 s blend in); drag, dance, big screen or window sit wake her. | done: energy naps and night sleep, plus `[behavior] sleep_after_idle` (seconds, 0 = off; Mate Engine: 30) | done |
| **Big Screen** (`AvatarBigScreenHandler`, key B) | Toggle: the camera zooms on her head (zoom 0.25, 10/s), she appears huge on screen with a fade (1 s), Big Screen idles cycle (BlendTreeLooper: 7 clips, 20 s each, 4 s blend). Click handling in big mode (`TouchHandler`). | done: Tray/right-click → Big screen: the whole screen, head to thighs, the camera follows her head; BIG_SCREEN_01 + idles every 20 s (4 s blend); fade; click-through outside her; poke works, drag doesn't | done |
| Screen saver (`AvatarBigScreenScreenSaver`) | After a timeout with no input (slider), Big Screen starts with the screen-saver clips (SCREEN_SAVER_04 → 01 → 02 → 03 chained); mouse movement > 2 px ends it. | done: Wayland ext-idle-notify (keyboard and mouse) → screen saver clips (SCREEN_SAVER_04/01/02/03, 20 s, 4 s blends); any input ends it; `[bigscreen] screensaver`, `screensaver_minutes` | done |
| Alarms and timers (`AvatarBigScreenTimer`) | Alarms (hour, minute, weekdays, text) and countdown timers (up to 24 h): she goes Big Screen with BIG_SCREEN_01 and a bubble "Wake up! This is your alarm!"; click to dismiss (input blocked 5 s). | missing | P3 (with notifications/time awareness) |
| Intro | PET_INTRO when the app starts (she drops in), then Idle. | done (see §1) | done |
| Custom dance player (`AvatarDancePlayer`, mods) | Plays dance mods (Unity asset bundles with music), sync between instances, loop/shuffle. | missing | skip (Unity asset bundles); a VRMA + audio dance list could come later |

## 4. Looks

| Feature | What it does | Status in Alice | When |
|---|---|---|---|
| Graphics quality (Low…Ultra), bloom, ambient occlusion | Unity quality presets and post effects. | partial: `[render] pixel_ratio`, `antialias` (no preset names) | done as settings; bloom/AO skipped (iGPU cost) |
| Lights (`SettingsHandlerLights`) | Global light intensity/saturation/hue, three ambient lights (intensity, saturation, colour), enable switches. | done: `[look] light`, `ambient`, `light_color` | done |
| Day/night lighting | Light colour follows the time of day. | done: `[look] day_night` (daylight → warm evening → dim blue night → soft dawn, once a minute) | done |
| Desktop ambient probe (`DesktopAmbientProbe`) | Samples the screen (160×90, 10 Hz) and tints her lights to match the desktop. | missing | P7 (needs screen capture; privacy rules of Level 3) |
| Particles (`AvatarParticleHandler`) | Particle themes (Standard, Dance Trail Blue, …) on bones during states (dance trails, chibi sparkle). | done (simple): CSS sparkles on the chibi toggle, hearts on head pats, sparkles while dancing; `[avatar] particles` | done |
| Accessories (`AccessoiresHandler`) | Steam DLC halos (Flower, Sakura, Retro) on the head bone. | missing | skip (Steam DLC assets, not in the free set) |
| Foot IK (`IKFix`, setting "Inverse Kinematics Feet") | Feet planted on the ground per state. | missing: no visible problem so far (the floor gap is measured per model and clip) | later, if feet float or sink |
| Blendshape manager | Sliders for every blendshape of the model, saved per model. | missing | P4 or later, per model (`docs/future-ideas.md`) |
| Menu colour / saturation (`ThemeManager`) | UI hue and saturation. | done, plus dark and light: `[panel] theme`, `hue`, `saturation` | done |
| Hide while covered (`blockWhenCovered`) | Hover reactions off when another window covers her. | n/a (Alice is an overlay above all windows) | — |

## 5. Settings (Mate Engine's `SettingsData` → Alice's `settings.toml`)

Mate Engine has a settings menu beside the avatar (sections General, Audio, Movement, Appearance, Dancing, Window,
Design, Screensaver, AI, Debug; sub-pages for lights, models and allowed apps) plus a pie menu. Alice's **settings panel** is
drawn in her own overlay, beside her (`app/alice/panel.py` = what is on it, `app/web/js/panel.js` = how it works), and edits
`~/.config/alice/settings.toml`, which stays the source of truth. Own code, styling and icons.

| | Mate Engine | Alice |
|---|---|---|
| Opens | a key, or the pie menu | right-click her or Tray → Settings…, D-Bus `settings tab=…` |
| Layout | one long scrolling list of sections | 12 tabs, a Quick tab with what you change most, search over everything |
| Place | beside the avatar, flips at the right screen edge | beside her, flips and stays whole on the screen, also while she hangs from the bar; draggable |
| Changing something | sliders apply while you drag | the same; typed values, "show me" buttons for clips, settings file written when you let go |
| Going back | one reset for everything | per option, per tab, everything (asks first); each can be undone |
| Models | library with picture, name, author, version, format, polygons, remove | the same without remove, plus what the licence allows and portraits for files without a picture |
| Allowed apps | list of running apps, add and remove | word lists with the windows or audio apps that are open now as suggestions |

| Mate Engine setting | Default | Alice | When |
|---|---|---|---|
| avatarSize (slider; also mouse wheel) | 1.0 | `[avatar] height` (px) | done (panel + wheel) |
| fpsLimit | 90 | `[render] fps_*` (rates dividing 144) | done |
| isTopmost | true | always on top (overlay layer) | — |
| enableMouseTracking, headBlend 0.7, spineBlend 0.5, eyeBlend 1 | | `[life] look_at_cursor`, `head_blend`, `spine_blend`, `eye_blend` | done |
| enableHandHolding | true | `[interact] hand_holding` | done |
| enableWindowSitting (+ windowSitYOffset) | false | `[interact] window_sit_drag` (on by default here; no offset needed: her hips are measured) | done |
| enableDancing, soundThreshold 0.2, allowedApps, enableDanceSwitch, danceSwitchTime 15, danceTransitionTime 2 | `[dance] to_music`, `apps`, `switch`, `switch_seconds`, `transition_seconds` | done |
| idleSwitchTime 10, idleTransitionTime 1 | | `[life] idle_switch_time`, `idle_transition_time` | done |
| enableIK | true | `[look] foot_ik` | later |
| enableParticles, selectedParticleTheme | true | `[avatar] particles` (one theme) | done |
| bloom, ambientOcclusion, graphicsQualityLevel, dayNight, light* | `[look] light`, `ambient`, `light_color`, `day_night`; `[render] pixel_ratio`, `antialias` | done (bloom/AO skip) |
| petVolume, effectsVolume, menuVolume | 1 | `[audio]` | P5 |
| enableRandomMessages | false | `[interact] random_messages`, `message_language` | done |
| bigScreenScreenSaverEnabled, timeout | false | `[bigscreen] screensaver`, `screensaver_minutes` | done |
| alarms, timers, alarmsEnabled | | `[alarms]` | P3 |
| enableHusbandoMode | false | `[avatar] style` | done |
| enableRandomAvatar | false | `[avatar] random_model` | done |
| selectedModelPath | | `[avatar] model` + Tray → Model | done |
| enableLocomotion | false | `[behavior] wander` | done |
| enableFeedSystem | false | — | skip (see §2) |
| enableDiscordRPC | true | — | skip (no Discord integration wanted; easy later) |
| startWithWindows | false | Tray → Start with the desktop (an XDG autostart entry; uwsm starts it; off until ticked) | done |
| selectedLocaleCode | en | UI language | P7 (with character packs) |
| contextLength, AI system prompt, delete chat history | | `[mind]` | P4 |
| enableAutoMemoryTrim, GC | false | n/a (JS GC) | skip |
| enableMinecraftMessages | false | — | skip (Steam-only, Windows mod) |
| uiHueShift, uiSaturation | | `[panel] hue`, `saturation`, `theme` | done |
| tutorialDone (first-start tutorial) | first-run hint bubble (state.json) | done |

## 6. Models

| Feature | What it does | Status in Alice | When |
|---|---|---|---|
| Zome (built-in default avatar, by Yorshka for Mate Engine) | `Assets/MATE ENGINE - Avatar/Zome.vrm` | done: `tools/mate_engine/avatars.py` (run by setup.sh) copies it into `models/mate-engine/`, credited (tray About, CREDITS.md) | done |
| DLC avatars in the repo: Lazuli (`DLCs/Lazuli_VRM.vrm`), Aldina (`DLCs/aldina.vrm`); Ayrina (`.me` Unity bundle) | Paid DLC models on Steam. | done: Lazuli and Aldina are VRM files whose licence says "everyone may use, no redistribution": copied locally like Zome; Ayrina skipped (Unity bundle) | done |
| VRM loader (`VRMLoader`) + avatar library (`AvatarLibraryMenu`) | Load any .vrm (0.x/1.0); library list with thumbnail (from the VRM meta), name, author, version, poly count; delete; DLC entries. | done: Settings → Models: a card for every .vrm in models/ with the picture from the file (a portrait she poses for if it has none), name, author, version, triangles and what its licence allows; one click changes her. Also Tray → Model. No delete button on purpose: deleting files is never hers to do | done |
| Random avatar at start | done: `[avatar] random_model` | done |
| Multi-instance (`LaunchMateEngineInstance`) | Run several avatars at once (one process each, own settings file). | partial: `ALICE_UNIT`/`ALICE_SETTINGS` allow it | later (P7, with character packs) |
| Mods (`MEModLoader`, Steam Workshop, `.me` files) | Unity asset bundle mods. | n/a | skip (Unity-specific; Alice's packs are plain files, P7) |

## 7. Speech bubbles, messages, AI

| Feature | What it does | Status | When |
|---|---|---|---|
| Random messages (`AvatarRandomMessages`) | Every 5–10 s while in a state (Drag, Dance, WindowSit, Sitting), 60 % chance, a bubble with a line for that state ("Kyaa~ put me down…!!", "Hehe, I'll just sit here and watch you work."), text streamed at 25 chars/s, gone after 10 s; the Speak layer moves her mouth. | done: our own lines (app/defaults/messages.json, English and Japanese), 5–10 s, 60 %, 25 chars/s, gone after 10 s; mouth moves; `[interact] random_messages`, `message_language` | done |
| AI chat (LLMUnity: local Llama 3.2 / Qwen 2.5 1.5B), chat bubble, system prompt, history | | missing | P4 |
| Voice packs (`MEVoicePack`): drag, reactions, macaron, events, alarm, chatbot, UI sounds | | missing | P5 |
| Minecraft messages (log watcher) | | — | skip (Steam-only) |

## 8. App and platform

| Feature | Status | When |
|---|---|---|
| Tray / menus | done (tray), right-click menu now | now |
| FPS limiter | done (frame policy) | — |
| Screenshot of the avatar (`MateScreenshotHandler`: transparent PNG to Pictures/MateScreenshots) | done: Tray/right-click → Take a picture of her: transparent PNG cropped to her silhouette, `~/Pictures/Alice/` | done |
| Start with system (`SystemStartHandler`) | done: Tray → Start with the desktop (off by default; no Hyprland config touched) | done |
| Move to primary screen (`MoveToPrimaryScreen`) | partial (one monitor) | P3 (multi-monitor) |
| Discord Rich Presence, Steam DRM/workshop/DLC checks | — | skip (Windows/Steam) |
| Localization (14 languages) | — | P7 |
| Tutorial on first start | done: one hint bubble on the first start (English/Japanese) | done |
| Ignored apps (`IgnoredAppsManager`) | Alice has `[hide]` app lists | done (different purpose) |

## 9. Animations (Mate Engine's own clips)

119 humanoid clips are converted locally (`tools/mate_engine/convert.mjs` → `assets/animations/mate-engine/`,
git-ignored). Use per state (`app/defaults/animations.json`, `prefer` + `optional`):

| Mate Engine clips | Alice state | Status |
|---|---|---|
| PET_IDLE, PET_IDLE_2…15, ME_02 PET_IDLE_16…22, UPDATE_2 01–04 (with blend-tree speeds) | idle | done (speeds: now) |
| PET_DRAGGING / HUS_DRAG | held | done (blend times: now) |
| PET_SITTING ME_02 PET_SIT_01…07, sit 1, suwari*, WINDOW_LAY_8–10, BETA_PET_WINDOW_LAY* | sit, sit_floor, lie | done |
| PET_SLEEPING (×0.6) | sleep_lie | done (speed: now) |
| PET_HIDE_SHOW_LOOP_LEFT / _RIGHT | peek_left / peek_right | done |
| PET_LAUGHING + FACE_SMILE | headpat | done (rub gesture: now) |
| HoverReaction / HoverFace | hover | done |
| PET_POSE_1–4, PET_HAPPY, PET_SHY_POINT | lean, emotes, poke, shy region | done / now |
| PET_DANCING…13 | dance | done (music trigger: now) |
| PET_INTRO, _START, _LOOP, _END | intro, float, fly_land: done | done |
| U_MOTIONS Float_2, Float_v3 | fly candidates | now (Fly ▸ submenu) |
| BIG_SCREEN_01, SCREEN_SAVER_01–04 | big screen, screen saver | now |
| PET_WALK_LEFT / _RIGHT, walk_cycle_sexy_* | walk | done (walk_cycle_02_light) |
| HUS_* (husbando set) | style = masculine | now |
| PET_TALKING | talk (bubbles) | now |
| FACE_LAYER clips | expressions | now (mapped to VRM expressions) |
| CUSTOM_DANCE, PLACE_HOLDER, AnkhaZone, TEST_HIDE_* | — | skip (placeholders / tests) |

## 10. What Alice has that Mate Engine doesn't

Gravity and a physics world (falls, throws, landings), windows as platforms with riding, jumping between
windows, climbing window sides, hanging from edges, flying, sitting/lying on any window top, a body brain that
picks activities by energy/boredom, energy-driven naps and night sleep, cursor-driven frame rates (low idle cost),
fullscreen-video hiding, and (later phases) awareness, LLM mind, voice and computer control.

---

## Progress log

- 2026-12-19: survey done, this file written. Build order this round: fixes 1–6 from the user's round-4 test
  (hang hands, hang bounce/ending, climb ending, desktop geometry, drag, fly), then the "now" items above, most
  visible first.
- 2026-12-19 (later): fixes 1–6 done and tested (edgetest hands 0 px on all models, stucktest 112/112). Built:
  Mate Engine clip speeds and idle timing, look blends, model picker + Mate Engine avatars, window sit and edge
  hide while dragging, head pat by rubbing, shy region, scroll resize, intro, speech bubbles with a talking mouth,
  chibi mode, sparkles, right-click menu, sleep timer, hand holding, dance to music, Big Screen and the screen
  saver, husbando style, picture of her, first-run hint, settings window, lights and day/night, autostart toggle
  (off until ticked). Moved to later: foot IK (no visible problem), blendshape sliders, bubble sit.
