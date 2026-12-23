# Her day: why she does what she does

No dice: `app/web/js/wants.js` (called by `brain.js` `choose()`), with `app/alice/parts/corner.py` on the host's side and her lines in `app/defaults/day.json`.

## Wants

- Every start is logged with its reason: `{"kind": "brain", "start": "close", "why": "misses you: ..."}`. A start without a good reason is a bug: take the move out.
- `wants()` lists them with a strength 0..1 (cross, tired, late, sleepy, just up, curious, polite, proud, misses you, diary, bored). The strongest she can act on wins.
  Each way of acting (`how`) is used once an hour at most; then comes the next way, or the next want.
- After a want: 2.5 to 4.5 minutes of only calm things (longer at night); from 0.8 up a want doesn't wait for that. After a big move: at least 2 minutes, and no
  second `high` for 15. Climbing, jumping and flying are only ways to get somewhere.
- `calm()`: every other time she just stands (25 to 45 s, one of eight idles), else the seat she used longest ago (floor, edge, window, beside you).
- Small things on top (`little()`): she pulls her sleeve straight, or sighs when it has been quiet for long.
- The plans of her mind (`life.js`) still come first, at the same pace; each step needs a reason of the moment (`reason()`: a window you use, music, a line it goes with), else it is left out and logged as `skipped`.
- An edge she reaches from the floor (she is big, or it is low) is none to climb to or hang from: `low()` in `physics.js`, asked at every way in.

## Rooms

What the window in front is (`screen.py`'s kind) makes the workspace a room: code, browse, music, game, private, empty. It decides where she sits and how long, and
what she leaves alone (no tapping while you work; in `private` she looks the other way). Only the room's name reaches the page.

Another workspace: she goes out of sight with the old one and comes in from that side, looks round the edge first, or comes down from above; at most every 75 s, never
when she sleeps, is in her corner or does what you asked for. Switching on while she is out of sight: she waits for where you stop.

## You come and go

- Away: her diary, after 15 minutes her bed. Back after 1 to 10 minutes: a glance and a smile; from 10: a wave and a line (one greeting: her mind's words if it may speak then, else one of ours); from an hour: she walks over to you first;
  from five: the morning. With `[mind] talk_first` on, the words are her mind's.
- The first minute of a day: she starts and `day.json` in her data folder (only a time and a count) says you were last here five hours ago or more. Asleep in bed,
  wakes, tidies her hair, comes over, greets by the time of day; the count picks a different way each time.
  One greeting, and it is this one: until it is said (`greeting` in `parts/corner.py`, 100 s at most) `why_not()` in `mind/first.py` holds back her mind's
  first words, wishes and the surprise. A breath later today's surprise comes (`parts/days.py`).
- Night (`[behavior] night_start`): she comes to you once and says it is late, a quarter of an hour later she goes to bed.

## Trying it

`Do "goodmorning n=2"`, `Do "close pose=sit"`, `Do "nudge"`, `Do "high"`. For films: `Do "test_day hour=8 room=music moved=left back=1800 login=1"` (each part by itself too).
