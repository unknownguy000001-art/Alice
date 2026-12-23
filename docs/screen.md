# What is on your screen, and waiting for Claude Code

She looks over your shoulder: within about a second she reacts to what you really do, with a face, a look, a line and a small move.

## From a window to a reaction

1. `app/alice/screen.py` gets class and title of the window in front from `senses.py` (Hyprland's events: no polling, no picture of the screen).
   Private apps and titles (`[awareness] private_apps`, `private_titles`: password managers, banks, mail, messages) stop there.
2. `classify()` makes a *kind* of it: scam, jealous (AI girls), video, music, anime, movie, feed, shopping, github, error, ai_chat, search, reading,
   homework, office, code, terminal, update, monitor, game, files, trash, settings, art, recording, food, travel, cute. Others come from what happens: feed_long (8 min), again
   (the third time on a page), many_windows (10), late_work (0 to 5 o'clock), loud (speakers reach 100 %), downloaded (a `.part` file gets its name).
3. After 1.2 s on the page (a scam: 0.35 s) the event `screen` goes to the page with a card from `app/defaults/screen.json`: a line she has not said today, a face, a move.
4. `web/js/react.js` decides (`notice_screen`) and plays it: eyes first, then face, line, body. `web/js/screen.js`: pointing, leaning in, walking up to a window
   and sitting in front of it (a tiled window has no room on top), sulking away from it.
5. Shown: the page says so, the line counts as said (`said.json` in her data folder: kinds and numbers, no titles), and `host.mind.remark(kind, title)` is called if the mind has it.

How often: `STRENGTH.screen` in `react.js`: at most once in 5 minutes (Cozy), 2.5 (Playful); each kind also has its own `every`. Focus, calls (a call app in front, or an app
that uses the microphone) and fullscreen: only something big (a scam). In quiet hours a third as often.

**A new kind:** a rule in `APPS`, `SITES` or `VIDEOS` (the first that fits wins) and its lines in `screen.json`. No titles in lines: they are made as voice ahead of time.

## Claude Code

`app/alice/parts/claude.py` knows by itself, in every project: the sign Claude Code puts before the terminal's title (`◑` works, `✳` waits for you), at once for the window in front;
and `herdr agent list` every 3 s while a `claude` process exists. An agent in another herdr pane counts only when it needs you. A test copy doesn't look at herdr.
It can also be told: `Do "claude prompt|tool|needs|done|end project=NAME seconds=N"` (docs/actions.md says how to send one).

The page (`web/js/parts/claude.js`): you ask -> she looks at the terminal, sits on it or in front of it; it works -> she waits, more and more bored (sits, sighs, lies down, yawns, a
line after a minute and then about every 4), after 8 minutes she lives on and looks in now and then; it needs you -> she waves and calls, twice more if you don't look; done -> she jumps and says how long it took.

**Not there: hooks.** With only a title there is no "it needs you" (herdr has it: `blocked`). Hooks in Claude Code's settings that send the orders above would add it.

For films: `Do "test_screen move=point"`: the next thing on the screen counts at once, with that move.
