# Writing room library files

The rules every library file follows. The fixed vocabulary (bands, wealth
tiers, conditions, material classes, size bands, categories, roles, layout families, purposes and
anchors) is in [`library.json`](library.json). Use only names from it. If something you need is
missing, use the nearest name and list the gap in your report: never invent one.

All files are UTF-8 JSON, two-space indented, with no comments. A key starting with `_` (such as
`_readme`) is ignored by the loader.

## Shared rules

- **Sizes are in cells.** One cell is about 1.5 m (5 ft). A size is `[w, h]` with the piece's back
  at the top (north): a single bed is `[1, 2]`, a double `[2, 2]`, a wardrobe `[2, 1]`.
- **Bands** are `medieval`, `industrial`, `modern`, `scifi`. **Wealth** tiers are `poor`,
  `modest`, `wealthy`, `elite`. **Conditions** are `ruined`, `worn`, `kept`, `pristine`.
- **Write your own words.** Names, categories and sizes are facts and may come from the
  sources in `../library-seed/sources.json`. Descriptions are always new text.
- Keep every entry useful in play: the game's GM reads descriptions, and the game draws each
  object's sprite from its `physical` text.

## Objects: `objects/<group>.json`

```json
{
  "objects": [
    {
      "id": "bed.single",
      "category": "bed",
      "size": [1, 2],
      "heightM": 0.8,
      "walkability": 0.3,
      "forSleep": true,
      "light": 0,
      "back": "north",
      "wealth": ["modest", "wealthy"],
      "bands": ["*"],
      "onlyGenres": [],
      "names": {"*": "bed", "scifi": "bunk"},
      "parts": {"frame": "wood", "cover": "fabric"},
      "partsByBand": {"scifi": {"frame": "metal", "cover": "synthetic"}},
      "tags": ["bed", "furniture"],
      "container": false,
      "lootPool": null,
      "text": {
        "description": "{A:condition} {frame} {noun} made up with {cover.color} {cover} covers.",
        "physical": "Top-down view of a single {noun}: {frame.color} {frame} frame, {cover.color} {cover} blanket, pillow at the top."
      },
      "aliases": ["cot"],
      "sources": ["rimworld-wiki"]
    }
  ]
}
```

- **`id`** is `<category>.<name>`, lower case, dots and underscores only, unique across the whole
  library.
- **`category`** from `library.json`.
- **`heightM`**: the real height in metres, from the floor to the top of the usual one: a rug
  0.02, a stool 0.45, a table 0.75, a bookcase 2. The game casts shadows by it and draws
  anything under 0.15 flat on the floor, so solid furniture is never lower than that.
- **`walkability`**: 0 for solid furniture, 0.3 for anything slept on, 1 for things you walk over
  (rugs, mats, floor markings), 0.5–0.8 for low clutter you can step past.
- **`forSleep`**: true only for things slept on. A sleep object at least `[2, 2]` sleeps two;
  anything narrower sleeps one.
- **`light`**: 0 unless it gives light. A candle about 0.2, a lamp or lantern 0.4–0.6, a
  hearth 0.8–1.0. Tag it `light`.
- **`back`**: `north` for anything with a front and a back (beds, wardrobes, desks, stoves, shelves,
  altars). `null` for pieces with no front (barrels, round tables, rugs, statues, crates).
- **`wealth`**: the tiers it suits. A shape that only the rich own (a four-poster) is `wealthy` and
  `elite`. Most plain furniture spans two or three tiers.
- **`bands`**: `["*"]` for all four bands, or a list. **`onlyGenres`** narrows further by the free
  setting genre, such as `["fantasy"]` for an alchemy bench. Usually empty.
- **`names`**: the noun per band, with `*` as the fallback. Give a band its own noun whenever the
  thing has a different name there ("hearth", "cast-iron range", "galley unit").
- **`parts`**: part name to material class (from `materialClasses`). One to three parts.
  **`partsByBand`** overrides parts per band.
- **`text.description`** is one in-world sentence. **`text.physical`** is a top-down view for the
  sprite, with the back edge at the top of the image. Tokens:
  - `{noun}`: the band's name;
  - `{<part>}`: the material picked for that part (for example "oak");
  - `{<part>.color}`: one of that material's colours;
  - `{condition}`: the condition word, empty when the condition is `kept`;
  - `{A:<token>}`: "a" or "an" plus that token, agreeing with the first word that follows once
    filled, so `{A:condition}` gives "a worn" or, when the condition is empty, agrees with the
    next word. Use it for every article before a token (`{A:noun}`, `{A:frame}`), never a fixed
    "a" or "an", because nouns and materials change by band.
- **`container`**: true for things that hold loot (chests, cupboards, shelves of goods).
  `lootPool` stays `null` (pools are written per run).
- **`sources`**: the ids from `../library-seed/sources.json` that the entry's facts came from, or
  `["claude-authored"]` for a new entry.

Shape changes are separate objects: a straw pallet, a single bed, a double and a four-poster are
four objects. Material changes are not: an oak table and a pine table are one object.

## Items: `items/<group>.json`

Carried things (game `itemTemplates`: loot, tools, food, clothing), one JSON file per group. The
groups are `food_drink`, `medicine`, `tools`, `weapons_armour`, `clothing`, `jewellery_trinkets`,
`documents_keys_money`, `light_containers`, `materials`, `tech`, `magic`.

```json
{
  "_note": "Food and drink.",
  "items": [
    {
      "id": "drink.wine_bottle",
      "category": "drink",
      "type": "consumable",
      "bands": ["*"],
      "onlyGenres": [],
      "quality": "common",
      "price": 2,
      "names": {"*": "bottle of wine"},
      "description": {"*": "A corked bottle of red wine."},
      "looks": [
        {"key": "glass", "bands": ["*"],
         "physical": "A dark green glass wine bottle with a cork stopper and a plain tan paper label"}
      ],
      "tags": ["drink", "alcohol"],
      "aliases": ["Wine bottle", "Bottle of red wine"],
      "sources": ["harvest"]
    }
  ]
}
```

- **`id`** is `<category>.<name>` (one dot), unique across all item files. **`category`** is one of
  `food`, `drink`, `medicine`, `tool`, `weapon`, `armour`, `clothing`, `jewellery`, `document`,
  `key`, `money`, `light`, `container`, `material`, `trinket`, `tech`, `magic`.
- **`type`** is the game's item type: `misc`, `consumable`, `material`, `wieldable`, `head`,
  `face`, `torso`, `innerTorso`, `pants`, `gloves`, `boots`, `necklace`, `ring`. Food, drink and
  medicine are `consumable`; weapons and hand tools are `wieldable`; worn things use their slot.
- **`bands`** and **`onlyGenres`** work like an object's. **`quality`** is `common`, `uncommon`,
  `rare`, `epic` or `legendary` (most are common). **`price`** is 1–6, relative within a band:
  1 trifle, 2 cheap, 3 ordinary, 4 dear, 5 costly, 6 treasure.
