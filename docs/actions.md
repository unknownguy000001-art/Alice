# What Alice can be told to do

Everything that makes her do something goes through one small command interface, `app/web/js/act.js`:

```
do(action, options)        do("climb", { route: "front" })
go_to(surface, options)    go_to("bar")
set_mood(name, options)    set_mood("happy", { seconds: 5 })
```

| Who | How it gets there |
|---|---|
| Tray > Do, the right-click menu on her | `host.do("sit")` in `app/alice/host.py`, then `act.do` in her page |
| D-Bus (scripts, tests, a Hyprland bind) | method `Do`, one line of text: `"climb route=front"`, the same `host.do` |
| Her own choices (wandering, sleep after idle) | `act.do(choice, {}, "her")` in `brain.js` |
| What she notices (the charger, the battery) | `act.do(..., "sense")` in `react.js`: a face, a clip, a line |
| Her mind (Phase 4, `docs/mind.md`) | the model's one tool `act`, checked by `mind/tools.py`, then `act.do(..., "mind")` in `chat.js` |

What does *not* go through it are her reflexes: being dragged, poked, patted or thrown, falling, catching an edge,
dancing while music plays, and getting off a wall she was left hanging on. They react to something, nobody asks for them.

Try one from a terminal:

```
gdbus call --session --dest dev.alice.alice --object-path /dev/alice/Control --method dev.alice.Control.Do "go_to bar"
```

An order is accepted or refused at once (`{ ok: false, error: "route must be one of side, front, screen" }`, and an
`act-refused` line in the log). Accepted means she will try: the log then has a `brain` line with `start`, `by` ("you" or
"her") and `options`, and later `done`, `abort`, or why it could not be done (`climb: nothing to climb`). She waits until
she is on her feet (not in the air or in your hand) before she starts, and a new order replaces the one before.

## Actions

Options are always optional, except `surface`. Without them she picks for herself, within your settings.

| Action | What she does | Options |
|---|---|---|
| `rest` | nothing for a moment | `seconds` |
| `stand` | stands idle | `seconds` (15) |
| `stroll` | walks a little way | `dir`: left, right |
| `gesture` | looks around, stretches | `clip` |
| `emote` | does something cute | `clip` |
| `greet` | waves | `clip` |
| `react` | the reaction to a poke, without one | `clip` |
| `dance` | one dance | `clip` |
| `sit` | sits down where she is (a window edge: legs over the front) | `seconds` (25 to 70) |
| `sitfloor` | sits on the floor, flying down first if needed | `seconds` |
| `dangle` | sits on the bottom edge of the screen | `seconds` |
| `lie` | lies on the window top she is on | `seconds` |
| `lean` | leans on a window side or the screen's side | `dir`: left, right; `seconds` |
| `peek` | hides behind a side and peeks out | `dir`: the side she hides on; `seconds` |
| `sleep` | sits down and sleeps | `minutes` |
| `wake` | wakes up | |
| `holdhand` | comes to the cursor and holds out a hand | |
| `jump` | jumps to another window in reach | `to` |
| `climb` | climbs a window (or the screen's side) and gets onto it | `to`; `route`: side, front, screen |
| `climbdown` | gets down a wall | `how`: clip, slide, drop |
| `hang` | hangs from an edge | `to` (also `bar`) |
| `fly` | flies around, or straight to a place | `to` |
| `visit` | goes to the window you are using and sits on it | `seconds` |
| `go_to` | goes to a surface her own way (jump, climb or fly) | `surface` |
| `bed` | goes to her bed, lies down and sleeps (`docs/corner.md`) | `minutes` |
| `wakeup` | asleep in her bed: opens her eyes, sees you, sits up, stretches, gets out. `from=bed`: she is put to bed asleep first, at once (after a login) | `from` (only: bed) |
| `desk` | sits down at her desk and writes her diary | `seconds` (45 to 90) |
| `sulk` | sits on her bed with her back half to you, hugging the pillow | `seconds` (35 to 70) |
| `close` | comes over to your cursor and stays there, looking at you | `seconds`, `pose` (sit or stand) |
| `nudge` | taps at the edge of the window you use, then looks whether you noticed | |
| `high` | up to the highest window top with room for her, sits there | `seconds` |
| `goodmorning` | the first minute after a login: asleep in bed, wakes, sees you, tidies her hair, comes and greets you | `n` (which of its ways) |
| `shelf` | takes a thing from her shelf, looks at it, puts it back | `item`: its number |
| `say` | says it in a speech bubble, over what she is doing | `text` (the subtitle) with `ja` (what she speaks) and `how` (English, for the voice), or `line`: a line of that kind from `app/defaults/messages.json` |
| `open_app` | opens an installed app; `something` or nothing: one you like | `app`: its name |
| `media` | the music, and the volume (5% a time, up to 70%) | `press`: play, pause, next, previous, louder, quieter |
| `tidy` | puts the floating windows side by side | |
| `minimize` | puts a window away | `to` |
| `restore` | puts back what `tidy`, `minimize` and `shove` changed | |
| `bring` | brings a window to the front, when you are not typing | `to` |
| `shove` | pushes a floating window 80 px and leaves it there | `to` |
| `workspace` | goes to that workspace, when you are not typing | `number` |
| `prank` | plays a prank and puts everything back (`docs/control.md`) | `which`: carry, push, hide, close, cursor, wifi |
| `look` | looks there for a moment, over what she is doing | `at`: you, cursor, left, right, up, down, a screen corner (top_right, bottom_left, top_center, ...), or a place as below; `seconds` (3) |

- `to` and `surface` name a place: `floor`, `bar`, `active` (the focused window), a window's class (`firefox`; a part of it
  is enough) or its Hyprland address. `go_to` also takes `left` and `right`: along what she stands on, to that side, and `bed` and `desk`.
