# Ideas for later phases

Notes only: nothing here is built. Each idea belongs to a phase of `CLAUDE.md`. Licences were looked up on 2026-12-20
in package listings, not in the repositories themselves: check the `LICENSE` file before using any code.

## Phase 3: Awareness

**Cheap sensors instead of screenshots.** Most of what she should notice is already announced by something:

| What | Where from |
|---|---|
| windows, workspaces, fullscreen, focus | Hyprland's event socket (`.socket2.sock`; already read by `host.py`) |
| which song is playing, play/pause | MPRIS over D-Bus (the host already watches it for dancing) |
| the beat, how loud it is | PipeWire audio analysis: dance on the beat instead of just while music plays |
| notifications | D-Bus (`org.freedesktop.Notifications`, as a monitor) |
| battery, temperature | `/sys/class/power_supply`, `/sys/class/hwmon` |
| you are away | idle time (`IdleWatch` in the host already has it) |

Read them inside her own process, as the bar's state is: no subprocess per poll.

**Screenshots only when she really needs to see** something: one picture and a small local vision model, behind the
blocklist, the pause hotkey and the visible indicator of `CLAUDE.md`.

The user's ideas (2026-12-20):

- **Small sound effects**: drag, head pat, landing, alarm. Each with a slight pitch variation, through her own audio stream (so
  she can be muted in the mixer and notice it), with a volume setting.
- **Music in two tiers**, by loudness and beat energy: a gentle sway for quiet or calm music, a full dance when there is a
  strong beat.
- **Alarms, timers and a Focus/Pomodoro mode**: she sits quietly on your window and reminds you to take breaks.
- **Interaction strength** on the Quick tab: Focus / Cozy / Playful. It controls how often she interrupts you.

## Phase 4: Mind

- **The LLM only picks high-level actions** from `docs/actions.md`: go somewhere, react, gesture, set a mood. It calls
  `host.do(action, options)` like the menus do, and a refused order comes back with a reason it can read.
- **Her body brain and the code do the rest**: timing, cooldowns, blending, what to do when a window closes under her.
  She keeps living when the LLM is slow, wrong or offline.
- **No emotion or gesture tags in every sentence.** A reaction now and then, when it means something.
- Ready for it: the upper-body layer (`upper.js`) can reach, point or wave on top of sitting and walking.

The user's ideas (2026-12-20):

- **"Listening" and "Thinking" upper-body poses** while the AI or the voice is working. Listening: she leans in, eyes on you, small
  nods. Thinking: head tilt, hand to chin.
- **A bond that grows slowly** and warms her tone, based on how you spend time together. No unlock levels, and no rewards that
  push you to use her more.
- **A short nightly diary** of the day, read back the next day for continuity. Stored only on this PC, easy to read and to
  delete, and it follows the blocklist and the privacy rules.

### Phase 4 and later

- **Expression tuning per model** (the user's idea, 2026-12-20): blendshape calibration for blush, smile and closed eyes.

## Phase 5: Voice

- **English: HeadTTS** (github.com/met4citizen/HeadTTS): Kokoro with phoneme timestamps and visemes, so the lips need no
  audio analysis. Runs in the browser or as a local Node server on the CPU. Its licence was not confirmed: check it first.
- **Japanese: VOICEVOX `audio_query`** gives the length of every consonant and vowel before the audio is made: exact
  vowel timing for lip sync (a, i, u, e, o map straight onto the VRM visemes). Show the credit VOICEVOX asks for.
- **Small head nods** driven by how loud her voice is, through the additive layers in `motion.js`.

## Phase 6: Hands

Always behind the permission tiers of `CLAUDE.md` (free / ask / never), the action log and the kill switch.

- **Playing with windows** through Hyprland's IPC: moving, nudging, resizing them, riding one she pushes.
- **Virtual props and platforms** in her own scene (a ball, a swing, a shelf) that collide with the real windows'
  rectangles. No window is touched, so this part needs no permission.
- **References for controlling apps** (both listed as MIT):
  - `hypruse` (github.com/IlyasKhallouki/hypruse): stock Hyprland; the agent works in apps on its own workspaces, 99 down
    to 90, without taking your mouse.
  - `agent-sh/computer-use-linux` (github.com/agent-sh/computer-use-linux): a Rust MCP server, Wayland first.

## Phase 7: Packs + vision

- **Combo actions between two characters** when several run at once (the user's idea, 2026-12-20): waving at each other, reacting
  when one is picked up.
