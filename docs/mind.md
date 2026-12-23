# Her mind (Phase 4; diary and surprises since 2026-12-23)

You type to her in the chat box (Tray > Talk to her…), a model answers, and she moves through `act.js`. The decisions: `docs/decisions.md`.
Code: `app/alice/mind/` (its `__init__.py` says what each file does), `app/web/js/chat.js`. Test: `tools/mindtest.py`.

## Cloudflare Workers AI (read in its docs on 2026-12-22; look again before relying on it)

- Address: `https://api.cloudflare.com/client/v4/accounts/<account id>/ai/v1/chat/completions`, `Authorization: Bearer <token>`
  ([docs](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/)).
- Model `@cf/google/gemma-4-26b-a4b-it`: tools yes; reasoning is on unless `chat_template_kwargs: {"enable_thinking": false}`
  ([model](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/), its `sync-input.json`).
- 9,091 neurons per million tokens in, 27,273 out; 10,000 neurons a day free, new at 00:00 UTC (01:00 here in winter, 02:00 in summer).
  Free plan: after that an error, never a bill. **Workers Paid plan: more than that is charged** ([pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)).
- Limit reached: HTTP 429, code 3036 ([errors](https://developers.cloudflare.com/workers-ai/platform/errors/)); people in Cloudflare's forum see 4006. Full: 429 with 3040.
- The free plan lost some models on 2026-07-28; this one was named as staying ([changelog](https://developers.cloudflare.com/changelog/post/2026-07-28-models-require-workers-paid/)).
  If that changes: 403 with 5035, and she says so.
- Texts are not kept after the answer and not used for training; sizes, times and token counts may be kept
  ([data](https://developers.cloudflare.com/workers-ai/platform/data-usage/)).
- Other free models, tried 2026-12-23 with her character: `@cf/zai-org/glm-4.7-flash` is a third cheaper and as fast, but its Japanese makes little sense;
  `@cf/qwen/qwen3-30b-a3b-fp8` is gone (410, 5028), though the price list still has it. Gemma stays.
- Open: forum posts say that answers name the model `...-external`, and that 4006 sometimes stays after 00:00 UTC. No answer from Cloudflare found.

## What is sent

Her rules (`talk.py`), her character (`character.py`: `personality-alice.md` in `~/.config/alice/` if it is there, else your `personality.md`, else
the neutral example; without its notes), as many of the last exchanges as fit, and your message with a note in front: the time, the app you are in,
its class, kind and **window title**, the **song** that plays, whether you have just come back, her pose, place and tiredness, her mood in words
with the reason, and from her memory up to 6 facts and 2 old messages of yours. At most ~3,800 tokens by our count (3.5 bytes each).

**Never told:** a private app or title (your lists, `senses.py`), and nothing of mail and messages, neither the program nor a page of them
(`apps.py`, `yours`). A title is cut to 80 characters, without your user name, addresses, links and long numbers (`apps.plain`). Her plans hear of a title or a song once.

## What she answers

A tag for her body, then one or two lines; each has the Japanese she speaks, the English subtitle and how it sounds. One message is one request.

    [climb firefox, smug]
    ja: ... | en: ... | how: teasing, low voice

- It is **streamed**: `tools.read` looks at the text so far, and a line is said as soon as it is whole. `talk.py` sends `{ en, ja, how }`, `chat.js` passes it to
  `act.do('say', { text, ja, how })`. The next line waits until the one before can be read; a voice that keeps a waiting line itself sets `G.talk.queues = true` and gets each at once.
- **Tags for her voice** (2026-12-23, `tools.VOICE`) stand inside the Japanese: `[teasing, amused]ねえ、[soft breathy chuckle]また。<soft>だめなの？</soft>`. `tools.line()` splits them:
  `ja` is plain and goes everywhere (subtitle, memory, diary, page), `aloud` has the good tags and goes only to `parts/voice.py` (`mind.voiced`) and back to the model with the last exchanges.
  The model gives the sounds but never the manner at the start (0 of 11), so `tools.in_voice()` takes it from her face and softens every second end.
- A missing part is no problem: no `ja`, only the subtitle; words without a name are sorted by their letters. Tags, `[note: They like tea]`, `(sigh)` and `*looks away*` never reach the bubble.
- Faces: she may name all of `docs/architecture.md`; one that `act.js` doesn't have yet becomes the nearest (`tools.face`).
- Typical (2026-12-23, 19 messages): 1.0-2.3 s to the first line for 13 of them, 3.5-10 s for 4, and 2 gave up after 12 s (Cloudflare was slow at times); ~2,080 tokens in and 30-80 out, ~20 neurons; with the voice tags ~2,800 in, **~27 neurons**, and as fast (0.9-1.9 s, 11 messages).

## What the code makes sure of (`talk.py`, `feel.py`)

- **Possible moves only:** with each message `chat.js` (`bodyNow`) says which moves her body can do now; only those are offered.
  Each order is checked again before it starts (`cannot`), and her words are shown after her body took it.
- **The choice is left to her** ("surprise me"): it is offered from moves that fit her energy, boredom and the time of day, and the model
  must pick one. If it doesn't, fails or can't be reached, her body picks one. This holds for wordings that `feel.left_to_her` knows
  (33 tested, 13 languages and more); any other wording is up to the model. Not while she is hidden, paused or held.
- **You are worn out or sad** (`feel.worn`, listed words): she is told to be soft; the small model teased on otherwise.
- **"Watch me!" without a move:** her body makes one. **Stunts she has no clip for** (`feel._STUNT`: flips, cartwheel, ...): no move is
  offered, an answer that announces one is replaced by a fixed line. Both know only listed words.

## Her own life (round 4.1b: `life.py`, `web/js/life.js`)

- A plan is a mood, 2-4 moves with a reason (`reason()` in `js/wants.js` has the last word and logs it) and sometimes one line `{ en, ja, how }` (when something happened, else every second time, never past the `talk_first` limit). `brain.js` asks `life.js` for the next move when she is free (`take`); no plan:
  `choose()`: her wants (`docs/day.md`). The next plan is asked for while the last move plays.
- Something happens (you are back, another app, music, evening or night): a small move of hers ends softly and her body answers at once
  without the model (`ANSWERS`; 0.1-0.9 s, measured), then a new plan. Every plan gets another wish (`WISHES`), else the small model plans the same thing each time. `checked()` drops repeats.
- Slider `[mind] own_life` (0 off, 0.5 a plan every ~6 min, 1 every ~3 min), events at most one a minute. ~2,460 tokens in and 100 out, **~25 neurons** each:
  ~250 an hour in the middle. None while you are away, she is hidden, paused or asleep, or for 10 s after your talk.
- **Slow answers (measured 2026-12-22):** connecting takes 0.1-0.8 s, a normal answer 1-4 s, but now and then one request gets stuck at
  Cloudflare (1 of 10 never came in 30 s). Chat sends the same request again after 2 s, takes the first answer and gives up after 7 s; a plan gives up after 14 s
  and tries once more. `connect`, `wait` and `read` stand in each `mind` line of the log.

## Memory, mood, speaking first, personalities (2026-12-22, simple versions)

- **Memory (`store.py`):** one SQLite file for each personality, `~/.local/share/alice/memory-NAME.db`, only you can read it. Facts come as a
  note with her answer (no extra request) and are kept only if they share a word with what you wrote; plain ones ("my name is ...") also
  without a note. Found by words (rare ones count more), age and importance. Nothing is kept while a private app is in front or if a message
  looks like a password. See, change, delete: Memory in the chat box, or `tools/mindalice memory`. Deleting takes the messages it came from
  with it and overwrites them in the file. "New" starts a new conversation; memories stay.
- **Mood (`pad.py`):** pleasure, arousal, dominance; events push them, they fade by half in 40 min (arousal: 12). It shows in her words, a light
  face under all others (`feelings.js`) and which moves she likes (`brain.js`, wishes, free choices). Kept in the memory file.
- **Speaking first (`first.py`):** back after 5 min or more, late, or a thought. `[mind] talk_first`: at most so often an hour (0 never, default 8),
  together with the lines in her plans and her reactions to your screen. Never in fullscreen, quiet hours, private apps, a focus session, while you
  are away or she is hidden. With her mind on, most ready-made lines (`messages.json`) are left out (`talk.js`, `USEFUL`).
- **Ignored for 20 min** (no word, no touch): she wants a pat, attention, or a break for you (after 50 min without one), three steps 4 min apart,
  then she sulks for 7 min and forgives you by herself. Ready-made (`days.json`, `wants`), so it costs nothing and works without a mind. A pat or a word ends it; leaving too.
- **After a reaction to your screen** (`screen.py` calls `mind.remark(kind, title)`): one clever line within 3 s, or nothing. Not for private things,
  nor if you have moved on to another window.
- **Personalities (`character.py`):** `tools/mindalice personality NAME` or Settings > Behaviour > Her mind; at once, without a restart. The files
  are never written. Her name is the last word of the file's first heading.

## Her days (2026-12-23)

- **Diary (`diary.py`):** pats, throws, programs (never a private one, no titles) and times are counted while they happen. In the evening (22:30), or at the
  next start (2 s after her page is there, before the day's surprise is made), one request turns them and your talks into 3-5 sentences; without a mind code writes it. Her day ends at 05:00. What was counted is kept when she stops or the laptop shuts down; a day with talks gets its entry even if that failed. Every message carries
  the last two entries, five running jokes and the last surprises (`store.past()`). Chat box > Diary: read, change, delete. She minds.
- **Running jokes:** come with the diary, only if they share a word with what you two said; how often each came up is counted.
- **The day's surprise (`parts/days.py`, `js/parts/days.js`):** note, gift, story, drawing, mission, habit, question or quiz; not one of the last five kinds, none
  twice (`given` in her memory). Made after 20:00 for tomorrow, else at the first quiet moment (2-10 s), shown ~10 s after she is there. By her mind
  from your last days, else one of 40 in `days.json`; those used up and no mind: none.
  What the model gives is checked: gifts, moves and the motifs of a drawing are from lists, and code writes what a habit promises, so she can keep it.
  The card lies beside her and never on the chat box: it slides away when that opens or is pulled onto it.
  Gifts go to the corner's shelf (`corner.add(item, why)`) once there is one. A mission you took: she asks after 3 hours.
- **Orders:** `surprise` (the last one again), `surprise note [name=...]` (a ready-made one, to look at), `want pat step=2` (1-4). `ALICE_DAY_SHIFT=1`: she believes it is tomorrow.

## Limits

- The only limit: 9,500 neurons in a UTC day (`budget.py`). One file, `~/.local/state/alice/mind-requests.json`, counts every request before it
  is sent, retries and failed ones too. Her plans and first words stop at 8,000 and get that evenly over the day (600 at midnight UTC, all from 23:00);
  the last 1,500 are only for answering you. Together ~320 plans, or ~350 messages.
- Nothing left, no internet or Cloudflare ill: her body lives on, your message gets a small move and a small sound of ours, no error on the screen (it is in the log).
  Only what you can mend (the keys, the plan) is said in the chat box. It shows 0 left.
- "Left today" is **our estimate** from the tokens in each answer; without one, the most it can have cost. Cloudflare's own
  number is on its dashboard; other programs on the same account are not in ours.
- 8 s to connect. After 1.5 s without a line she thinks visibly (looks up, hand at her chin, "んー…"); after 7 s she says a ready line ("...Say that again?") and the late
  answer is dropped. Speaking first: 12 s. The thread waits, never the main loop or her body.
- `[mind] provider = "auto"`: Cloudflare as soon as both keys are in `secrets.env`, else off. An old untouched "off" was moved to it once.

## What she can order

The moves and faces of `act.js` (`ACTIONS`, `VALUES`, `MOODS`); mindtest fails when they differ. Not offered: clip names, and the strength and
length of a face. Nothing reaches outside her: no music, windows, settings, timers. `tools.py`, `chat.js` and `act.js` each check an order.
Only her plans (`life.py`) still use a tool call, `plan`.

## The test version (`tools/mindalice`)

Own unit (`alice-mind`), own copy of the settings (`~/.config/alice-mind/`), own log and list in `~/.local/state/alice-mind/`. The list,
`what-you-typed.jsonl`, holds what you typed, her words, her orders and the times (`times` shows it, `forget` deletes it); only this version writes one.
