# What she does on the computer: apps, music, windows, pranks, the stop key

Code: `app/alice/parts/control.py` (may she, the log, the stop key), `app/alice/control/apps.py` and `windows.py`, `app/web/js/parts/control.js`
(her body). Her lines: `app/defaults/pranks.json`. The orders: `docs/actions.md`. Built 2026-12-23.

**The way of an order.** A menu, D-Bus, her mind or her own idea calls `act.do(...)`; an activity (`do_open_app`, `do_prank`, ...) moves her body and asks the host with
`send('control', {what, id, ...})`. The host checks every argument against a list, does it and answers `ok` or `no: REASON`; she speaks the line for that reason. There is no
shell, and nothing the model writes reaches a command line.

**Never:** closing windows, files, typing, sending, buying, private apps' windows, Wi-Fi or the keyboard for real.

- **Apps:** only installed `.desktop` files that a launcher shows; not those that run in a terminal, are private or change the system (`BAD`, the categories System and Settings).
  Started without arguments and moved out of her systemd unit, so they live on when she quits.
- **Apps you like:** 20 s in an app counts, with the hour: `~/.local/share/alice/apps.json` (no titles, no private apps). The same hour on 3 days is a habit: then she opens it
  herself, at most 2 a day, when you have not touched anything for 5 s. The panel (Behaviour) lists them, each with "Forget".
- **Music:** the MPRIS players she knows (`media.py`). Volume: 5% a step, never above 70%.
- **Windows:** without `to`: the one you use, or the only one. A tiled window put away beside others may come back in another place of the tiling. `tidy`, `minimize`, `shove` remember how it was; `restore` puts it back. Minimized ones also come back when she stops or quits. `bring` and `workspace` only after 5 s
  without input.

## Pranks

At most 2 a day of her own, 2 hours apart, not in her first 25 minutes, and only when nothing was touched for 10 s: never in fullscreen, a call, focus, quiet hours, a private
app, or while Claude Code waits for you (`busy()`). `[control] pranks` switches her own ones (and the habits) off.

| `which` | What she does | Needs |
|---|---|---|
| `carry` | pushes a window off the screen, is innocent, drags it back | a window she can push out and back in 9 s |
| `push` | 80 px with her shoulder, looks at it, back again | its side at her height |
| `hide` | pulls it down like a blind; it comes up again "by itself" | it reaches down to her |
| `close` | a toy close button at its corner: she sits there or, without room above, walks under it and rises upright (`rise()`, `fly.upright`), holds it and counts down | its top right corner in sight; also tiled beside others |
| `cursor` | runs after your cursor | |
| `wifi` | a toy switch in her hand; nothing real | |

**Everything comes back.** `windows.take()` writes how the window was into `~/.local/share/alice/moved.json` before anything moves. It goes home when she is done, poked, dragged or
stopped, 9.6 s after its first move whatever her page does, when she quits, and at her next start after a crash. Then it is compared with what was written down (`window-back`,
`exact` in her log). She takes floating windows, and a tiled one that is alone on its workspace (it floats meanwhile, its animation off). Tiled beside others: left alone, it could come
back on the other side.

## The stop key

`[control] stop_key`, default SUPER + ESCAPE; if that is taken, the next free one of `KEYS` (the panel shows which). Bound while she runs, never in your files. Hyprland calls D-Bus
`Stop`, so it works when her page hangs. Also Tray > Stop everything. The host first brings the windows back, pauses music she started, then stops the voice and every part; her
page drops what she was doing and she puts her hands up. For 5 minutes she has no ideas of her own, no reactions and no voice; what you ask for she still does.

## The log

`~/.local/share/alice/did.jsonl`: time, what, why. Never a title. The panel shows the last 30 and can clear it.
**Tests:** a copy that is not the unit `alice` only touches players called `alicetest...` (`tools/fakeplayer.py`), the sink in `PULSE_SINK`, and no D-Bus app.
