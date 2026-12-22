# Her mind (Phase 4, round 4.1)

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
- Open: forum posts say that answers name the model `...-external`, and that 4006 sometimes stays after 00:00 UTC. No answer from Cloudflare found.

## What is sent

Her rules (`talk.py`), her character (`personality.md`, without its notes), the tool, as many of the last exchanges as fit, the
time, the class of the app you are in (never a private one), whether you have just come back, and your message. At most ~2,450
tokens by our count (3 bytes each, rather high); rules, character and tool are ~1,890 of them.

## Limits

- One file, `~/.local/state/alice/mind-requests.json`, counts every request before it is sent, retries and failed ones too.
  200 a day; one message takes one request, two or three when an order was refused.
- "Left today" is **our estimate** from the tokens in each answer; without one, the most it can have cost. Cloudflare's own
  number is on its dashboard; other programs on the same account are not in ours.
- 8 s to connect, 30 s for an answer. The thread waits, never the main loop or her body.

## The one tool

`act(say, mood, action, options)`, made from `ACTIONS`, `VALUES` and `MOODS` of `act.js`; mindtest fails when they differ. Not offered:
clip names, and the strength and length of a face. Nothing in it reaches outside her: no music, windows, settings, timers.
What comes back is checked twice: `tools.py` (places are fixed words or your open windows), then `act.js`.

## The test version (`tools/mindalice`)

Own unit (`alice-mind`), own copy of the settings (`~/.config/alice-mind/`), own log and list in `~/.local/state/alice-mind/`. The list,
`what-you-typed.jsonl`, holds what you typed, her orders and the times (`times` shows it, `forget` deletes it); only this version writes one.
