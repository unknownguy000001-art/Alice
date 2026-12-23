# Her corner

A bed, a desk with a chair, a lamp and a shelf at the bottom right of the screen (`[corner] side`). She sleeps, writes her diary and sulks there.

| File | What |
|---|---|
| `app/web/js/parts/corner.js` | when it is there, what she does in it (`bed`, `desk`, `sulk`, `shelf`, `out`), her arms there, the shelf's things on the page |
| `app/web/js/parts/corner/furniture.js` | the shapes: every piece, the 12 kinds of things (`ITEMS`), where she sits and lies (`PLACES`) |
| `app/web/js/parts/corner/draw.js` | shapes to a still picture: two-tone shade, a cast shadow, dark lines |
| `app/alice/parts/corner.py` | what is on the shelf (`~/.local/share/alice/shelf.json`), where clicks are for it |
| `app/defaults/corner.json` | her clips there, the first things on the shelf, what she says when she sulks |

## How it is drawn

- Each piece is drawn once, with her renderer, into a still picture under hers, and again only when her size changes. No cost per frame while she
  is elsewhere. Sizes are metres for a girl of 1.434 m, scaled by her height, so they follow the Size slider.
- She is seen straight from the front. The furniture is drawn slanted (`SLANT`): what is further back is a little higher, so you see the tops.
- What stands in front of her hides her through its unseen shape in her own picture (`solid`; the blanket: `wall`), so nothing has to be drawn above
  her but the lamp's light. `deep`: how far she is into the room (the shapes come nearer, she stays). `up`: how far the floor there is above the
  bottom of the screen.
- She stands on a platform of her own there (`corner` in `physics.js`, `own: true`): nobody else lands on it or jumps to it.

## When it is there

`[corner] show`: `auto` = on an empty workspace, and over windows only while she uses it (it fades in as she arrives); `always`; `never` (she
sleeps on the floor as before). Not in Big Screen, not for a chibi. Clicks go through it, except the things on the shelf: point at one for why she
keeps it, click it and she takes it down.

## Bed and waking

- `Do "wakeup"`: asleep in bed she opens her eyes, sees you, sits up under the blanket, puts it back, stretches and yawns on the bed's edge, gets out (~20 s). A poke,
  `wake` and the end of her sleep go the same way; called for something else, she gets up without the stretching. `wakeup from=bed` puts her to bed asleep first, at
  once, for the first minute after a login.
- Sitting in bed is made from the chair clip (`straight`: her knees; `yaw`: along the bed), the stretch is the end of the yawn clip on top of that seat
  (`over`): `corner.json`. There are two blankets, lying and sitting up (`HER`, `LEGS`); what is under them is cut off by their outline (`coverTop`).

## Sizes

She is as big as the Size slider says, and so is her corner: at 600 it is as wide as the screen. Then the shelf has one board (`fit`), and she goes to her chair
between the desk and the bed instead of round the desk (`walkIn`).

## The shelf

`host.parts.get('corner').add('crane', 'You laughed at my joke.')` puts something on it; from a script: Do `shelf_add item=crane why="..."`. Kinds: `ITEMS`
in `corner.py` (anything else is a present). The newest 12 are on the shelf, the newest first; older ones stay in the file. The words are
private: never in a log.
