# Phase 4 (Mind): the plan

The user's design (2026-12-21), condensed. Branch `phase-4-mind`. Its decisions (models, key, what she may send, the
daily cap, where the memory lives, Python only, her personality): `docs/decisions.md`. Ground rules that already hold
(never waiting, one command path through `act.js`, privacy): `docs/conventions.md`.

One round per session; stop for the user's test after each. Round 4.1 is built and waits for the user's test (`docs/mind.md`).

## Rounds

- **4.1 Chat and actions.** A chat input, a cloud LLM, and actions from `act.js` (tools made from its `ACTIONS`; a refused
  order goes back to the model as text). No memory yet. A neutral example
  `personality.md`; the user's own is private. Models and how to look up their parameters: `docs/decisions.md`.
- **4.1b "Her own life": planned, not built.** After the merge and the `main.js` split, before 4.2.
  - Every few minutes, or when something happens (the user comes back, music starts), the mind chooses what she does next: a
    short plan of 2-4 moves and a mood.
  - It knows where she is, what she just did and the time, so she doesn't repeat herself.
  - It can choose single animations by name, only from the ones the user allows.
  - If the AI is slow, offline or out of its free limit, her normal behaviour continues.
  - At most 80 requests a day, so enough stay for chat. A slider sets how active she is.
  - Open, for the user: the 80 come out of the 200 a day (120 stay for chat); the list of allowed animations is still to come
    from the user (today no clip names are offered); newly sent to Cloudflare, and without the user typing: where she is
    (today only along with a chat message), her last moves, whether music is on (never the title).
- **4.2 PAD emotion engine.** A continuous mood (pleasure, arousal, dominance) that decays back to her baseline with a
  tunable half-life. Each new memory records the mood change it caused.
- **4.3 Memory store.** Simple retrieval (meaning + recency + importance); inspect, edit, delete; atomic writes (a failed
  AI reply is never saved); facts that change get an end date instead of being deleted (`valid_from` / `valid_to`);
  near-duplicates are merged, not stored twice. Save 20–30 test questions with expected answers as an eval set.
- **4.4 Hebbian links + spreading activation,** combined with keyword + meaning search (not replacing them). Kept only if
  the 4.3 eval set does not get worse.
- **4.5 Mind cubes + nightly diary.** Cubes are topics that grow and update.
- **4.6 Rollback.** A daily backup of the memory DB; undo the last change.
- **4.7 Upper-body gestures,** clips first (`docs/animations.md`; missing clips go on its download list).
- **4.8 Proactive talk.** Event triggers and timers start conversations, within a talkativeness slider and quiet hours.
- **4.9 Local model backend.** For small models, keep free-text chat and JSON extraction as separate calls. Ask before
  installing a runtime.
- **4.10 Mind Scan.** A 2D inspector first (search, timeline, mood, edit/delete), then the 3D constellation view on the
  same data (hover/click cards, no floating labels). Served on 127.0.0.1 only, with a random secret token in the URL and
  an Origin check.

## Every round

- The privacy marker test covers the memory DB: 0 hits.
- 0 main-loop stalls (`./alice check`).
- The RTX stays asleep unless the local model is on.
- Its own mouse-free test with a fake provider (no network, no cost); real cloud calls only in the user's tests or with
  the user's OK. (Carried over from the archived plan.)

## Research pointers

- HeLa-Mem (ACL 2026): a Hebbian memory graph.
- A-Mem (NeurIPS 2025): memories that update each other.
- Generative Agents (Park et al. 2023): recency + importance + relevance.
- HippoRAG (2024): graph recall.
