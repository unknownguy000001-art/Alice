# Her voice

She speaks Japanese; the subtitle is English. Irodori-TTS v5 Small (MIT) makes the sound on the NVIDIA card, in a process of its own.
Everything heavy is git-ignored under `tools/voice/` (`.venv`, `src`, `weights`, `voices`, `work`). Install: `tools/voice/setup.sh`
(packages, the INT8 model, her six voices; about 2 GB). `setup.sh judge` adds the faster MF model and a speech-to-text to compare voices
(6 GB). Both stop on a phone hotspot before any download.

## The way of a line

1. The page: `G.talk.say({ en, ja, how })` (`talk.js`) asks `G.voice.say` (`parts/voice.js`), which sends the line to the host.
2. The host (`app/alice/parts/voice.py`): a ready-made line (any `{ en, ja, how }` in `app/defaults/*.json`) has its file in
   `~/.local/share/alice/voice/<voice>/`, made ahead of time while she is on mains and says nothing: played at once. Any other goes to
   `tools/voice/voice.py`; more than 45 characters come sentence by sentence. Her own words are never kept or logged: the sound lies in
   `$XDG_RUNTIME_DIR` (memory) until it was played.
3. It plays through her one stream, "Alice" in the mixer (`sound.py`), so muting her there mutes her voice.
4. The page hears `start` with the lips and shows the subtitle then; without a sound it comes after 2.5 s, or at once if she has no voice.

A new line waits for the one she is saying; only the newest waits; one older than 10 s is dropped. `parts.get('voice').hush()` (the stop
key: `stop()`) silences her at once. `how` is English: a manner (`teasing, smug`), sounds in brackets first (`[soft breathy giggle]`).

## Subtitles only

Switched off (`[voice] on`), not installed, no card, less than 3 GB of memory free, `life.power_mode = "saver"`, or the process failed three
times. Muted and quiet hours: no sound either. With her voice on, `sound.py` plays no pops and chimes (alarms still ring).

## When the process runs

On mains with her mind on: always (warm). Otherwise it starts with the first line that has to be made, or while ready-made lines are missing
(mains only), and ends after 10 quiet minutes, so the card can switch off.

## Lips

`tools/voice/lips.py`: the kana give the shapes and their order, the sound gives the time (its pauses are matched to the text's) and how far
she opens. Sent once with the start: `[[t, 'aa', 0.8], ...]`, `''` closes. `parts/voice.js` turns that into `G.anim.lips` every frame.

## The six voices

`tools/voice/voices.py`: each is designed once from a written description (never a real person or character) and kept as a clip; every line
is then spoken after that clip, by the INT8 model (24 steps) or, once it is there, the MF model (4 steps). Listen and choose: `~/.local/share/alice/voices/index.html`, `[voice] name`.
