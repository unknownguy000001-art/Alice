# Her voice

She speaks Japanese; the subtitle is English. Irodori-TTS v5 Small (MIT) makes the sound on the NVIDIA card, in a process of its own.
Everything heavy is git-ignored under `tools/voice/` (`.venv`, `src`, `weights`, `voices`, `work`). Install: `tools/voice/setup.sh`
(packages, the model as INT8, her voices; about 2.5 GB). `setup.sh judge` adds what compares takes: a speech-to-text, a judge of naturalness, a judge
of likeness, and the faster MF model (7 GB). Both stop on a phone hotspot before any download (`ANYWAY=1` goes on).

## How a line is written (this decides whether she sounds real)

The user found it by ear on 2026-12-23: with one mood tag in front she sounds robotic, with tags inside the sentence she sounds like a person. The pattern:

`[gentle, relieved]おかえり。[soft inhale]今日もがんばったね。[pause]<soft>ほら、おいで。</soft>`

- a quiet, small feeling, never a big one; very short phrases, one breath each; little spoken words (あの, もう, ほら, ねえ, ん);
- one real sound (a breath, a giggle, a sigh, a pause) between two phrases, never two next to each other; the end often softer than the start;
- one manner at the start, two or three words from the model's own list (`docs/tags.csv` of the Irodori repo; its guide: `docs/inference.md`, `docs/tag_examples.md`).
  English, lower case. Another manner only where the feeling really changes;
- vary it: not every line ends in `<soft>`, not every line has a giggle. Teasing and bossy, but quietly and close, not like an announcer.

A line in `app/defaults/*.json`: `{ en, ja, aloud, how }`. `ja`: her words, plain. `aloud`: the same words with the tags. `how`: the whole line's
manner in a few English words, used only where a line has no tags. Only
`app/alice/parts/voice.py` and `tools/voice/` ever read `aloud`: a tag can't reach a subtitle, her lips' shapes, her memory or her diary. A line of her mind: `aloud()` there.

## The way of a line

1. The page: `G.talk.say({ en, ja, how })` (`talk.js`) asks `G.voice.say` (`parts/voice.js`), which sends the line to the host.
2. The host (`app/alice/parts/voice.py`): a ready-made line (any `{ en, ja, how }` in `app/defaults/*.json`) has its file in
   `~/.local/share/alice/voice/<voice>/`, made ahead of time while she is on mains and says nothing: played at once. Any other goes to
   `tools/voice/voice.py`; more than 30 characters come sentence by sentence, so that she starts within 2 s. Her own words are never kept or logged: the sound lies in
   `$XDG_RUNTIME_DIR` (memory) until it was played.
3. It plays through her one stream, "Alice" in the mixer (`sound.py`), so muting her there mutes her voice.
4. The page hears `start` with the lips and shows the subtitle then; without a sound it comes after 2.5 s, or at once if she has no voice.

A new line waits for the one she is saying; only the newest waits; one older than 10 s is dropped. `parts.get('voice').hush()` (the stop
key: `stop()`) silences her at once.

## Subtitles only

Switched off (`[voice] on`), not installed, no card, less than 3 GB of memory free, `life.power_mode = "saver"`, or the process failed three
times. Muted and quiet hours: no sound either. With her voice on, `sound.py` plays no pops and chimes (alarms still ring).

## When the process runs

On mains with her mind on: always (warm). Otherwise it starts with the first line that has to be made, or while ready-made lines are missing
(mains only), and ends after 10 quiet minutes, so the card can switch off.

## Lips

`tools/voice/lips.py`: the kana give the shapes and their order, the sound gives the time (its pauses are matched to the text's) and how far
she opens. Sent once with the start: `[[t, 'aa', 0.8], ...]`, `''` closes. `parts/voice.js` turns that into `G.anim.lips` every frame.

## Her voices

`tools/voice/voices.py`: each is a clip kept in `tools/voice/voices/`, and every line is spoken after it (reference audio). Never a real person or character.
`voices.py page` makes the page to listen: `~/.local/share/alice/voices/index.html`, `[voice] name`.

**What decides whether she sounds alive** (2026-12-23, 12 to 52 takes of the two samples on the model's card, against the originals):

- **The clip.** The model copies its manner as well as its voice: a calmly designed clip (Pearl) makes the same shy line 5 semitones lower and shorter. With no
  clip the tags choose a voice that fits them. So a new voice starts from such a take, continued in several moods (`continuation`) to 30 s.
- **The codec, a little.** The fast one ends at 12 kHz: a giggle or whisper loses its air. A clip made with it is dull for ever, because the model copies the sound of
  the recording too. Clips and ready-made lines: the clear codec.
- **Not** the size of the model (FP32, half precision and the INT8 file come out alike: 0.91, 0.90, 0.91 of the original's voice), nor `tidy()`.
- **No program to choose by "naturalness"**: UTMOS22 calls the two samples the user loves the worst of all (2.1 and 1.5; Pearl 3.0).

## The model, and what it costs (RTX 3050 Laptop, 5 s of sound, measured 2026-12-23)

| | time | memory on the card |
|---|---|---|
| full model, 40 steps, clear decoder (ready-made lines, several takes) | 8.5 s | 5.2 GB |
| full model, 40 steps, fast decoder | 4.5 s | 3.4 GB |
| full model, 16 steps, fast decoder (what she says live) | 2.0 s, 1.6 s for a 3 s line | 3.4 GB |
| the INT8 file run as it is | 16 s | 1.7 GB |
| MF (4 steps) | 0.3-0.5 s | 3.3 GB |

The full model comes as the INT8 file (1.4 GB to download) and is turned back into half precision while it loads: only then PyTorch can replay its
graphs on the card. `voices.py lines` makes every ready-made line, 3 takes each, and keeps the best; without it she makes them herself while idle.
