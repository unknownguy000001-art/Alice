# Animations: clips, where they come from, what is still missing

Rule: clips first, code second (`docs/conventions.md`). Clip files are never committed; each person downloads them.

## How clips play

- Formats: **`.vrma`** (VRM Animation, via `@pixiv/three-vrm-animation`; preferred) and **Mixamo `.fbx`** (Without Skin).
  Booth FBX made for Unity Humanoid / VRoid bones can be mapped too. Unity `.unitypackage` / `.anim` files are not
  usable, except Mate Engine's `.anim`, which `tools/mate_engine/convert.mjs` turns into `.vrma` (Unity muscle space
  computed directly; muscle tables from ShaderMotion, MIT; `--check` runs a T-pose test).
- `app/web/js/clips.js` parses a clip once and retargets it onto each model's normalized humanoid bones. Hips x/z drift is
  removed (physics owns her position); `inPlaceY`, `from`/`to`, `reverse` cut or change a clip.
- **Which clip plays for which state: `app/defaults/animations.json`.** Its `_comment` explains every field (`weight`,
  `prefer`, `optional`, `extra`, `calm`, `place`, `label`, `speed`, …). A missing file is logged and the state falls back
  to a code-made pose (`procedural.js`), so a fresh checkout without downloads still works.
- `motion.js` (`Animator`): one mixer, normalized cross-fades, dead blending when something interrupts her, idle cycling
  (every `[life] idle_switch_time` s with a `idle_transition_time` s blend: Mate Engine's 10 s / 1 s).
- **The life layer** (built in round 2): the idle keeps playing at a frame rate that follows how much her body moves; eyes,
  head and upper body follow the cursor; glances, sway, a face per state, fidgets and emotes (`[life] liveliness` 0–2;
  0 = the old still mode where the idle stops on a frame).
- **Walking** (`gait.js`): turn clip → start clip → walk loop. The start clip takes over 0.12 s before the turn's last footfall, in the
  middle of its wind-up. Their travel and turn move her; in the loop she goes as fast as the foot on the ground goes back, and the loop
  plays a little faster where that is slow (`EVEN`), so she neither slides nor surges. Very short walks, a jog and peeking: the loop alone,
  slow at first. A stop take fits one moment of her stride only; elsewhere it is blended in and her feet slide for ~0.2 s.
- Per-model measurements are taken from the clips when a model loads: walk speed (planted foot, no sliding), standing and
  sitting hip heights, hang reach, the floor gap of lying clips.
- **Hair and clothes** (`springs.js`): the model's spring bones in fixed steps of 1/72 s, so they move the same at 16 and at 144 fps.
  `app/defaults/springs.json` says by name what a part is; those get weight (`TUNE`: real accelerations, the same on every model),
  gravity all the time, softer tips, a breeze while she stands. What no name explains keeps the model's own numbers; names for one
  model: `app/defaults/springs/<model>.json` (`tools/hairjoints.py --write` finds hair by its place on the head). Gravity that would bend
  the rest shape is taken off, except for long hair (`FREE`): that hangs, and lies on her. Her legs and trunk are capsules from her mesh.
  Weights and breeze are kept per model (`model_choices.toml`).
- **Switching models** (`setModel` in `wear.js`): clothes are measured from the shape she was made in, before anybody poses, places or turns
  her, and from there to the new model on the screen nothing may wait (`await`), or a frame sees a half-made model and the skirt sticks out.
  Then `settle()` lets everything hang still before the first picture. `./alice check` compares with that shape (`hangs.js`).
- **Long skirts and hair don't whip** (`springs.js`, `WHIP`): the longer a strand (skirts from 36 cm, hair from 40 cm, on a 1.5 m model),
  the more it goes along with her turn and the drop of her hips, the less far it swings, and hair behind her stays behind her. Short
  skirts are untouched. Only while she stands, walks, falls or is held; off when she sits, lies, hangs, climbs or flies.
- **Falling and landing** (`springs.js`): `FALLS` is how much of a fall's wind clothes and hair feel, `SINKS` how much of her hips' drop at
  touch-down carries short hair along (without it her side locks stand up). `land_hard` is a landing with her knees together: a deep, wide
  squat throws a short skirt out sideways, whatever the springs do.
- **Curled up in the air** (the float) a skirt lies as if tucked in (`springs.js`, `TUCK`): round her seat and along her thighs, the rest hangs
  from there; a short one gives lengthwise. Aldina's skirt is cut open at the back, so a strip stays bare. Check: `springtest.py --float`.
- **She follows your cursor** (`follow.js`, `interact.follow_mouse`, calm to very curious): eyes at once, head and a little upper body right
  after, her whole body once the cursor has stayed to one side (0.4 s). Holding your hand she comes along only after it has stayed out on
  one side (`STAYS` in `handhold.js`), slowly (`softTurn` in `pose.js`). The turn before a walk of her own: `gait.js`.
- **Which hand** (`handhold.js`): the one on the cursor's side of her body; it changes hands when you go over to her other side. She
  reaches only when you came slowly and stay (`STAY`); she starts nearer (`canReach`) than she gives up, so she doesn't flip.
- Code only places her: `ledge.js` (knuckles on edges, contact-anchored pull-ups and climb-downs), `legs.js` (seated legs
  on edges: knees together, small kicks, crossed ankles), `upper.js` (upper-body overlay), `drape.js` (hair and skirt
  lie on edges), `handhold.js`.
- **Hands stay out of her** (`shell.js`: her outline from her mesh, all round): `upper.js` `canReach` (else she only looks: state `watch`)
  and `guard`, last over every clip: hand out, elbow outward. Her forearms push skirt and sleeves aside (`springs.js`).
- **Waving, her face stays free**: she waves with the hand you held (`handhold.js` `letGo`), and while an arm is up she doesn't turn toward
  the other side (`look.js` `besideFace`), or it would cross her face.
  Any hand is led round the field from her brows to her chin (`shell.js` `face`, used by the arm guard in `upper.js`): a hand on her cheek
  rests beside it. A clip that still covers her face is out (`animations.json`, `_comment`); its label may stay on a clean clip.
- **Upright clips stand on their feet** (`motion.js` `UPRIGHT`): idles, waves, gestures, pokes, dances are placed with the lower foot on the ground.
- **Contact shadows** (`shade.js`): soft spots under feet, legs, seat and back, on whatever she stands, sits or lies on; `DARK`, `FLAT`.
- Menus: Tray → Do ▸ (Walk, Sit on an edge, Hang, Lean, Fly, Dance, Stand idle, React to a poke, Held, …) list the labelled
  clips; a picked clip stays (settings `[clips]`) until "automatic mix". Fly ▸ compares 8 fly clips.

## Where they come from (terms per pack: `assets/animations/CREDITS.md`)

| Folder in `assets/animations/` | What |
|---|---|
| `vroid/`, `booth/`, `booth/daraten/` | free Booth `.vrma` packs (VRoid Project, だらてん, others): use and modify, no redistribution |
| `cc0/fm/`, `cc0/sachi/`, `cc0/josie/`, `cc0/ai77/` | CC0 `.vrma` sets from Booth |
| `cc0/quaternius/ual1/`, `ual2/`, `edited/` | Quaternius Universal Animation Library 1 + 2 (CC0): 84 clips converted with Blender; 18 adapted ones made by `tools/blender/recipes.json` |
| `mixamo/`, `mixamo/gestures/` | Mixamo FBX (free Adobe account; no redistribution of the files) |
| `generated/` | made here with `tools/motiongen` (text to motion, offline; how: its README): start, stop, turns between her own idle and walk |
| `mate-engine/` | Mate Engine's 119 clips, converted locally by `setup.sh` (© Shiny, personal use, never committed) |

Mixamo download settings and the Quaternius zips: `DEPENDENCIES.md`. Then `python3 tools/import_clips.py`, which copies
or converts what it finds in `~/Downloads` (it only looks for the names in its own list).

## Still missing (download list for the user)

Mixamo, search the exact name (where names repeat, the description decides). None of these was on disk on 2026-12-21.
The names come from public lists of Mixamo's library, not from the site itself.

| # | For | Clip name | Description on Mixamo | What it would fix |
|---|---|---|---|---|
| 1 | hanging | **Drop To Freehang** | Standing Drop To Freehang | going from a window top into a hang (today she slides into the pose) |
| 2 | hanging | **Freehang Drop** | Freehang Drop To Standing | letting go from a hang in front of a window (today a plain fall) |
| 3 | climbing | **Climbing Down** | Climbing Down To Standing | stepping off the wall at the bottom |
| 4 | climbing | **Idle To Braced Hang** | Jump To A Braced Hang From Standing Idle | jumping up to grab an edge |
| 5 | climbing | **Braced Hang Hop Up** | Braced Hang Hop Up To Another Braced Hang | a second climbing style (in the Climb menu, greyed out) |
| 6 | hanging | **Left Shimmy**, **Right Shimmy** | free hanging | moving sideways along the bar |
| 7 | edge sitting | **Sitting** | Sitting Looking Side To Side | a livelier seated idle; rename to `Sitting Side To Side.fbx` |
| 8 | edge sitting | **Sitting Rubbing Arm**, **Sitting Thumbs Up** | | seated gestures |
| 9 | being held | **Being Carried** | Being Picked Up And Carried By Someone | worth a look (posed for a second person) |

Only #5 plays as soon as it is imported; the others need wiring up (a state in `animations.json`, where her hands go).
Not found free anywhere: legs swinging while sitting on an edge (`legs.js` poses them), being picked up and dangling.
Climbing down: no clip in Mate Engine, the VRoid packs, free Booth VRMA or the CC0 sets; Mixamo "Climbing Down Wall" is
the usual way down.