- `clip` is a clip's label as the Do menus show it ("Wave, small (Mixamo)"). Which clips exist: `app/defaults/animations.json`.

## Moods

`happy`, `smug`, `teasing` (a wink, her tongue out), `pout`, `angry`, `shy`, `love`, `surprised`, `shocked`, `worried`, `sad`, `crying`, `bored`, `sleepy`, `relaxed`,
`tired` (sleepy, and her head droops), and `neutral` (back to normal). Options: `level` 0 to 1 (0.8; under 0.7 `happy` keeps her eyes open, `teasing` is `smug`,
`crying` is `sad`) and `seconds` (4). One face at a time: a mood that was set wins, then the newest event (a pat, a fall), then her standing mood or what she is
doing. An event that begins over 1.6 s after the mood was set shows first. The shapes of each face: `app/web/js/faces.js`; other models than Lazuli show the nearest of their five.

## The app itself

The same `do` also takes these; they need no options: `show`, `hide`, `pause`, `resume`, `reset` (back to her start
position), `stop` (the stop key: everything ends at once, she is quiet for 5 minutes; also D-Bus `Stop`), `chat` (opens the chat box, `chat close` closes it), `picture` (a picture of her in Pictures/Alice), `bigscreen` (on or off), `settings` (opens the settings panel beside her; `settings tab=models` on that tab, `settings close`
closes it).

The hotkey (`[hide] hotkey`) is D-Bus `Toggle`: hide her, or show her even over the fullscreen window that hid her.

## Alarms, timers, focus sessions

Also through `do` (D-Bus `Do`, Tray > Timers, the right-click menu, the panel's Timers tab). The app keeps the time
(`app/alice/timers.py`, kept in `alarms.toml` next to your settings file); she only calls you.

| Command | What happens | Options |
|---|---|---|
| `timer` | rings so many minutes from now (`timer 10`) | `minutes` (`[timers] timer_minutes`), or `seconds` |
| `alarm` | rings the next time the clock shows this (`alarm 7:30`) | `at` |
| `focus` | a focus session: work, a break, so many rounds; while you work she sits on your window and reacts as in Focus | `work`, `pause` (minutes), `rounds` (`[timers]`) |
| `dismiss` | stops what rings (one click on her does the same, not in its first 1.5 s) | |
| `cancel` | cancels what is set: one (`cancel t3`), a kind (`cancel focus`) or everything (`cancel all`) | `what` |

A wrong one is refused (an `act-refused` line in the log, with why). What is set is in `Status` under `timers`.

**Sound preview** (the app's own, round A): `preview_sound PATH` plays one sound file through her stream ("Alice" in the mixer)
at `[sound] volume`, after stopping the last preview; also in Focus and quiet hours, never while she is muted. A file that is not
yet in her player's format (MP3, OGG, a WAV that is not 48 kHz 16 bit) is converted once in the background (ffmpeg, into
`~/.config/alice/sounds/_cache/`) and plays when that is done. `preview_sound stop` stops it.

```
gdbus call --session --dest dev.alice.alice --object-path /dev/alice/Control --method dev.alice.Control.Do "preview_sound '$HOME/Music/alice-sounds/hello.wav'"
```

```
gdbus call --session --dest dev.alice.alice --object-path /dev/alice/Control --method dev.alice.Control.Do "timer 25"
```

**Claude Code** (`docs/screen.md`): `claude prompt`, `claude tool`, `claude needs`, `claude done`, `claude end`, each with `project=NAME`; `done` also `seconds=N`.

**Her days** (`docs/mind.md`): `diary` (opens it in the chat box), `surprise`, `surprise note` (any kind, also `name=...`), `want pat step=2`.

## Adding one

Write `*do_name(forced, options)` in `brain.js` (`say` and `look` need nothing from her body: `act.js` does them itself), add it to `ACTIONS` in `act.js` with its options and to the table above,
and to `DO` in `tray.py` if it belongs in the menu. `python3 tools/acttest.py` fails if the code and this page disagree.