- **`names`** and **`description`** work like an object's, but there is no token filling: plain
  text per band, `*` as the fallback. Give a band its own name when the thing is called
  differently there ("ale jug" / "beer bottle" / "beer can").
- **`looks`** is what makes items different from objects: one entry per image. `key` is short
  (`glass`, `steel`, `holo`), unique within the item. Each look's `bands` is `["*"]` (every band
  the item has, so a medieval-only sword's one look is `["*"]`) or a list, and **together the looks cover exactly the item's bands, each band once** (the checker
  enforces it: a gap and an overlap are both errors).
  - A look that covers two or more bands must describe something that really looks the same in
    each of them (a loaf, an apple, a rope, a wine bottle, a gold ring). When in doubt, split.
  - **`physical`** is the image prompt, one sentence, the object alone: shape, colours,
    materials, one or two details. No background, no "icon", no camera words, no people or
    hands, no text or lettering, no scenery, and under 300 characters.
  - The gallery draws on white and cuts the background out, so white, clear or very pale objects
    lose parts. Give such things colour: "pale blue-tinted glass", "cream linen with brown
    stitching", "grey steel".
- **`tags`** are free lower-case words. **`aliases`** are the harvest names this entry stands
  for, exact spelling, so a later step can map a model's invented item to a library one.
  **`sources`** is `["harvest"]` or `["authored"]`.

One shape = one item: a dagger, a short sword and a longsword are three items. A material or
colour change is not: an oak staff and an ash staff are one item.

To check the files (and see the coverage table):

    python -m worldgen library items --coverage

To write the art-review scenarios (one per set: `shared` holds every look covering two or more
bands, `medieval`/`industrial`/`modern`/`scifi` hold their single-band looks) into the gallery
folder, then pull back the images a person kept:

    python library-seed/make_item_art_scenarios.py
    python library-seed/pull_item_art.py <set> --kept

Kept images land in `library/item-sprites/<item id>.<look key>.webp`, with the set's entries in
`library/item-sprites/index.json`.

## Materials: `materials.json`

```json
{
  "wood": {
    "medieval": {
      "poor":    [{"name": "rough pine", "colors": ["pale", "grey-brown"]}],
      "modest":  [{"name": "ash", "colors": ["honey"]}],
      "wealthy": [{"name": "oak", "colors": ["golden-brown"]}],
      "elite":   [{"name": "carved walnut", "colors": ["dark brown"]}]
    }
  }
}
```

Every material class × band × wealth tier gets one to four materials, each with one to three
colours. A material name is a short phrase that reads well before a noun ("rough pine bed").

## Conditions: `conditions.json`

```json
{
  "*":     {"ruined": "wrecked", "worn": "worn", "kept": "", "pristine": "spotless"},
  "wood":  {"ruined": "rotting", "worn": "scuffed", "kept": "", "pristine": "polished"}
}
```

One adjective per material class and condition, with `*` as the fallback. `kept` is always `""`.

## Size bands per family: `library.json` → `familySizeBands`

```json
{
  "bedroom": {
    "bands": [
      {"name": "narrow", "cells": [8, 14], "aspect": [2.5, 3.5], "maxFloorPerPiece": 2},
      {"name": "tiny",   "cells": [1, 11]},
      {"name": "small",  "cells": [12, 24]},
      {"name": "medium", "cells": [25, 48]},
      {"name": "large",  "cells": [49, 400]}
    ]
  },
  "privy": {
    "maxFloorPerPiece": 2,
    "bands": [
      {"name": "stall", "cells": [2, 4]},
      {"name": "small", "cells": [5, 8]}
    ]
  }
}
```

- A family listed here uses **only its own bands** — in layouts' and recipes' `sizeBands`, in room
  ids (`bedroom.narrow.a.tight.flush`) and in every check. Every other family shares `sizeBands`.
- A room's band is the **first entry whose cell range — and aspect range, when given — holds it**,
  so list the pickier band first: a 5×2 bedroom (10 cells, 5:2) reads `narrow`, not `tiny`.
- **`aspect`** is `[lo, hi]` (hi at most 4): the long side may read `lo`–`hi` times the short. A
  band's own window may stretch past the family's usual 2-to-1 cap — that is how a 5:2 servants'
  room stands — but only inside the band.
- **`maxFloorPerPiece`** (the family's, or a band's overriding it) caps a room's free floor cells
  per placed piece at any clearance: a privy with one toilet and 15 free cells is rejected.
- The composer **never pads a room up to a band**. A recipe that cannot reach its band at a
  clearance ships no room there and the generator prints why.
- Recipes (and luxury pool entries) must name bands **of their own family** — a bedroom recipe
  naming `stall` is an error, and so is a bedroom recipe still naming `tiny` after the family's
  table drops it.

**Closets** (`closet` family) follow the reach-in rule on top: bands `reach` (1–2 cells, a lined
cupboard) and `walkin` (3–4); doors on **one side only**; a walk-in needs a door on that side, a
reach-in needs no door cell and no free floor at all — its pieces are used from the doorway.

## Layouts: `layouts/<family>.json`

```json
{
  "layouts": [
    {
      "id": "bedroom.small.a",
      "family": "bedroom",
      "sizeBands": ["small"],
      "minInterior": [3, 4],
      "maxInterior": [5, 5],
      "slots": [
        {"id": "bed",   "role": "sleep",       "size": [1, 2], "anchor": "wall:far",  "count": "singles", "back": "wall"},
        {"id": "side",  "role": "bedside",     "size": [1, 1], "anchor": "beside:bed"},
        {"id": "store", "role": "storage.big", "size": [2, 1], "anchor": "wall:side", "back": "wall"},
        {"id": "chest", "role": "storage.small", "size": [1, 1], "anchor": "corner", "optional": true},
        {"id": "lamp",  "role": "light.small", "size": [1, 1], "anchor": "corner", "minWealth": "modest"}
      ],
      "grow": [
        {"role": "decor.floor", "size": [1, 1], "anchor": "corner"},
        {"role": "seat", "size": [1, 1], "anchor": "beside:store"}
      ]
    }
  ]
}
```

- **`id`** is `<family>.<size band>.<letter>`, unique.
- **`family`** is the file's family from `library.json`. **`sizeBands`** are the bands the layout
  serves, always from the shared `library.json` → `sizeBands` table (a family's own bands — see
  [Size bands per family](#size-bands-per-family-libraryjson--familysizebands) — belong to its
  recipes and rooms, not its layouts).
- **`minInterior`** and **`maxInterior`** are the interior `[w, h]` it works in, the wall ring
  excluded. The layout must work at `minInterior` with the door on any wall.
- **Slots:**
  - `id` unique within the layout; `beside:` and `around:` name these ids.
  - `role` from `library.json`.
  - `size` is the north-facing size of the piece the slot takes.
  - `anchor` from `library.json` → `anchors`, combined with `+` when needed.
  - `count`: a whole number, `[min, max]`, `"singles"` (one per single sleeper) or `"couples"` (one
    per couple). Only `sleep` slots use `"singles"`, only `sleep.couple` uses `"couples"`.
  - `optional: true` slots are dropped first when the room is tight.
  - `minWealth` makes a slot appear only at that tier or above.
  - `back: "wall"` turns the piece so its back is against its wall. Leave it out for pieces
    that face into the room or have no back.
- **`grow`** slots are added in order while space remains, in rooms bigger than `minInterior`.
- **Fit rules** (the checker enforces them):
  - at `minInterior`, the slots' total area, counting each `count` at its maximum and `singles` and
    `couples` as 2, is at most 40% of the interior area, so people can walk;
  - every slot fits inside `minInterior` in some orientation;
  - a `row:` slot's count times its width fits along the shorter interior side;
  - `beside:` and `around:` point at slots in the same layout.
- **Sleep:** bedroom layouts use `sleep` with `"singles"`, `bedroom.master` uses one
  `sleep.couple` with `"couples"`, dormitories use rows of `sleep` with `"singles"`. Kitchens,
  dining rooms and common rooms never have sleep slots. A `hut` has one sleeping corner.
- **Wash:** a `washroom` holds all three fixtures — toilet, bath and basin — a `privy` is the
  toilet alone (it may keep a basin, never a bath) and a `bath` room the bath (never a toilet);
  `fixed_rooms.py` checks the pairing. The privy family is also the outhouse: a latrine, a
  garderobe, a water closet — the assembler places those as outbuildings later, by era and
  wealth.
- **Variety:** 2–4 layouts per size band a family really uses (a dormitory has no tiny band, a
  washroom no large one). Make variants genuinely different: a different wall for the main
  piece, a centred versus a wall-hugging arrangement, an L versus a straight run.
- The layout is generic. The purpose binds roles to categories, so one workshop layout serves a
  forge and a fabricator bay.

## Access: `library.json` → `roleAccess`

A piece of furniture is only furniture if a person can stand somewhere to use it. Each role
carries an access rule in `library.json`'s `roleAccess` table, and the rules resolve to
**access cells** — the cells someone must be able to reach to use the piece:

- `both-long` — every long side needs its own cell (all four sides when the piece is square
  and stands free): a double bed standing free.
- `one-long` — one of the long sides is enough: single beds, child beds, sickbeds, cell beds.
- `front` — the side opposite the piece's `back`; any one side when it has no back: seats,
  chests, wardrobes, shelves, displays, bedides.
- `any` — any one side: tables and desks.
- `none` — nothing: lights, decor and optional pieces (an optional piece is never a
  constraint, whatever its role).

Every role in `roles` must carry one of the five; `library check` and `library groups` flag a
missing entry. A rule may carry a `relax` — `{"wealth": ["poor"], "clearance": ["tight"],
"to": "one-long"}` — that applies only when a room's `wealth` is exactly the relax's tiers
and its clearance one of its own (a room for poor and modest must satisfy modest). The
shipped relax is `sleep.couple` (both-long) dropping to one-long for a poor, tight room.

The rules resolve to constraints of cells, each `{"cells": [[x, y], ...], "need": n}`:

- A **mandatory** constraint is one cell with `need` 1 — that cell must stand free and
  reached. A **limited** constraint is a choice of cells with `need` 1 — one of them is
  enough.
- Each side contributes one cell: the side's **foot end**, the end away from the piece's
  `back` (a bed is entered at the foot); the side's middle cell when there is no back — of
  two middle cells the lower-left one, the western of a horizontal pair, the southern of a
  vertical. `front` uses the middle cell of the side opposite the back.
- **A bed lying lengthwise** — its `back` on one of its long sides — is used from the
  opposite long side alone, one limited constraint over that side's cells, whatever its
  rule says. A double bed lying lengthwise keeps this at every wealth.
- **A bedside locks a bed side:** a bedside standing beside a one-long bed's head on one
  long side makes that side's foot cell mandatory and drops the constraint on the other long
  side entirely (each sleeper gets in on their own side).
- **Seats:** a seat's front is its access cell, and a seat whose own group holds no table,
  desk, counter, game table, work surface or control to face must `back` a wall — the
  checker rejects a lone seat facing nothing.
- Cells covered by a piece of the same group drop out of a constraint; a constraint emptied
  that way stays and fails — the group would be blocking its own use.

A room's checker needs each constraint to keep its `need` of cells inside the room, free of
furniture and the open style's filler, and reached from a door. Access cells are
constraints, not space: they may overlap another group's access cells, the clearance gap
between groups and the ring around an open filler — but never furniture, walls or the
filler itself. The composer works the same rule from its own side: a candidate placement
that breaks a constraint is rejected the way an unreachable piece is.

**Reach-in closets** turn the rule around: their pieces' access cells lie outside the room,
and those cells — all on one side — are the closet's door cells. `derive()` writes them into
`doors`, the checker requires at least one door cell for every closet (reach-in and walk-in
alike), and every shelf, store and utility piece in a reach-in backs the wall opposite its
door.

## Groups: `groups/<family>.json`

Furniture groups are the fixed clusters the layouts describe through their `beside:`/`around:`
anchors — a bed with its bedside tables, a table with its chairs — moving as one piece. Each
file holds the family's groups and one recipe per layout, naming the groups it needs.

```json
{
  "groups": [
    {
      "id": "sleep.couple.bedside2",
      "family": "bedroom.master",
      "wall": "back",
      "use": ["south"],
      "pieces": [
        {"role": "sleep.couple", "size": [2, 2], "at": [1, 0], "back": "north"},
        {"role": "bedside", "size": [1, 1], "at": [0, 0]},
        {"role": "bedside", "size": [1, 1], "at": [3, 0]}
      ]
    }
  ],
  "recipes": [
    {
      "layout": "bedroom.master.small.a",
      "family": "bedroom.master",
      "sizeBands": ["small"],
      "groups": [
        {"group": "sleep.couple.bedside2", "kind": "anchor", "count": "couples"},
        {"group": "light.small.single", "kind": "optional"}
      ]
    }
  ]
}
```

- **Groups:** `id` is unique across all files. `wall` is `back` (against a wall), `corner`
  (two walls) or `none` (stands free). `use` lists the sides people stand or sit at. `pieces`
  never overlap and touch edge to edge as one shape. They are placed north-facing: `at` is a
  cell offset from the group's top left, `size` is the placed footprint (a piece turned onto
  the east or west side carries its turned size), and a wall-bound piece backs `north` on
  row 0. A piece may be `optional` or carry a `minWealth`.
- **Access:** a group's usability derives from its pieces' roles (see the Access section);
  a hand group may also carry `"access"` — a list of `{"cells": [[x, y], ...], "need": n,
  "replaces": [piece indexes]}` entries in group coordinates standing in for the derived
  constraints of the pieces `replaces` names. The cells must lie in the ring around the
  group (its bounding box grown by one cell on every side), off its own furniture and off
  the walls its `wall` stands on, and `need` may not top the cell count. Only hand work may
  carry `access` — the group needs `"source": "hand"` — and the converter never writes one.
- **Recipes:** one per layout, with `layout`, `family` and `sizeBands` copied from it. Each
  entry names a `group` with a `kind` — `anchor` (exactly one, the layout's main piece),
  `required`, `optional` or `repeatable` (as many as fit) — plus the source slot's `count`
  and `minWealth` when it had them.
- The files are generated from the layouts by `library-seed/layouts_to_groups.py` and may be
  hand-edited afterwards. `python -m worldgen library groups` checks them; the rules above
  are what it enforces.
- Hand work carries `"source": "hand"` — on a group, a whole recipe, or a single recipe entry —
  and the converter keeps whatever bears it verbatim (a converted group that would take a hand
  group's id is dropped instead), so re-running the seed never sweeps a hand edit away. The
  checker accepts `hand` and no other source.
- `groups/luxury.json` is hand-authored — the converter never writes or deletes it. Its groups
  follow the rules above with every piece carrying a `minWealth` of `wealthy` or `elite`, and
  its `pools` map names each private family's groups with the size bands they suit: at grand
  clearance the composer offers the family's pool as extra optional furniture, each group only
  in the bands its entry lists. Every pool group also carries a `kind` — one or more of
  `seating`, `hearth`, `work`, `decor`, `display`, `books` and `storage` — which the composer's
  grand-room limits count it against (the fireplace seating is both `hearth` and `seating`).
  The checker holds pools to the same account — the groups must exist, the family, bands and
  kind must be known, and every piece must carry the wealth.

## Rooms: `rooms/<family>.json`

Fixed rooms are composed furniture: whole rooms of placed groups — a bed with its
bedside, a chest, a lamp — checked and turned as one shape. There is no wall ring: every
cell is floor, the walls are the room's edges, and a wall-bound piece stands flush against
the edge it backs. Each file holds the family's rooms, one per size band, clearance and
style the composer found a clear layout for.

```json
{
  "id": "bedroom.small.1.tight",
  "family": "bedroom",
  "sizeBand": "small",
  "clearance": "tight",
  "style": "flush",
  "wealth": ["poor", "modest"],
  "size": [6, 3],
  "sleeps": {"singles": 1, "couples": 0},
  "pieces": [
    {"role": "light.small", "size": [1, 1], "at": [0, 0], "group": "light.small.single"},
    {"role": "bedside", "size": [1, 1], "at": [2, 0], "group": "sleep.bedside.storage.small.opt"},
    {"role": "sleep", "size": [1, 2], "at": [3, 0], "back": "north", "group": "sleep.bedside.storage.small.opt"},
    {"role": "seat", "size": [1, 1], "at": [5, 0], "group": "storage.big.seat.opt", "optional": true},
    {"role": "storage.small", "size": [1, 1], "at": [2, 1], "group": "sleep.bedside.storage.small.opt", "optional": true},
    {"role": "storage.big", "size": [1, 2], "at": [5, 1], "back": "east", "group": "storage.big.seat.opt"},
    {"role": "decor.floor", "size": [1, 1], "at": [0, 2], "group": "decor.floor.single.bedroom", "optional": true}
  ],
  "doors": {"north": [1, 4], "south": [1, 2, 3, 4], "west": [1]},
  "stretch": {"x": [0, 1, 2, 3, 4, 5], "y": [3]},
  "outdoor": false,
  "symmetric": false,
  "recipe": "bedroom.small.a",
  "description": "A small bedroom room (6x3) of 4 furniture groups at tight spacing."
}
```

- **Room:** `id` is unique across all files. `clearance` is `tight`, `roomy` or `grand`
  (1, 2 or 3 clear cells kept between groups); `style` is `flush` or `open`. `wealth`
  lists the tiers the room furnishes. `size` is the room in cells and `sizeBand` must fit
  its area. `sleeps` counts the beds, `outdoor` and `symmetric` flag what they name,
  `recipe` names the source recipe and `description` is one sentence.
- **Pieces:** each is a group's piece placed into the room — `role`, `size` and `at`
  cell, `back` on a wall-bound piece (flush against that edge, facing in), `group` naming
  the group it came from, `optional` when the room still works without it. Pieces never
  overlap, and every piece keeps its access constraints satisfied — each needs its `need`
  of cells (from the role's `roleAccess` rule, or the group's hand `access` list) inside
  the room, free of furniture and reached from a door. Lights, decor and optional pieces
  carry no constraints.
- **Facing:** `back` only says which wall a piece stands against. The rest is worked out when
  the room is furnished (`worldgen/facing.py`), so a chair at a table needs none: a seat turns
  its back away from the table, desk or fire in its group, a desk turns its front to its seat,
  and any other piece on a wall backs it. Single seats beside a hearth are moved in front of
  it, with a clear cell between, where that leaves the room's floor connected. A room's north
  is its first row; when it is placed in a world that row is the south one, and the turn
  accounts for it.
- **Doors:** per side, the cell offsets along that wall that can take one — free edge
  cells only, on at least two sides, every door opening into one connected free area.
- **Stretch:** `x` columns and `y` rows where an empty line can be inserted to grow the
  room; each line must sit clear of pieces and leave the room valid once inserted.
- **Open style:** the roomier variant records a `filler` — the clear middle's `at` and
  `size`, at least 2x2.
- The files are composed from the group recipes by `worldgen/room_composer.py` and may be
  hand-edited afterwards. `python -m worldgen library rooms` checks them; the rules above
  are what it enforces. `worldgen.fixed_rooms.rotate` turns a stored room to any side —
  four quarter turns return it unchanged.
- **Hand work:** a room may carry `"source": "hand"` (a person made or re-laid it out),
  `"edited": [...]` (the fields of `wealth`, `description`, `symmetric`, `retired` a person
  set, kept on regeneration) and `"retired": true` (out of use but kept in the file, so its
  id's letter is never reused). Regenerating a family keeps a hand or retired room exactly as
  it stands and drops any generated room equal to it after a turn or mirror; world generation
  and the assembler skip retired rooms (`worldgen.fixed_rooms.active`).
- **Two-sleeper bedrooms:** `bedroom.json` carries the composer's second pass — the same
  recipes composed for `sleeps {"singles": 2}` (two beds, each on its own access cells),
  under the same rules and the same dedupe, their ids continuing the letter sequence. A
  `description` says "for two" only of these rooms; a hand room or an older room that
  happens to sleep two keeps its own description untouched.
- **Outdoor rooms:** a family whose `familySizeBands` spec carries `"outdoor": true` (the
  courtyard, garden and yard families) stands in the open, and its rooms live by their own
  rules: no piece backs a side (there is no wall to pin it to), the style is `flush` alone,
  and the whole edge is the entrance — `doors` lists every free edge cell, and every side
  keeps at least one, so a clear walkway crosses the room between every pair of opposite
  edges. The dead-floor and empty-edge-line rules do not apply (open ground is walked
  wherever it likes), and a seat belongs to the court's centrepiece as it does to a table:
  `decor.feature` counts among the roles a seat faces. Behind `--room-assembler` a
  compound's courtyard is furnished from the courtyard family — a stored room that fits,
  else one composed on the spot — shipped as an unwalled region with the room's pieces as
  objects.
- **The assembler:** one-storey library buildings can be placed from these rooms whole
  (`--room-assembler`, `worldgen/assembler.py`). What helps it place a family: door offsets
  on three or four sides (a room with doors on one side can only end a wing), stretch lines
  for growing into a leftover strip, and a variant one cell up in each axis at the same
  clearance and wealth — without one, a strip beside the room can force the building back
  to the old method. The assembler never gives a family up for want of a stored room: when
  every stored room misses (band, clearance, wealth tier, sleepers or furnishings) it
  composes candidates from the family's recipes on the spot — the same checks as the
  generator — and tries the family's neighbouring band one step larger, then one smaller,
  before falling back. A stored room that fits always comes first, so good coverage of a
  family's bands and sleeper counts is what keeps buildings on the library's own rooms.

## Purposes: `purposes.json`

```json
{
  "*": {"roles": {"seat": ["chair", "stool"], "light.small": ["light"], "decor.floor": ["rug", "plant", "statue", "decor"]}},
  "forge": {
    "roles": {
      "work.primary":   ["forge"],
      "work.secondary": ["anvil", "workbench"],
      "work.tool":      ["rack"],
      "work.material":  ["firewood", "crate"]
    }
  }
}
```

Every purpose in `library.json` gets an entry. Each role binds to categories in order of
preference. `*` holds the defaults a purpose inherits. A purpose must bind every role that its
family's layouts use, directly or through `*`. A binding may also name object ids
(`["hearth.fireplace", "hearth.holo_fire"]`) to pin exact objects: `heat` is any heater (radiator,
brazier, woodstove) while `hearth` is the fireplace people gather around, bound by id so the
outdoor fire pits stay out.

- **Exclusions:** an entry starting with `!` (`"!feed.stall"`) names a category or object id that
  the rest of the list never picks. A threshing barn's `["feed", "!feed.stall"]` takes troughs
  and hay but never a stall: stalls stand only in livestock barns (and stables). A list needs at
  least one entry that is not an exclusion.
- **Whose bindings furnish a room:** the room assembler binds a room's pieces under its
  **family's** purpose (a mill's workshop floor binds its workbench under `workshop`), so a
  purpose's own bindings are ignored there. A purpose that should furnish its rooms itself sets
  `"furnishOwn": true` beside `roles`: a consulting room then takes its examination couch and a
  treatment room its treatment table and trolley, though both are `clinic` rooms. Roles it leaves
  unbound still fall back to `*`, never to the family's purpose, so copy any family bindings it
  still needs.

## Suites: `suites/<band>.json`

```json
{
  "suites": [
    {
      "id": "cottage.family",
      "kinds": ["cottage", "farmhouse", "croft", "house"],
      "bands": ["medieval", "industrial"],
      "sizeClasses": ["small", "medium"],
      "residents": [2, 6],
      "wealth": ["poor", "modest"],
      "rooms": [
        {"name": "Main room", "purpose": "living_room", "share": "large"},
        {"name": "Bedroom",   "purpose": "master_bedroom", "share": "medium"},
        {"name": "Loft",      "purpose": "bedroom", "share": "small"}
      ],
      "connections": [["Main room", "Bedroom"], ["Main room", "Loft"]],
      "entrance": {"room": "Main room"}
    }
  ]
}
```

- **`id`** is `<kind>.<variant>`, unique across all suites.
- **`kinds`**: the P1 building kinds it answers, lower case ("inn", "tavern", "smithy").
- **`sizeClasses`**: the P1 building sizes `hut`, `small`, `medium`, `large`, `hall`. **`residents`**: `[min, max]` sleepers,
  `[0, 0]` for a workplace nobody sleeps in.
- **`rooms`**: one to eight rooms (a one-room hut is fine). `purpose` from `library.json`; `share` is `small`, `medium` or
  `large` (its part of the floor). Beds for the residents must exist: one `master_bedroom` per
  couple the building usually holds, `bedroom` or `dormitory` rooms for the rest.
- **`connections`**: pairs of room names; every room must be reachable from the entrance room.
- **`basement`** (optional): rooms kept below the ground. `rooms` (one to four) follow the
  suite rules (`purpose` from `library.json`, `share` as above); `connections` pairs basement
  room names — the stairs stand in `stairRoom`, a named room of the suite's own `rooms` (the
  entrance room when left out), so basement rooms connect to each other, not to the ground
  floor. The generator builds one
  cellar plane under the building (`"(cellar)"`, `"(basement)"` or `"(sublevel)"` by band)
  linked by a two-way stair portal; `--no-basements` folds the rooms back onto the ground.
- Name rooms the way the setting would ("Taproom", "Galley", "Crew bunks").

## Wings: `wings/<band>.json`

A wing is a rectangular, walled block of one to eight rooms serving one purpose in a larger
building (design 8.1). The rooms, connections and entrance are the suite's shape one level
down; a building recipe places whole wings.

```json
{
  "wings": [
    {
      "id": "sleeping.inn",
      "purpose": "sleeping",
      "kinds": ["inn", "coaching inn", "hostelry", "posting house"],
      "bands": ["medieval", "industrial"],
      "storeys": 2,
      "entry": "east",
      "rooms": [
        {"name": "Landing",          "purpose": "hallway",      "share": "small"},
        {"name": "Guest chamber",    "purpose": "guest_room",   "share": "small"},
        {"name": "Best chamber",     "purpose": "guest_room",   "share": "small"},
        {"name": "Keepers' chamber", "purpose": "master_bedroom", "share": "small"}
      ],
      "connections": [["Landing", "Guest chamber"], ["Landing", "Best chamber"],
                      ["Landing", "Keepers' chamber"]],
      "entrance": {"room": "Landing"},
      "sleeps": "guests",
      "wealth": "building"
    }
  ]
}
```

- **`id`** is `<kind>.<variant>`, unique across all wings. **`kinds`**: the building kinds the
  wing suits, lower case (documentation for now; buildings pick wings by id).
- **`purpose`** is the wing-purpose vocabulary: `entry`, `common_rooms`, `sleeping`,
  `servants`, `kitchen_storage`, `stables`, `barracks`, `ward`, `chapel`, `shop`, `workshop`.
- **`storeys`** 1-6 (the upper floors are partitioned inside the wing's outline);
  **`entry`** the side its entrance faces (a courtyard wing faces in).
- **`rooms`** use `library.json` purposes, exactly like suites; **`connections`** and
  **`entrance`** follow the suite rules (every room reachable from the entrance room).
- **`sleeps`** decides the wing's bed count: `guests` (the settlement's lodging size),
  `residents` (the building's residents), `staff` (those left over) or `none`. A wing that
  sleeps somebody needs a room in a sleep family. Write the full set of guest rooms for an
  inn's sleeping wing; the assembler caps the room count by the settlement's size when it
  expands the wing (rl-06b's lodging cap), so a hamlet's inn simply keeps fewer of them.
- **`wealth`** (design 8.3) is the wing's tier against the building's: an integer offset
  −3 to 1 stepping down the tiers (`elite` → `wealthy` → `modest` → `poor`), a fixed tier
  name, or `"building"` for the building's own. A wing that keeps quiet takes a default
  offset from its purpose — `servants` −2, `barracks` −1, `kitchen_storage` −1, `stables`
  −2 — and the checker reports every default it applies.
- **`minWealth`** / **`maxWealth`** (optional, on a room; report 015) make wealth change
  the wing's programme, not just its materials. A room with `minWealth` is dropped from a
  building below that tier, one with `maxWealth` from a building above it (so a room only
  poor buildings have is `"maxWealth": "poor"`). The tier is the **building's** own wealth,
  not the wing's stepped `wealth` above: an elite castle's barracks is furnished at wealthy
  but still gets its elite rooms. To repeat a room at higher tiers, list extra entries
  with their own names and connections, for example the inn's guest chambers:

  ```json
  {"name": "Guest chamber 2", "purpose": "guest_room", "share": "small", "minWealth": "modest"},
  {"name": "Guest chamber 3", "purpose": "guest_room", "share": "small", "minWealth": "wealthy"},
  {"name": "Guest chamber 4", "purpose": "guest_room", "share": "small", "minWealth": "elite"}
  ```

  The rooms are cut before the wing's floors are split, so extra bedchambers go upstairs
  with the rest. A gated bedchamber never takes the "keeper by the door" place on the
  ground floor. An upper storey is laid inside the ground's outline round a corridor, so it
  seats fewer rooms than the ground: gated bedchambers (the last listed first) stay on the
  ground while a storey above would be asked for as many rooms as the ground holds. The
  modest inn keeps its extra chamber by the landing, the wealthy inn two, the elite three. The checker refuses an unknown tier, a `minWealth` above its room's
  `maxWealth`, and a gated entrance room. It also checks the programme at every tier: one
  to eight rooms, every room reachable from the entrance without the dropped ones, and a
  room to sleep in when the wing sleeps anybody. Built entries are frozen per tier, so
  each tier's entry carries its own rooms.

## Buildings: `buildings/<band>.json`

A building recipe composes wings and outdoor rooms into one walled shape (design 8.2). Its
wings are references: each names a wing recipe and the side of the shape it stands on.

```json
{
  "buildings": [
    {
      "id": "inn.courtyard",
      "kinds": ["inn", "coaching inn", "caravanserai", "hostelry", "wayside inn",
                "posting house", "roadhouse"],
      "bands": ["medieval", "industrial"],
      "shape": "courtyard",
      "wings": [
        {"wing": "inn.front",    "side": "south", "main": "Taproom"},
        {"wing": "stables.yard", "side": "east"},
        {"wing": "sleeping.inn", "side": "west"}
      ],
      "outdoor": [{"name": "Inn yard", "purpose": "courtyard", "between": "all"}],
      "entrance": {"wing": "inn.front"}
    }
  ]
}
```

- **`id`** is `<kind>.<variant>`, unique across all buildings. **`kinds`** answers P1's
  building kind by whole words, the `suite_by_kind` rule: `building_by_kind` matches the
  kind and its last word, and the most specific recipe wins — the matched phrase with the
  most words ("coaching inn" beats "inn"). A kind string may belong to only one recipe per
  band; nothing matches and the building stays a flat suite.
- **`shape`** and its sides:

  | shape | wings and sides |
  |---|---|
  | `block` | one wing, any side |
  | `row` | two or more wings sharing one side (the front) |
  | `l` | two wings on perpendicular sides |
  | `u` | three wings on three sides |
  | `courtyard` | wings on three or four sides, and an outdoor room |
  | `spine` | two or more wings flanking one axis (north/south or east/west) |

- **`wings`**: `wing` is a wing recipe id, and the wing's `bands` must cover the building's;
  `side` defaults to `south`. The same wing recipe may stand twice (a spine's matching
  flanks). `main` optionally names the wing room that is the building's main room (the
  taproom of an inn); it must be a room of that wing.
  A wing of an `l`, `u` or `courtyard` may carry a **`slot`** for a place other than the middle
  of its side: `corner:<nw|ne|sw|se>` (a tower), `edge:<side>:<start|center|end>` (two wings on
  one side) or `inside:<center|north|south|east|west>` (a keep in the yard). Only wings without
  a slot, or with an `edge` one, count towards the shape's sides.
- **`walls`** (optional): what joins the wings. `none` leaves them standing apart. `shared`, for
  an `l` or `u` with one wing on its north or south side, stands the others wall to wall against
  its ends, so the building is one house. `walkable`, for a `courtyard`, closes the ring with
  roofed passages, each with a door onto the yard; **`passage`** is what they are called.
- **`yard`** (optional): `small`, `medium` or `large` clear ground inside, else what the plan asked for.
- **`outdoor`**: unwalled rooms — courtyards, gardens, yards — placed in the space the shape
  leaves: `between: "all"` fills the whole enclosed middle, `"wings"` the inner corner the
  named wings enclose. `purpose` is `courtyard`, `garden` or `yard` (a short list held in the
  checker until the outdoor-room families land in `library.json`).
- **`entrance`** names the wing the way in.
- **`basement`** (optional): rooms kept below the ground, laid out like a wing's — `rooms`
  (one to four, each `name`, `purpose` from `library.json`, `share`), `connections` pairing
  basement room names, and `stairRoom` naming a room of one of the recipe's wings: the wing
  holding that room carries the cellar plane under it, linked by a two-way stair portal
  (`--no-basements` folds the rooms back into that wing). `stairRoom` is optional in the
  data; the kitchen or great-room wing is picked when it is left out.

Nothing consumes these files yet: the assembler and the compound machinery take up wing
recipes in later phases, and until then a building that matches a recipe still lays out as a
flat suite.

## Built buildings: `built/<band>.json`

A built entry is a whole building frozen as data (design 14) — one file per band holding
`{"built": [...]}`; an entry stands in its own band's file, `built/<band>.json`, and an entry
whose `band` names another file is an error (a hand-copied entry in the wrong file would
never be read for its band). The entry carries what a real build has: most rooms are not stored rooms
at all (the assembler composed or stretched them), so a room may hold its record inline;
doors sit inside the storey they open, outward doors included; each wing stands on its own
part of the footprint. Every cell is in the building's own frame (origin top-left,
`footprint` is `[w, h]`, y grows south); the basement has its own frame, placed by `at`. At
world generation a stamp places the entry as it stands, and the assembler becomes an
offline authoring tool.

```json
{
  "id": "inn.courtyard.medieval.modest.village.s7",
  "recipe": "inn.courtyard", "band": "medieval", "wealth": "modest",
  "settlement": "village",
  "seed": 7, "source": "freeze", "shape": "courtyard", "footprint": [30, 14],
  "sleeps": {"singles": 2, "couples": 0},
  "entrance": {"part": "inn gate", "room": "Taproom", "cell": [6, 0]},
  "wings": [
    {"wing": "inn.front", "part": "inn gate", "rect": [0, 0, 22, 7], "storeys": [
      {"rooms": [
        {"name": "Taproom", "use": "taproom", "at": [1, 1],
         "inline": {
           "family": "common_room", "size": [12, 5],
           "doors": {"north": [1, 4, 6], "east": [2, 3], "south": [5, 10],
                     "west": [1, 2, 3]},
           "sleeps": {"singles": 0, "couples": 0},
           "pieces": [
             {"role": "light.small", "size": [1, 1], "at": [1, 1],
              "group": "light.small.single.common_room"}]}},
        {"name": "Kitchen", "room": "kitchen.medium.a.tight.flush", "use": "kitchen",
         "at": [15, 1], "turn": 0, "mirror": false, "wealth": "poor"}
      ],
       "doors": [
        {"a": "Taproom", "b": "Kitchen", "cells": [[13, 3], [14, 3]]},
        {"a": "Kitchen", "b": null, "cells": [[16, 0]]}
      ],
       "stairs": {}}]},
    {"wing": "sleeping.inn", "part": "sleeping", "rect": [0, 7, 8, 7], "storeys": [
      {"rooms": [
        {"name": "Guest chamber", "room": "bedroom.small.b.tight.flush",
         "use": "guest_room", "at": [2, 9], "turn": 0, "mirror": false}],
       "doors": []}]}
  ],
  "outdoor": [{"name": "Inn yard", "room": "courtyard.large.a.roomy.flush",
               "at": [12, 8], "turn": 0}],
  "basement": {
    "entry": "stair", "part": "inn gate", "footprint": [12, 6], "at": [8, 1],
    "rooms": [
      {"name": "Cellar", "room": "cellar.small.a.flush", "use": "cellar",
       "at": [1, 1], "turn": 0, "mirror": false},
      {"name": "Store", "synthetic": true, "at": [7, 1],
       "inline": {"family": "cellar", "size": [3, 4], "doors": {},
                  "sleeps": {"singles": 0, "couples": 0}, "pieces": []}}
    ],
    "doors": [{"a": "Cellar", "b": "Store", "cells": [[5, 2], [6, 2]]}],
    "stairs": {"ground": [11, 3], "cellar": [3, 2]},
    "bulkhead": {"cell": [28, 13], "cellar": [9, 4]}}
}
```

- **A room is a reference or a record — exactly one.** `room` names a fixed room from
  `rooms/<family>.json` (an active one — a retired room is an error); `inline` carries the
  record itself: `family` from the vocabulary, `size` `[w, h]` of 1–40 cells, `doors` (the
  record's own door offsets along each side — every door the storey opens on the room's ring,
  off its corners, stands on one of them: a pair's cell on its own room, an outward door, the
  entrance; the freeze adds the offset of any door the build opened where the stored record
  offered none, such as a compound's door onto its courtyard), `sleeps`, and `pieces` — each with a `role`
  of the vocabulary, a `size`, an `at` on the room's floor and a `group` of the groups
  table. The rest of a
  stored room's fields (`id`, `style`, `wealth`, …) may ride along; the checker reads only
  these. Freezing never freezes the objects: pieces keep their group refs, resolved fresh
  per world, so ten stamped inns still differ in their furniture, materials and wear.
  `use`, `turn` (0–3), `mirror`, `at` and an optional per-room `wealth` override mean what
  they meant in bl-01 — `turn` and `mirror` turn a referenced room alone: an inline record
  is placed as it stands. `"synthetic": true` marks an assembler filler room: it may go
  without a `use` and with no `pieces`; any other room needs both. Names are unique within
  their storey alone — the same name may stand on another wing or storey.
- **`at` is the floor's top-left cell, and the walls stand outside it.** The room's outer
  rect is `[at.x-1, at.y-1, w+2, h+2]`; the ring between floor and outer rect is where
  doors open. Rooms tile a building, so a ring's corner is often the middle of a wall —
  corner cells may be doors.
- **`wings`** covers exactly the recipe's wings (a wing recipe may stand twice — both wings
  under the same id; the part names tell them apart). Each wing carries its `part` — a name
  of its own, unique in the entry — and a `rect` inside the footprint; wing rects do not
  overlap, and every room's outer rect sits inside its wing's rect. A wing has **no more
  storeys than its recipe**, and may have fewer: the height rules cap a wing where it stands
  (a merchant house's living wing is one storey in a village, two in a town), and the entry
  carries what was built. **`stairs`** per storey: the ground storey `up` alone, the top
  `down` alone, a middle both, a one-storey wing neither. A storey holds at least one room.
  A stair's cell stands on a room's floor of its own storey, inside its own wing's rect, on
  no cell a door opens. **A stair's two ends stand on one cell:** each storey's `down` is the
  cell of the storey below's `up` (the assembler lines them up; an entry whose landing stands
  beside the stair it pairs with is an error).
- **Doors live inside the storey they open.** `a` and `b` name rooms of that storey;
  `b: null` is an outward door. A pair opens two cells — the first on `a`'s ring, the
  second on `b`'s, one step apart; an outward door opens one cell. A pair may not repeat
  (an outward door may), and no cell is opened twice. **`entrance`** keys by `part`: the
  wing must be the recipe's entrance wing, `room` a placed ground-storey room of that part,
  and `cell` a cell on the footprint's edge and the room's ring that no door already opens.
- **`shape`** is the recipe's own shape, as the library names it: the stamp reads it to know
  how the parts join.
- **`retired`**, when it stands in an entry, is `true` or `false` — never a string.
- **`outdoor`** rooms are fixed rooms of the outdoor families (courtyard, garden, yard)
  placed in the open space the wings leave, overlapping no wing's rect — neither its rooms
  nor the walls between and around them.
- **`corridors`** carries a spine's walled corridor — the only thing that joins its parts — as
  the layout built it. Each has a `rect` inside the footprint, clear of every wing's rect and of
  every other corridor's; the `wall` its walls are made of; and `doors`, the cells the layout
  opened on it, each a cell of the corridor's **own edge** (its walls stand inside its rect,
  unlike a room's) that no door opens twice. The builder opens its junction with the gate itself.
  An entry of any other shape carries `[]`; a spine recipe's entry needs its corridor.
- **`basement`** holds its own `footprint`, its rooms and doors in its own frame laid out
  like a storey's, placed in the building's frame by `at`. **It honours the foundation**
  (design 8.4): every cell of its footprint, placed by `at`, lies under a wing's rect, a
  corridor or one of the building's own outdoor rooms — never under open ground. It may be
  smaller than the building and need not fill its shape. **`part`** (required) names the
  wing the cellar lies under — the part whose ground room holds its stair. `at` is where the
  cellar's plane lies under the building: the building-frame cell over the basement's own
  `[0, 0]`. The cellar is its own floor in the game, far from the play area; `at` is where
  it would stand, so its stairs can be checked against the ground. `stairs.ground` is a cell
  of the building's frame, `stairs.cellar` of the basement's. A `bulkhead` is a second,
  outside way in — `cell` in the building's frame, clear of every ground-storey wing room,
  and `cellar` in the basement's; it is required with `entry: "bulkhead"` and allowed
  beside `entry: "stair"`.
- **The cellar stairs line up with the ground.** A cellar stair stands right under its
  ground stair: with `entry: "stair"`, `stairs.cellar` is `stairs.ground` less `at`, and
  `stairs.ground` lies inside `part`'s rect. **A bulkhead lands inside the cellar**: its
  cellar end is a cell of its own on a cellar room's floor, right under the hatch when the
  hatch stands over the basement's footprint, and on the floor beside it when the hatch
  stands past it (the stair runs in under the wall — the courtyard inn's delivery hatch).
  `stairs.cellar` stands on a cellar room's floor too. In the example the stair goes down
  at `[11, 3]` and lands at `[3, 2]` (`[11, 3]` less `at` `[8, 1]`); the hatch at
  `[28, 13]` stands past the cellar, so its stair lands on the Store's floor at `[9, 4]`.
  An entry frozen before `part` was carried needs re-freezing.
- **`sleeps`** is required: the sum of every placed sleep-family room's own sleeps, the
  basement's included — the number a stamp advertises to cover residents.
- **`settlement`** is the size of the settlement the entry was built in — `hamlet`,
  `village`, `town` or `city`. The height rules cap a wing by the settlement it stands in
  (under `wings` above), so the same recipe is a different building in a town: an entry is
  built for one settlement and no other, and a stamp can tell which height it was built
  for. A building outside every settlement takes a hamlet's — the height rules cap both
  alike.
- **`id`** is `<recipe>.<band>.<wealth>.<settlement>.<tag>`, unique across all files; `seed`
  is the world seed the entry was frozen from, for reproduction, and `source` is `"freeze"`
  (the offline freeze tool wrote it) or `"hand"` (a person authored or re-laid it). A
  `"retired": true` entry stays in its file but no stamp will use it — the data must still
  check.

`check_built` in `worldgen/library.py` (run by `python -m worldgen library built`, and part
of `library check`) holds the rules: the id scheme, the recipe match, the wing coverage,
parts and rects, room placements and records, rings and doors, the stairs rules (presence,
where a stair stands, and its two ends on one cell), an inline record's door offsets against
the doors placed on its ring, the basement's frame, part, bulkhead and foundation, its stairs
under the ground stairs and its bulkhead landing inside it, the corridor's
rect, wall and doors, the sleeps sum, and the entry's band against its file.
Reachability from the entrance and sealed storeys are left to the build gate (the freeze
builds every entry through the builder and the validator before it stages it).

### How a built entry is stamped (bl-03)

`worldgen/stamp.py`. When a zone expands a library recipe compound (the room assembler on),
the stamp looks for an entry with the same `recipe`, the world's `band`, the gate part's
wealth tier and the zone's settlement size (a building outside every settlement counts as a
hamlet); `retired` entries are skipped. The first one that fits wins: its `sleeps` cover the
compound's residents, its entrance opens on the side the recipe turns the gate to, each of
its wings maps onto a part built from the same wing recipe (in order), and a trial stamp of
every wing and the cellar runs clean. The choice is made once per compound, so the footprint
the zone packs is the entry's own.

The stamped compound stands exactly as the entry froze it: every room's record (a stored
room turned and mirrored as recorded, or the inline record), its door cells, the corridors,
the stair cells of every storey and the cellar's, the courtyard room. The pieces are resolved
again for the world through the assembler's own furnisher, so the objects differ from world
to world. Room names follow the live plan's names where the freeze used the library's own.
When nothing fits, the compound assembles live as before. `world.stamped` and
`world.stamp_misses` record which compounds were stamped from which entry and why the rest
were not, and the build summary prints both once the library holds built entries.
`--no-built` on `generate` or `layout`, `"built": false` in a settings file or the plan, or
unticking "Use built buildings" in the Scenario Editor's New world dialog assembles every
compound live; a generated plan records the choice, so a re-roll keeps it. A stamped build frozen again gives the same entry back; `tests/test_stamp.py`
checks that for each of the seven fixtures.

Before anything is frozen it must build clean: `python -m worldgen library freeze` builds every
recipe from its gate part alone at each wealth tier and seed — one layout and one build per
configuration, twenty seconds or so each — through the builder and the validator, and prints
what passes and why the rest fail. `--recipe`, `--band`, `--wealth` and `--seed` narrow it,
`--settlement` names the sizes of settlement to build in (a village unless asked: the height
rules build the same recipe differently in a town), `--out` keeps the builds, `--verbose`
shows how each wing was assembled and the entry it yielded. It is a gate: the command exits 1
when any configuration failed, an entry was refused or something staged in the folder cannot be
merged, 0 when every one built clean (a configuration without an entry alone is no failure), and
2 when there was nothing to judge.

Every configuration that builds clean carries an entry. `--write DIR` stages those entries in
a folder you name — one file per band, `<band>.json`, each `{"built": [...]}` sorted by id and
written two-space indented with LF line endings on every platform. A file that already stands there is merged, and
an id already staged is refused when its content differs unless `--overwrite` replaces it. What
stands in that file is checked before it is carried along: a file that cannot be read, an entry
that is no object with a string id or is staged twice, and an entry the checker refuses are each
reported, and nothing is written to that band — its file is left as it stands, so a bad entry is
never carried along and never dropped. An entry is staged only after the checker passes it:
an error refuses it and the checker's lines say why, a warning does not — the entry is staged
and its warning printed. A configuration whose part the assembler gave up on — a wing laid out
the old method, its rooms placed without records — yields no entry, and the command names the
part and the room. So does a build the entry cannot carry yet, and nothing of it is frozen: a
part whose cellar is a bulkhead-only cellar (its plane is sized to the part's lot, which may
start elsewhere than the part), and a part the recipe's wings do not name (it has no wing id
to carry).

Nothing in `library/built/` changes until a person copies staged entries in: which entries
graduate from a staging folder into the library is a reviewed step, not the tool's.
