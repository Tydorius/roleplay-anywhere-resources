# 015: Floor-plan review of the room library and the recipe buildings (2026-12-12)

Part 1 covers the 355 rooms; Part 2 (below) covers 44 whole buildings.

# Part 1: rooms

Four Claude review agents read all 355 active rooms in `library/rooms/`. Each room was rendered as an
ASCII sheet (north up; `#` wall, `+` door candidate, letters for pieces) and judged for sense, not
for the rules the mechanical checker already enforces (overlaps, access, free cells). Each
non-fine room gets one of three verdicts:

- **rework:** nonsensical; a person must redo the layout or retire it.
- **fix:** a small data change, such as moving or turning a piece, flipping a `back`, or correcting
  the description or sleeps.
- **nit:** odd but acceptable.

| Group | Rooms | Rework | Fix | Nit | Fine |
|---|---|---|---|---|---|
| bedroom | 82 | 0 | 6 | 19 | 57 |
| bedroom.master, closet, bath, washroom, privy | 105 | 1 | 30 | 13 | 61 |
| barn, dairy, granary, henhouse, pigsty, cellar | 79 | 1 | 15 | 7 | 56 |
| greenhouse, garden, yard, courtyard | 89 | 0 | 27 | 6 | 56 |
| **Total** | **355** | **2** | **78** | **45** | **230** |

Nothing is broadly broken. The two reworks are `bath.medium.b.tight.flush` and
`barn.large.c.tight.flush`. Most fixes trace back to a handful of causes in the composer and the
group recipes, not to individual rooms. Those causes are listed first, because fixing one cause
fixes many rooms at once (but a regeneration changes rooms the frozen fixtures reference; see
below).

## Causes that span many rooms (code or group fixes, not room edits)

1. **The description generator names pieces by role, not by what they are.**
   - Every `decor.floor` piece becomes "a floor rug", even when its group is a tree
     (`plant.tree.*`) or a flower bed (`plant.bed.court`). That puts rugs in gardens, yards and
     all 8 courtyards.
   - Every `animal` piece becomes "a trough", including hive stands, skeps, henhouse nest blocks
     and the pig shelter.
   - A 2x2 muck heap becomes "a waste bucket".
   - Naming pieces from their object group fixes about 25 descriptions.
2. **Optional second fixtures.**
   - The groups `wash.toilet.wash.toilet.opt` and `wash.bath.wash.basin.wash.bath.opt` carry an
     optional second toilet or tub.
   - The recipes `washroom.small.c` and `washroom.medium.b` place a toilet or tub twice.
   - The result is 5 private washrooms with two toilets and 4 rooms with two tubs.
3. **`heat.single.washroom` has no `back`.** The composer stands the heater beside the filler, mid
   floor, in 8 baths and washrooms.
4. **Desk chairs.** In all 21 bedrooms with a desk, the chair sits at the desk's end along the same
   wall, not in front of it (the `desk.seat` group).
5. **`bedroom.master.small.a/b`.**
   - The `bedside.single` piece lands mid-floor or on a far wall, away from the bed (8 rooms).
   - Every piece but the bed is optional, so an elite master bedroom can ship with no wardrobe.
6. **`granary.gene_bank.a`** (every wealthy and elite granary, 7 rooms) puts a `computer` on the
   north wall. This is less bad than the reviewer thought: granaries appear only in the industrial
   and modern wings, where the slot fills with a typewriter or a terminal, and no medieval building
   asks for a granary. A required piece that no object fills would fall the whole building back to
   the old cutter. So keep it out of medieval wings, or make the piece optional. At most a nit
   today.
7. **The courtyard `a` layouts.** The 2x1 benches sit one column off the 2x2 centrepiece (5 rooms);
   `courtyard.large.a.grand.flush` also pushes the group into the south third.

## Questions for Michael

- **Barns have no stalls or pens.** The barn family is machine sheds and haylofts; animals appear
  only as wall troughs. Is that what "barn" should mean?
- **Standing lamps (`light.big`) mid-floor in large bedrooms** were judged fine (a floor
  candelabrum). They're in 8 rooms, listed in the private-rooms section. Should they be wall-bound?
- **Poor and modest greenhouses** can get `computer` and vat-farm `machine` pieces. That's fine
  for sci-fi bands; is it wanted elsewhere?
- **Near-duplicate rooms:** several clearance variants share a footprint and differ only in one
  optional piece. Examples are `bedroom.small.a/b.tight.open` and the garden and yard medium
  layouts, which are all 7x7. Retire the copies?

## Rooms the frozen fixtures reference

These ids are referenced by `tests/fixtures/built/`. Move, resize or retire them only together with
a re-freeze:

`barn.large.a.roomy.flush`, `bedroom.master.medium.e.roomy.flush`,
`bedroom.master.medium.f.roomy.flush`, `bedroom.master.medium.g.tight.flush`,
`bedroom.master.small.d.tight.flush`, `bedroom.small.b.roomy.open`, `bedroom.small.b.tight.flush`,
`bedroom.small.c.tight.flush`, `cellar.medium.a.roomy`, `courtyard.large.a.roomy.flush`,
`greenhouse.large.a.roomy.flush`, `greenhouse.large.d.roomy.flush`,
`greenhouse.medium.b.roomy.flush`.

---

The four reviews follow unchanged. Each has its own summary, a table of every room that isn't
fine (with piece letters and coordinates) and the list of fine ids.

## Bedroom family review

I reviewed 82 bedrooms: **0 rework, 6 fix, 19 nit, 57 fine**. All structural basics hold up. Every `back=` sits against the wall it names, which I checked with a script. No big piece floats mid-room. No bed has its head to open floor or blocks another bed. No foreign furniture turned up, and the sleeps counts match the beds. Two things stand out across the whole family. First, every room has `couples=0`, so there is no double bed anywhere, even in the elite rooms. Second, every room with a desk puts the `desk.seat` chair along the same wall as the desk, at its end, instead of in front of it. That affects 21 rooms. I count it as a family-wide composer nit and haven't listed those rooms one by one (see the note below the table). The problems I list per room fall into three groups. The most common is a coat rack or lamp (`coat`, `light.small`) standing alone in the middle of the floor, often in a room whose description calls for it. Next come descriptions that put a piece "in the open middle" or "in the middle" when it actually stands one tile off a wall. Last, three pairs of small rooms have identical layouts, differing only in whether the optional 1x1 piece is a bedside or a storage piece.

| id | verdict | problem | suggested fix |
|---|---|---|---|
| bedroom.large.c.grand.flush | fix | The description says "a coat rack in the middle of the room", but coat D is at (3,1), two tiles from the NW corner of a 12x12 room. | Change the description to "a coat rack near the northwest corner", or move D to about (5,5). |
| bedroom.large.e.grand.open | fix | The description says "a centrepiece in the open middle", but decor.feature H is at (9,4), one tile off the east wall (x=10), not in the middle. The middle is the filler at (5-6,4-7). | Change the description to "a centrepiece near the east wall", or move H next to the filler, e.g. (4,4). |
| bedroom.large.b.tight.open | fix | The description says "a lamp in the open middle", but light.small G is at (7,2), one tile off the east wall (x=8). The filler is at (4-5,2-4). | Change the description to "a lamp by the east wall", or move G to (3,2) next to the filler. |
| bedroom.large.a.tight.open | fix | The description says "a coat rack in the open middle", but coat F is at (6,2), one tile off the east wall (x=7). | Change the description to "a coat rack by the east wall", or move F to (3,3) next to the filler. |
| bedroom.narrow.a.tight.flush | fix | The description says "A narrow bedroom, bed in the northwest corner", but the room sleeps 2: bed A at (0,0) and bed C at (3,0), with storage.small B between them. It is the only room whose description leaves out "for two". | Change the description to "A narrow bedroom for two, two beds along the north wall with a chest between them." |
| bedroom.narrow.b.tight.flush | fix | The description names only one bed ("bed in the northeast corner"), but there are two: B at (2,0) and D at (5,0), with chest C between them. | Change the description to "two beds along the north wall with a chest between, a lamp in the northwest corner." |
| bedroom.large.a.grand.open | nit | Optional lamp k at (3,5) stands alone in open floor, with no seat, bed or wall next to it. The 15x9 room holds one single bed, so the lamp reads as clutter. | Move k against the west wall (e.g. (0,6)) or next to the lounge set M/N/O. |
| bedroom.large.a.roomy.flush | nit | Optional coat e at (4,3) stands in the exact centre of the room. | Move e next to the west door run at (0,2) or (0,3). |
| bedroom.large.a.roomy.open | nit | Optional coat i at (4,6) stands alone mid-floor. The southern third (y=7-10) holds only lamp K and rug l. | Move i next to a door, e.g. (8,8) on the east wall. |
| bedroom.large.a.tight.flush | nit | Coat E at (3,2) and optional lamp h at (3,4) both stand in the middle column of a tight 7x7 poor room, cluttering its only open floor. | Move E to (0,4) by the west door and drop h or put it against a wall. |
| bedroom.large.b.grand.flush | nit | Lamp D at (4,1) floats a tile off the north wall, not "in the middle of the room" as the description says. Optional table.small h at (3,4) stands alone with no seat; lounge seat K is at (0,5). | Put h at (1,5) next to K, and move D into the middle (5,2) or onto the north wall. |
| bedroom.large.c.roomy.flush | nit | Optional lamp g at (3,5) stands alone in the centre of the room. | Move g against a wall, e.g. next to coat H at (1,8). |
| bedroom.large.c.roomy.open | nit | Coat I at (5,5) stands alone just below the filler. | Move I next to a door on the west wall, e.g. (0,6). |
| bedroom.large.e.grand.flush | nit | Coat F at (5,3) stands alone in the middle of the room. The description intends this, but a coat stand belongs by a door or wall. | Move F next to the east door run at (9,2), or accept it. |
| bedroom.large.e.roomy.flush | nit | Optional lamp g at (4,6) stands alone in the middle of the floor. | Move g next to lounge seat i at (0,7) or onto a wall. |
| bedroom.large.f.grand.open | nit | Lamp G at (4,4) stands alone above the filler. The southern half (y=8-11) is nearly empty, holding only rug l and lamp M with lounge seat N. | Move G next to the bedside at (1,3), or onto the south wall next to M/N. |
| bedroom.large.f.roomy.open | nit | Coat E at (6,3) stands alone just above the filler. The description intends it. | Move E next to a door, e.g. (9,2) or (0,6), or accept it. |
| bedroom.medium.a.tight.flush | nit | Optional coat h at (3,4) stands in the middle of a crowded tight 6x8 room. The description intends it. | Drop h or move it to (4,1) beside the bed. |
| bedroom.medium.f.tight.flush | nit | Coat F at (2,4) stands in the centre column of a tight 5x8 poor room that already holds 8 groups (it even has a stove and an armchair). | Move F to the west door run (0,1), or make it optional. |
| bedroom.large.c.grand.open | nit | Near-duplicate of bedroom.large.b.grand.open: same 5x10 shape, same wealth and sleeps, same layout of the bed, west wardrobe, filler, east armchair plus lamp, and a centrepiece in the south. | Retire one, or vary it, e.g. put the bed on the west side. |
| bedroom.small.b.tight.open | nit | Same grid as bedroom.small.a.tight.open. The only difference is that the optional 1x1 pieces a and d are bedsides instead of storage.small. | Retire one, or keep it only if the bedside/storage split matters to the assembler. |
| bedroom.small.e.tight.flush | nit | Same grid as bedroom.small.d.tight.flush, apart from optional b being a bedside instead of storage.small. | Same as above. |
| bedroom.small.i.tight.open | nit | Same grid as bedroom.small.h.tight.open, apart from piece a being an optional bedside instead of a mandatory storage.small. | Same as above. |
| bedroom.small.g.tight.open | nit | The description says "a wardrobe in the southwest corner", but wardrobe B is at (0,1)-(0,2) on the west wall. The SW corner (0,3) holds optional storage.small c. | Change the description to "a wardrobe against the west wall". |
| bedroom.tiny.a.roomy.flush | nit | This 2x2 room is labelled `roomy` but is smaller than the `tight` 2x3 rooms tiny.b and tiny.e. Its 2 free cells are not roomy. | Relabel it `tight`, or retire it in favour of bedroom.tiny.b.tight.flush, which has the same layout one row longer. |

**Desk-chair note (not counted above):** In all 21 rooms with `desk.seat`, the seat sits at the desk's end along the same wall instead of in front of it. The rooms are large.a.grand.flush, large.a.grand.open, large.a.roomy.flush, large.a.roomy.open, large.a.tight.flush, large.a.tight.open, large.b.roomy.flush, large.b.tight.open, large.c.grand.flush, large.c.roomy.flush, large.c.roomy.open, large.d.grand.flush, large.d.roomy.open, large.e.grand.flush, large.e.grand.open, large.e.roomy.flush, large.f.roomy.open, medium.a.tight.flush, medium.b.tight.open, medium.d.tight.flush and medium.f.tight.flush. For example, in large.a.grand.flush seat I is at (8,5) north of desk J at (8,6)-(8,7), so it faces the desk's narrow end. A designer would put the seat at (7,6). This belongs in the composer's desk.seat group, not in the individual rooms.

**Also worth a decision:** The bedroom family has no `sleep.couple` room at all, not even an elite one. The smallest wealthy/elite rooms (small.a/b.tight.open, small.b.roomy.open, small.h/i.tight.open) hold only a bed, plus an optional bedside or chest, and rely on the filler for everything else.

### Fine

bedroom.large.a.grand.flush, bedroom.large.b.grand.open, bedroom.large.b.roomy.flush, bedroom.large.b.roomy.open, bedroom.large.d.grand.flush, bedroom.large.d.grand.open, bedroom.large.d.roomy.flush, bedroom.large.d.roomy.open, bedroom.large.e.roomy.open, bedroom.large.f.grand.flush, bedroom.large.g.grand.flush, bedroom.large.g.roomy.open, bedroom.large.h.grand.flush, bedroom.large.h.roomy.open, bedroom.large.i.roomy.open, bedroom.medium.a.roomy.flush, bedroom.medium.a.roomy.open, bedroom.medium.a.tight.open, bedroom.medium.b.roomy.flush, bedroom.medium.b.roomy.open, bedroom.medium.b.tight.flush, bedroom.medium.b.tight.open, bedroom.medium.c.roomy.flush, bedroom.medium.c.roomy.open, bedroom.medium.c.tight.flush, bedroom.medium.c.tight.open, bedroom.medium.d.grand.flush, bedroom.medium.d.roomy.flush, bedroom.medium.d.tight.flush, bedroom.medium.d.tight.open, bedroom.medium.e.grand.flush, bedroom.medium.e.roomy.flush, bedroom.medium.e.roomy.open, bedroom.medium.e.tight.flush, bedroom.medium.e.tight.open, bedroom.medium.f.grand.flush, bedroom.medium.f.roomy.flush, bedroom.medium.f.roomy.open, bedroom.medium.f.tight.open, bedroom.medium.g.grand.flush, bedroom.medium.g.roomy.flush, bedroom.medium.g.roomy.open, bedroom.medium.g.tight.flush, bedroom.medium.h.roomy.flush, bedroom.medium.i.roomy.flush, bedroom.medium.j.roomy.flush, bedroom.small.a.tight.flush, bedroom.small.a.tight.open, bedroom.small.b.roomy.open, bedroom.small.b.tight.flush, bedroom.small.c.tight.flush, bedroom.small.d.tight.flush, bedroom.small.h.tight.open, bedroom.tiny.a.tight.flush, bedroom.tiny.b.tight.flush, bedroom.tiny.c.tight.flush, bedroom.tiny.e.tight.flush

## Private rooms review: bedroom.master, closet, bath, washroom, privy

### Summary

I reviewed 105 rooms: 40 bedroom.master, 12 closet, 15 bath, 32 washroom and 6 privy. **1 rework, 30 fix, 13 nit, 61 fine.** Four patterns account for most of the findings:

- **Duplicated fixtures.** Five washrooms have two toilets. Four washrooms or baths have two bathtubs. Bath recipe `bath.large.a` can produce up to 2 tubs and 3 washbasins in one room. The causes are the optional-second-piece groups `wash.toilet.wash.toilet.opt` and `wash.bath.wash.basin.wash.bath.opt`, and recipes that place `wash.toilet.single` or `wash.bath.single` twice (`washroom.small.c`, `washroom.medium.b`).
- **Heaters standing in the middle of the floor.** `heat.single.washroom` has no `back`, and the composer often stands it next to the open filler.
- **Stray bedside tables.** The `bedside.single` piece in the `bedroom.master.small.a` and `small.b` recipes lands mid-floor or on a far wall, nowhere near the bed. In those same rooms, every piece except the bed is optional, so an elite master bedroom can ship with no wardrobe.
- **Wrong descriptions in the washbasin-plus-toilet group.** The description puts "washbasin in the X corner" where the toilet actually is, and it never mentions the toilet.

The standing lamps (`light.big`) in the middle of large bedrooms were left as fine, since a floor candelabrum is plausible there. Those rooms are large.b.tight.flush, large.c.tight.flush, large.c.tight.open, large.d.tight.open, large.f.roomy.flush, large.g.roomy.flush, large.h.roomy.open and large.i.grand.flush. Change that ruling if the lamp is meant to be wall-bound.

### Rooms that are not fine

| id | verdict | problem | suggested fix |
|---|---|---|---|
| bath.medium.b.tight.flush | **rework** | A poor/modest 5x5 bath with up to 2 tubs (b 1x2 at (2,0), D 1x2 at (4,0)) and 2 washbasins (A (0,0), C (3,0)) packed onto the north wall. F, a chest, stands mid-floor at (2,3). The description says the chest is "in the middle of the room". | Redo the layout or retire it: one basin and one tub, chest against a wall. Recipe `bath.large.a` is not suitable for a tight poor room. |
| bath.medium.b.tight.open | fix | Up to 2 tubs (a (1,0), C (3,0)) and 3 basins (B (2,0), D (0,3), F (0,5)) in a 5x8 room. The description repeats "a washbasin against the west wall" twice. | Drop optional tub a and basin F, then fix the description. Better still, remove the optional second tub from group `wash.bath.wash.basin.wash.bath.opt` (this applies to every `bath.large.a` room). |
| bath.medium.c.roomy.flush | fix | Two tubs, b (3,0) and D (5,0), with basin C between them, in a room tiered poor/modest/wealthy. A second basin G sits at (4,4). | Drop optional tub b, or limit this room to wealthy and above. |
| bath.large.b.grand.flush | fix | Two tubs, b (4,0) and D (6,0), with basin C (5,0) squeezed between them. A second basin J sits at (6,4). | Drop optional tub b. |
| bath.large.a.roomy.open | fix | D, the heater (`heat`), stands alone at (8,2) one cell off the east wall, with (9,2) empty behind it. The description even says "stove in the open middle". | Move D to (9,2), against the east wall, and update the description. |
| bath.medium.a.roomy.open | fix | D, the heater, stands alone at (3,5) with (4,5) empty behind it. The description says "stove in the open middle". | Move D to (4,5) against the east wall, or to the south wall, and update the description. |
| washroom.large.a.tight.open | fix | Two bathtubs in a 7x7 washroom: C 1x2 at (6,0) and F 2x1 at (5,3), both on the east wall. The description lists both. | Remove F and update the description. |
| washroom.large.c.roomy.flush | fix | Two bathtubs facing each other: B (3,0) on the north wall and G (3,4) on the south wall. The room is tiered poor/modest/wealthy. The description lists "a bathtub ... and a bathtub opposite". | Remove G and update the description. |
| washroom.large.b.roomy.open | fix | Two toilets side by side, a (3,0) and B (4,0), in a private washroom. G, the coat rack, stands alone mid-floor at (3,7). | Remove optional toilet a. Move G to a wall, for example (5,7). |
| washroom.medium.b.tight.flush | fix | Two toilets side by side in a poor 6x5 washroom: a (0,0) and B (1,0). | Remove optional toilet a. The group `wash.toilet.wash.toilet.opt` should lose its optional second toilet. |
| washroom.medium.b.tight.open | fix | Two toilets side by side: a (1,0) and B (2,0). | Remove optional toilet a. |
| washroom.medium.d.roomy.open | fix | Two toilets, A (3,0) on the north wall and C (6,1) on the east wall, in a 7x6 washroom. The description lists "a privy ... a privy". | Remove C and update the description. Recipe `washroom.small.c` places a toilet twice here. |
| washroom.medium.f.roomy.flush | fix | Two toilets on the east wall, B (3,0) and D (3,3), in a 4x8 washroom. The description lists both. | Remove D and update the description. |
| washroom.large.b.grand.flush | fix | F, a chest (`storage.small`), stands at (4,3) and I, a heater, at (4,6), both in the middle of an 8x10 room. The north half is a near-copy of washroom.large.f.roomy.flush. | Move F and I to walls, for example F to (0,3)-ish and I to the south or west wall. |
| washroom.large.f.roomy.flush | fix | The same layout as large.b.grand.flush: chest F at (4,3) and heater I at (4,6) stand alone mid-floor. | Move F and I to walls. |
| washroom.large.g.roomy.open | fix | G, a heater, stands alone at (4,6) just below the filler. F, a chest, sits at (1,6) one cell off the west wall. | Put G against a wall, for example (7,7). Move F to (0,6). |
| washroom.large.c.roomy.open | fix | E, a heater at (4,3), and d, its fuel at (3,3), stand in the middle beside the filler. | Move E and d to the west wall, below bench c, or to the south wall. |
| washroom.large.a.grand.open | fix | J, a heater, stands alone at (7,4) beside the filler. L, a lux chest, stands mid-floor at (4,7). | Move J to a wall, for example the east wall near the display, and move L to the south wall. |
| washroom.medium.c.tight.open | fix | G, a heater, stands alone at (3,4) below the filler. | Move G to (3,5) against the south wall. |
| washroom.small.b.tight.flush | fix | The description says "washbasin in the northeast corner", but basin A is at (1,0). Toilet B holds the NE corner at (2,0). | Correct the description and mention the toilet. |
| privy.small.a.tight.flush | fix | The description says "washbasin in the northeast corner", but basin B is at (2,0). Toilet C holds the NE corner at (3,0). The description never mentions the toilet. | Change it to "privy in the northeast corner, washbasin beside it". |
| privy.small.c.roomy.flush | fix | The description says "washbasin in the northeast corner", but basin A is at (1,0), mid-wall. Toilet B is in the NE corner at (2,0). | Correct the description and mention the toilet. |
| bedroom.master.large.f.grand.open | fix | g is a `bedside.single` standing alone mid-floor at (4,4), not beside the bed. d, a chest, stands mid-floor at (8,1). The only wardrobe, f, is optional, so this elite room can ship without one, even though the description promises it. | Drop g. Put d against a wall. Make f mandatory. |
| bedroom.master.large.g.grand.open | fix | d is a `bedside.single` at (7,0), alone on the north wall, 3 cells from the bed set (its bedside C is at (4,0)). The wardrobe h is optional, so this elite room can have no wardrobe. | Drop d. Make h mandatory. |
| bedroom.master.large.l.roomy.open | fix | f is a `bedside.single` mid-floor at (4,4). It is drawn as 'f', so it reads as filler. Every piece except the bed is optional, which is far too bare for a wealthy or elite room. | Drop f. Make the wardrobe e mandatory. |
| bedroom.master.large.m.grand.flush | fix | g is a `bedside.single` at (6,4) on the south wall, across the room from the bed. The wardrobe f is optional, even though the description names it. | Drop g. Make f mandatory. |
| bedroom.master.large.n.grand.flush | fix | f is a `bedside.single` mid-floor at (3,4). The only wardrobe, g, is optional, even though the description names it. | Drop f. Make g mandatory. |
| bedroom.master.medium.d.roomy.open | fix | d is a `bedside.single` alone in the NE corner at (7,0), 3 cells from the bed set (C at (4,0)). | Drop d. |
| bedroom.master.medium.f.roomy.flush | fix | g is a `bedside.single` on the south wall at (3,4), opposite the bed. | Drop g, or replace it with a chest. |
| bedroom.master.medium.g.roomy.flush | fix | e is a `bedside.single` in the SW corner at (0,4), away from the bed. | Drop e. |
| bedroom.master.large.h.grand.flush | fix | The description says "an armchair in the middle of the room", but there is none. The lounge set E (1,3), F (1,4) and I (1,5) stands one cell off the west wall, leaving a dead strip at x=0. | Shift E, F and I to x=0. Correct the description. |
| bedroom.master.large.l.grand.flush | nit | The lounge set E (6,3), G (6,4) and J (6,5) stands one cell off the east wall, leaving a dead strip at x=7. | Shift the set to x=7. |
| bedroom.master.large.h.roomy.open | nit | The description says "coat rack in the open middle", but g is at (1,4), next to the west wall. | Change the description to "by the west wall", or move g to (0,4). |
| bedroom.master.large.k.roomy.open | nit | The description says "coat rack in the open middle", but g is at (1,5), next to the west wall. | Same fix as large.h.roomy.open. |
| bedroom.master.large.g.roomy.open | nit | H, a chest (`storage.small`), stands alone mid-floor at (4,4). | Move H to a wall. |
| bedroom.master.small.d.tight.flush | nit | The description says "wardrobe in the southwest corner", but wardrobe D is mid-wall on the west at (0,1)-(0,2). The SW corner holds the optional seat e. | Change the description to "against the west wall". |
| bath.small.b.roomy.flush | nit | The description says "bathtub in the northwest corner", but basin A holds that corner. Tub B is at (1,0). | Correct the description. |
| washroom.medium.c.grand.flush | nit | F, the waste bucket, stands alone mid-floor at (3,3). The description admits it. | Move F to a wall. |
| washroom.medium.c.roomy.open | nit | C, the waste bucket, stands alone at (3,1), one cell off the north wall. | Move C to (3,0). |
| washroom.large.f.grand.open | nit | G, the waste bucket, stands alone mid-floor at (3,4). | Move G to (3,5) against the south wall. |
| washroom.medium.c.tight.flush | nit | Two long benches, d 1x2 at (3,2) and E 1x2 at (0,4), crowd a 4-wide poor washroom. d sits right opposite the tub C. | Drop optional bench d. |
| closet.reach.b.roomy.flush | nit | A 2x1 reach-in with one shelf at (0,0). Cell (1,0) is an empty, dead cubby that the only door cell (x=0) does not reach. | Fill (1,0) with a second shelf and add a door cell, or make the closet 1x1. |
| closet.reach.d.roomy.flush | nit | A 2x1 reach-in with its utility stand at (1,0). Cell (0,0) is an empty, dead cubby. | Same fix as reach.b.roomy.flush. |
| closet.reach.f.tight.flush | nit | The optional shelf b at (1,0) has no door cell in front of it. The only door candidate is at x=0, and optional pieces carry no access constraints. | Add a door candidate at x=1. |

### Judged fine

bedroom.master.large.b.tight.flush, bedroom.master.large.b.tight.open, bedroom.master.large.c.tight.flush, bedroom.master.large.c.tight.open, bedroom.master.large.d.grand.open, bedroom.master.large.d.tight.open, bedroom.master.large.e.grand.open, bedroom.master.large.e.roomy.flush, bedroom.master.large.f.roomy.flush, bedroom.master.large.f.roomy.open, bedroom.master.large.g.grand.flush, bedroom.master.large.g.roomy.flush, bedroom.master.large.h.roomy.flush, bedroom.master.large.i.grand.flush, bedroom.master.large.i.roomy.flush, bedroom.master.large.i.roomy.open, bedroom.master.large.j.grand.flush, bedroom.master.large.j.roomy.open, bedroom.master.large.k.grand.flush, bedroom.master.medium.e.roomy.flush, bedroom.master.medium.e.tight.flush, bedroom.master.medium.e.tight.open, bedroom.master.medium.f.tight.flush, bedroom.master.medium.g.tight.flush, bedroom.master.small.b.tight.flush, bedroom.master.small.e.tight.flush, closet.reach.b.tight.flush, closet.reach.d.tight.flush, closet.reach.e.tight.flush, closet.walkin.a.roomy.flush, closet.walkin.a.tight.flush, closet.walkin.b.roomy.flush, closet.walkin.b.tight.flush, closet.walkin.c.tight.flush, closet.walkin.d.tight.flush, bath.large.a.grand.open, bath.medium.b.grand.flush, bath.medium.c.tight.open, bath.medium.d.roomy.flush, bath.small.a.roomy.open, bath.small.a.tight.open, bath.small.c.tight.flush, bath.small.d.tight.flush, washroom.large.b.roomy.flush, washroom.medium.a.grand.flush, washroom.medium.b.roomy.flush, washroom.medium.b.roomy.open, washroom.medium.e.roomy.flush, washroom.medium.f.tight.flush, washroom.medium.g.roomy.open, washroom.medium.h.tight.open, washroom.medium.i.tight.open, washroom.small.a.roomy.flush, washroom.small.a.tight.open, washroom.small.f.tight.flush, washroom.small.g.tight.flush, washroom.small.h.tight.flush, privy.small.b.roomy.flush, privy.small.b.tight.flush, privy.stall.a.tight.flush, privy.stall.b.tight.flush

## Room review: barn, dairy, granary, henhouse, pigsty, cellar

I reviewed 79 rooms: 32 barns, 8 dairies, 9 granaries, 7 henhouses, 2 pigsties and 21 cellars. **1 rework, 15 fix, 7 nit, 56 fine.** Henhouses, the dairies' layouts and the hand-made cellars mostly hold up. The patterns I saw most:
(1) **Wealthy granaries.** Every wealthy or elite granary (7 of the 9) uses recipe `granary.gene_bank.a`, so it always has a `computer` on the north wall. The descriptions never mention it, and nothing ties the recipe to a modern setting. A wealthy granary in a pre-modern world therefore always gets a computer terminal.
(2) **Barn pieces one cell off the wall.** In barns, big pieces often stand one cell off a wall, usually because that whole wall is door candidates. In a few rooms the optional half of a machine pair sits on the wall side, so the required machine floats when the optional piece is dropped.
(3) **Descriptions that don't match the layout.** Some descriptions claim things the grid doesn't have ("two deep", "double-banked", "racked between", "against the east wall"). The description template also calls every `animal` piece a "trough", including the 2x2 nest blocks in henhouses and the pig shelter, and calls a 2x2 muck heap a "waste bucket".
Family-level note: no barn has stalls or pens. The barn family is all machine sheds and haylofts, and animals appear only as wall troughs. That is consistent, but it may not be what "barn" should mean.

| id | verdict | problem | suggested fix |
|---|---|---|---|
| barn.large.c.tight.flush | rework | The whole west wall is door candidates, so almost nothing sits on it. Hay K (2x3 at 1,5) floats mid-room. The sack cluster F/G/I (1..3, 2..3) floats. Machine L (2x4 at 4,5) is held off the east wall by optional m (6,6), so L floats when m is dropped. Fourteen pieces are scattered in a 7x10 poor barn with no clear aisle. The description repeats "machine against the east wall" twice. | Re-lay it: give up some west door candidates, put K/N/F/G/I against the west wall, put L on the east wall with m on its inner side, and leave a clear north–south aisle. Or retire the room. |
| barn.large.a.grand.flush | fix | Hay D (1x2 at 5,3) hangs below B, one cell off the east wall, and leaves a 1-wide slot at x=6 in front of the east door candidates at y=3–4. Its mirror, C, is flush on the west wall. | Move D to (6,3), or drop those two east door candidates. |
| barn.large.a.tight.flush | fix | Hay E (3x2 at 1,6) plus F (2x1 at 4,7) float mid-room, one cell off the west wall and one off the south wall. A (2x1 at 1,0) is also off the corner. The description says a hay stack is "against the east wall", but none is (B is the NE corner). | Move E/F down onto the south wall (E at 1,7, F at 4,8) and correct the description. |
| barn.large.b.roomy.open | fix | Machine C (2x4 at 1,2) is one cell off the west wall, and optional e (1x2 at 0,3) fills the gap on the wall side, so C floats when e is dropped. The sack pile G (2x2 at 10,4) plus J/K (10..11, 6) sits mid-floor one row above the south wall. | Swap C and e: C goes to x=0, e to x=2. Push G/J/K down to y=6..7, or onto the east wall. |
| dairy.medium.a.tight.flush | fix | The description says "a shelf in the northeast corner". Shelving K (1x2 at 7,2) is in the SE corner; the NE corner has cold store E. | Correct the description ("a shelf in the southeast corner"). |
| granary.medium.a.grand.flush | fix | Computer B (4,0), from the gene_bank recipe, is in a granary with no setting gate, and the description omits it. The description also calls the full south row C/D/E "a sack in the southwest corner". | Make the computer optional or setting-gated (or move gene_bank to its own family), and name it in the description. |
| granary.medium.a.grand.open | fix | Same computer problem: B at (5,0). | Same as above. |
| granary.medium.a.roomy.flush | fix | Same computer problem: B at (4,0). | Same as above. |
| granary.medium.a.roomy.open | fix | Same computer problem: B at (4,0). This room is also effectively identical to granary.medium.a.grand.open: same 7x6 size, same pieces, filler and south row, and only A shifts one cell (2,0 vs 3,0). | Same computer fix. Then make the two rooms differ, or retire one. |
| granary.medium.b.tight.flush | fix | Same computer problem: C at (4,0). | Same as above. |
| granary.small.a.roomy.flush | fix | Same computer problem: B at (4,0). | Same as above. |
| granary.small.b.tight.flush | fix | Same computer problem: D at (6,0). | Same as above. |
| pigsty.tiny.a.tight.flush | fix | Waste B (2x2 at 0,2) takes the entire south half of an 8-cell sty. That leaves a single 2-cell floor row for the pig and the door. The description calls the piece a "waste bucket". | Shrink the waste to 1x1 or 2x1, or retire the tiny band. Fix the wording. |
| cellar.medium.a.roomy | fix | The description says "casks two deep along the south", but C/D (0..3, 4) are a single row. | Correct the description, or add a second row of casks. |
| cellar.medium.a.grand | fix | The description says "casks racked between" the north and south shelving. In the layout, casks C/D/E sit on the south wall beside shelf F (6,5), and the middle is empty. | Correct the description ("casks and a short shelf along the south"). |
| cellar.medium.b.tight | fix | Sacks B (1,2) and C (3,2) stand alone mid-floor in a tight 5x5 cellar, cutting up the only usable middle. The description says the casks are "double-banked", but D/E are a single row. | Move B/C beside the casks or onto a side wall (for example, next to A at 4,0). Correct "double-banked". |
| barn.large.b.tight.flush | nit | Hay D (3x2 at 2,4) sticks out into the middle from F on the east wall. It is still reachable, but it is a hay block in mid-floor. | Optionally pull D to the east, against F. |
| barn.large.c.grand.flush | nit | Troughs A/C (0, 0..2) sit at the far north end. The hay (J 6,12; L 5..6,14..16) is 12–16 rows away in a 17-long barn, even though the group is `animal.storage.hay`. | Optionally move the troughs nearer the hay or the bulk store. |
| barn.large.d.roomy.flush | nit | Machines B/C (3..8, 1..3) form an island in the exact middle of a 10x5 room, with their backs to nothing. The description says this is intended. | Acceptable as a walk-around machine shed. |
| barn.small.b.tight.flush | nit | The description says "a work tool opposite", but tools A/B/C are on the north wall, which is not opposite any named piece. | Reword the description: "work tools along the north wall". |
| barn.small.c.tight.flush | nit | Hay D (1x2 at 5,3) hangs below B, one cell off the east wall, in front of the east door candidates. This is the same pattern as barn.large.a.grand.flush, but milder. | Optionally move D to (6,3). |
| pigsty.small.a.tight.flush | nit | The description calls B (shelter, `hut.shelter`) "a trough in the northeast corner" and the 2x2 muck heap C "a waste bucket". | Correct the description vocabulary. |
| cellar.medium.b.roomy | nit | A single sack C (2,3) sits dead-centre in the 5x7 room. The description says this is deliberate, but it reads like a stray piece. | Optionally move it next to F (4,6). |

**Fine:** barn.large.a.grand.open, barn.large.a.roomy.flush, barn.large.a.roomy.open, barn.large.b.grand.flush, barn.large.b.grand.open, barn.large.b.roomy.flush, barn.large.c.roomy.flush, barn.large.c.roomy.open, barn.large.d.grand.flush, barn.small.a.grand.flush, barn.small.a.grand.open, barn.small.a.roomy.flush, barn.small.a.roomy.open, barn.small.a.tight.flush, barn.small.a.tight.open, barn.small.b.grand.flush, barn.small.b.grand.open, barn.small.b.roomy.flush, barn.small.b.roomy.open, barn.small.b.tight.open, barn.small.c.roomy.flush, barn.small.d.tight.flush, barn.small.e.tight.flush, dairy.medium.a.grand.flush, dairy.medium.b.roomy.flush, dairy.medium.b.tight.flush, dairy.medium.d.tight.flush, dairy.small.a.roomy.flush, dairy.small.a.tight.flush, dairy.small.b.tight.flush, granary.medium.a.tight.flush, granary.small.a.tight.flush, henhouse.large.a.roomy.flush, henhouse.large.a.tight.flush, henhouse.large.a.tight.open, henhouse.small.a.grand.flush, henhouse.small.a.roomy.flush, henhouse.small.a.tight.flush, henhouse.tiny.a.tight.flush, cellar.small.a.tight, cellar.small.a.roomy, cellar.small.a.grand, cellar.medium.a.tight, cellar.small.b.tight, cellar.small.b.roomy, cellar.small.c.roomy, cellar.small.b.grand, cellar.small.d.tight, cellar.small.d.roomy, cellar.small.d.grand, cellar.small.e.tight, cellar.small.e.roomy, cellar.small.e.grand, cellar.small.f.tight, cellar.small.f.roomy, cellar.small.f.grand

## Room review: greenhouse, garden, yard, courtyard

I reviewed 89 rooms: 57 greenhouses, 10 gardens, 14 yards and 8 courtyards. 56 are fine, 27 need a **fix**, 6 are **nit** and none needs a **rework**. Nothing is badly wrong: no beds or wardrobes outdoors, no solid blocks of beds that can't be tended, no openings blocked by furniture, and every `back=` matches the edge its piece is on.

The most common problem is in the description text. The describer turns every `decor.floor` piece into "a floor rug", even when its group is `plant.tree.*` or `plant.bed.court`. That gives 18 outdoor rooms rugs that are really trees or flower beds (7 gardens, 3 yards, all 8 courtyards). The apiary yards call their skeps and hive stands "troughs" because they have role `animal`. One change to the generator, naming pieces by object group and not by role, fixes all 21 of these rooms.

The second pattern is in courtyards. In the 5 `courtyard.large/medium.a` layouts the benches (2x1) sit one column west of the 2x2 centrepiece, so each bench only half faces it.

The third pattern is in greenhouses: a storage chest, utility stand, wash basin or work tool left standing loose in the middle of the floor and not on an edge or at the work end. Large greenhouses in the "grand" clearance also tend to be sparse, with 2 or 3 beds spread across a big floor. Smaller things I noticed but did not list room by room:
- Tight and roomy variants of "large" greenhouses (7x7 to 7x10) are still described as "spacious".
- Several clearance variants have exactly the same footprint (garden.medium.a roomy/tight are both 7x7; yard.medium.a and yard.medium.b are 7x7 in all three clearances), so the clearance tier changes nothing about their size.
- Outdoor descriptions say "wall" and "room" where they mean edge and space.
- Poor and modest greenhouses can get `computer` pieces and vat-farm machines. Whether that fits depends on the setting, so I left it as a question.

| id | verdict | problem | suggested fix |
|---|---|---|---|
| greenhouse.large.a.grand.open | fix | Storage chest G (1x1 at (9,5)) stands in the middle of the floor, inside the y=5 bed row. Beds I (0,9), J (5,10), k (10,10) and L (0,13) below that row are staggered, not in rows. | Move G to an edge (e.g. (13,7)). Optionally line up I/J/k on one row. |
| greenhouse.large.b.grand.open | fix | Wash basin G (3,5) and utility F (16,4) stand alone mid-floor. Beds c (1,1) and D (6,1) are one cell off the north edge while a (12,0) is on it, so the "north row" is ragged. | Move G and F to edges (e.g. G to (0,5), F to (18,4) region). Put c and D on y=0. |
| greenhouse.large.b.roomy.open | fix | Utility F (6,4) stands alone at the head of the filler block. Storage B (6,1) is one cell off the north wall. | Move F to the east edge (9,6). Move B to (6,0). |
| greenhouse.large.d.roomy.open | fix | Wash basin H (3,7) stands alone in the middle of the room, just south of the filler. All required beds are in the north half; y=8-12 has only optional pieces. | Move H to an edge (e.g. (6,7)). Move one bed into the south half. |
| greenhouse.large.f.grand.open | fix | Work tool D (2,8) stands alone mid-floor, and the description advertises "a work tool in the open middle". Only 2 required beds (B, C) in a 7x14 greenhouse. The south third holds only optional f and g. | Move D to the west edge (0,8) and update the description. Add a bed row in the south third. |
| greenhouse.large.i.grand.flush | fix | Storage chest F (5,4) sits at the dead centre of a 9x9 greenhouse. The only plants are three 1x1 pots (A, E, G) on the west edge plus optional h, so the east half is bare. | Move F to an edge (e.g. (8,4)). Add a column of beds at x=4 or along the east edge. |
| greenhouse.large.a.grand.flush | nit | Ten small beds in an 11x18 room with no consistent orientation (B 2x1, F 1x2, H 1x2, I 2x1 ...). They form loose columns at x≈4 and x≈9, not clean rows. | Make every bed in a column the same orientation. |
| greenhouse.large.b.tight.open | nit | 1x1 beds B (5,0), c (1,2) and G (1,5) are scattered between larger beds. | Acceptable at tight size. Could group c and G with H. |
| greenhouse.large.f.grand.flush | nit | Storage C (4,1) is one cell off the north wall, standing loose. | Move to (4,0). |
| greenhouse.large.g.grand.flush | nit | Only 2 required beds (D, F) plus optional c in a 10x9 grand greenhouse. Mostly empty floor. | Add a second row of beds. |
| greenhouse.large.h.grand.flush | nit | Only one required bed (B 2x2) in a 10x6 greenhouse. The rest are optional 1x1 pots. | Add a bed along the south edge. |
| greenhouse.medium.a.roomy.flush | nit | Storage chest C (1,3) is one cell off the west wall. The description calls it "a chest in the middle of the room". | Move C to (0,3) and update the description. |
| garden.large.b.grand.flush | fix | The description says "a floor rug in the middle of the room". The decor.floor pieces A (2,1) and J (1,9) are trees (plant.tree.single.garden), on the west side. | Fix the describer (decor.floor with plant.tree group = "a tree"). |
| garden.medium.a.grand.flush | fix | The description says "a floor rug in the middle of the room". I (4,7) is a tree. | Same describer fix. |
| garden.medium.a.roomy.flush | fix | The description says "a floor rug in the northwest corner, a floor rug against the north wall". A (0,0) and B (5,0) are trees. | Same describer fix. |
| garden.medium.a.tight.flush | fix | The description says "a floor rug in the middle of the room". D (4,1) and J (5,5) are trees. | Same describer fix. |
| garden.small.a.grand.flush | fix | The description says "a floor rug opposite". A (2,0) is a tree. | Same describer fix. |
| garden.small.a.roomy.flush | fix | The description says "a floor rug in the northeast corner". B (3,0) is a tree. | Same describer fix. |
| garden.small.a.tight.flush | fix | The description says "a floor rug opposite, and a floor rug in the southeast corner". D (1,2) and E (3,2) are trees. | Same describer fix. |
| yard.medium.a.grand.flush | fix | The description says "a floor rug opposite". G (5,6) is a tree. | Same describer fix. |
| yard.medium.a.roomy.flush | fix | The description says "a floor rug against the north wall". A (1,0) is a tree. | Same describer fix. |
| yard.medium.a.tight.flush | fix | The description says "a floor rug against the south wall". G (4,6) is a tree. | Same describer fix. |
| yard.small.b.grand.flush | fix | Apiary: the description lists three "troughs". A, C, E, F, G and H are skeps (skep.row.yard) and B and D are hive stands. | Describe by group ("a row of skeps", "a hive stand"). |
| yard.small.b.roomy.flush | fix | Same as above. "Troughs" are skeps A–C, E–G and hive stands D and H. | Same. |
| yard.small.b.tight.flush | fix | Same as above. "Troughs" are skeps A–D, F, G and hive stands E and H. | Same. |
| courtyard.large.a.grand.flush | fix | Centrepiece H (2x2 at (5,8)) sits in the south third, not in the open centre. Benches G (4,7) and J (4,10) are one column west of it (x4-5 against x5-6). The description says the centrepiece is "against the south wall" (it isn't; J is) and calls plant beds A–D and trees E, F and I "floor rugs". | Shift G and J to x=5. Optionally move the H/G/J group up to y≈4-7. Fix the description. |
| courtyard.large.a.roomy.flush | fix | Benches D (4,4) and I (4,7) are one column west of centrepiece F (5-6,5-6). The description calls trees and beds "floor rugs" three times. | Shift D and I to x=5. Fix the description. |
| courtyard.medium.a.grand.flush | fix | Benches B (1,2) and E (1,5) are offset from centrepiece C (2-3,3-4). The feature group is pushed against the west edge, leaving the east 2/3 empty. The description says "against the south wall" (it isn't) and calls trees A and D "floor rugs". | Shift B and E to x=2, and consider centring the group (x≈3-4). Fix the description. |
| courtyard.medium.a.roomy.flush | fix | Benches B (1,2) and E (1,5) are offset one column from centrepiece C (2-3,3-4). Trees A and D are described as "floor rugs". | Shift B and E to x=2. Fix the description. |
| courtyard.medium.a.tight.flush | fix | Benches D (1,2) and H (1,5) are offset one column from centrepiece F (2-3,3-4). Trees A and B and beds E and G are described as "floor rugs". | Shift D and H to x=2. Fix the description. |
| courtyard.small.a.grand.flush | fix | The description says "a floor rug in the northwest corner". A (0,0) is a tree. The layout is fine. | Describer fix. |
| courtyard.small.a.roomy.flush | fix | The description says "a floor rug opposite". D (1,5) is a tree. The layout is fine. | Describer fix. |
| courtyard.small.a.tight.flush | fix | The description says "a floor rug opposite". D (1,4) is a tree. The layout is fine. | Describer fix. |

### Fine

greenhouse.large.a.roomy.flush, greenhouse.large.a.roomy.open, greenhouse.large.a.tight.flush, greenhouse.large.a.tight.open, greenhouse.large.b.grand.flush, greenhouse.large.b.roomy.flush, greenhouse.large.b.tight.flush, greenhouse.large.c.grand.flush, greenhouse.large.c.grand.open, greenhouse.large.c.roomy.flush, greenhouse.large.c.roomy.open, greenhouse.large.c.tight.open, greenhouse.large.d.grand.flush, greenhouse.large.d.grand.open, greenhouse.large.d.roomy.flush, greenhouse.large.e.grand.flush, greenhouse.large.e.grand.open, greenhouse.large.e.roomy.flush, greenhouse.large.e.roomy.open, greenhouse.large.f.roomy.flush, greenhouse.large.f.roomy.open, greenhouse.large.g.grand.open, greenhouse.large.g.roomy.flush, greenhouse.large.g.roomy.open, greenhouse.large.h.grand.open, greenhouse.large.h.roomy.flush, greenhouse.large.h.roomy.open, greenhouse.large.i.roomy.flush, greenhouse.large.j.grand.flush, greenhouse.medium.a.grand.flush, greenhouse.medium.a.grand.open, greenhouse.medium.a.roomy.open, greenhouse.medium.a.tight.flush, greenhouse.medium.a.tight.open, greenhouse.medium.b.roomy.flush, greenhouse.medium.b.tight.flush, greenhouse.medium.c.tight.flush, greenhouse.medium.d.tight.flush, greenhouse.medium.e.tight.flush, greenhouse.medium.f.tight.flush, greenhouse.small.a.tight.flush, greenhouse.small.a.tight.open, greenhouse.small.b.tight.flush, greenhouse.small.b.tight.open, greenhouse.tiny.a.tight.flush, garden.large.a.grand.flush, garden.large.a.roomy.flush, garden.large.b.roomy.flush, yard.large.a.grand.flush, yard.large.a.roomy.flush, yard.medium.b.grand.flush, yard.medium.b.roomy.flush, yard.medium.b.tight.flush, yard.small.a.grand.flush, yard.small.a.roomy.flush, yard.small.a.tight.flush

# Part 2: whole buildings

Two more agents reviewed **44 whole buildings**: every recipe and band at every wealth tier, seed 1,
all of which pass the freeze gate. Each building was drawn from the laid-out world's own regions
and objects, storey by storey. **No building came out fine:** 19 rework and 25 fix across the 44
tiers. The room review found the rooms mostly sound; the problems are in how wings are chosen,
connected and dressed.

## Corrections to the reviews (checked by hand)

- **The spine recipes do have a corridor.** The reviewer saw "no corridor" because the review
  renderer skipped the corridor region (a walled 26x3 `building` region named `... Spine` in the
  clinic). Ignore every "no corridor" / "doors onto a blank strip" finding for the clinic, research
  station and agri station.
- **"No enclosing wall, no gate"** is the current design: recipe enclosures are built with
  `walls="none"`. It's a fair design question, not a bug.
- **The courtyard region really is only the furnished patch.** The open ground inside an enclosure
  is plain zone ground (the inn's courtyard rect is 35x23, but its `Courtyard` region is the 11x11
  furnished room). That, and the same fountain, orange trees and benches at every tier and for
  every purpose, are real findings.

## The causes, ranked

1. **Elite wings that come out unfurnished and doorless, reporting `failures: none`:** the
   merchant house's living wing, the ranch house, and the quarters of both sci-fi stations. This is
   the known case where the assembler gives up on a part at elite wealth and the old cutter takes
   over (HANDOFF: "12 gate configurations at elite wealth have a part the assembler gave up on").
   It's the worst defect: the build looks clean and isn't. The fix belongs in the assembler, plus
   a check that fails the gate on it.
2. **Doors:**
   - A second door on the corner two rooms share, so it serves neither (clinic, research station,
     agri quarters, elite farmhouse and ranch house).
   - The farmhouse's only yard door on a wall corner at every tier.
   - Doors opening onto furniture: the castle hall's yard door onto a plant, the inn taproom's onto
     a candle stand, the stable-loft Store sealed by a chair, the ranch yard door onto a toilet.
   - Sci-fi rooms with outside doors that skip the airlock.
3. **The outdoor programme is ignored.** One courtyard dressing everywhere: a fountain in a poor
   farmyard, kegs and a wood burner in a ranch yard. The recipes' yard names and purposes are
   dropped, and the agri station's grow terrace is missing.
4. **Wealth changes materials, not the building.** Poor and modest are identical for the inn,
   merchant house and farmstead. The farmstead and clinic shrink as wealth rises. The inn has 2
   guest beds at every tier, and the castle barracks 2 beds. Elite luxury pieces land absurdly
   (curtained beds in the barracks, brass strongboxes in the dairy).
5. **Filler "Store" rooms** pad thin multi-storey wings: empty, sometimes 1–3 tiles wide, often
   reached through a bedroom.
6. **The lord's chamber is the thoroughfare.** In `manor.family` and `castle.keep` the Great
   chamber is the wing's entrance and holds the stair, so every upper floor is reached through the
   bedroom. Main rooms also come out smaller than bedrooms (room sizes are compared only within a
   wing).
7. **Recipe programme gaps:**
   - The castle has no kitchen or stores.
   - `clinic.care` gives both rooms purpose `surgery`; the clinic has no WC.
   - The research station has no galley, hygiene or medbay; `agri.station` has no airlock wing.
   - The ranch has two identical machine-shed wings and no barn or stable.
   - The farmstead has two dairies.
   - `sleeping.inn` has only 2 guest rooms.
   - Wing room names are replaced by template names ("Tack room" becomes "Pantry", "Staff room"
     becomes a second "Waiting room").
8. **Stairs:** misaligned stair cells in most multi-storey wings (being fixed in bl-04). The inn's
   cellar has two up stairs against one down stair, and at wealthy and elite the sleeping wing's
   Landing has a down stair with no cellar beneath it.

Each review's tables (per recipe and tier, with coordinates and object letters) and its list of
recipe- and wing-level problems follow.

## Building-level review: medieval recipes (seed 1, village, poor/modest/wealthy/elite)

Coordinates are `(x,y)` in each drawing, 0-based from the drawing's top-left corner (the 4-space indent is not counted). Object letters are the ones in that drawing's legend.

### Summary

The same problems come up across all five recipes:

- **The compounds aren't compounds.** Each wing stands alone, with a 3–7 tile gap of plain ground between it and an 11x11 "Compound Courtyard" patch in the middle. There is no enclosing wall and no gate or carriage arch. The yard always has the same furnishings: a limestone fountain `I`, tubbed orange trees and marble benches or settles. That holds for a poor farmyard, a merchant's back yard and a castle bailey alike, and only the manor gets a different (orchard) layout. The recipes' own yard names (Inn yard, Farmyard, Yard, Castle yard) are dropped.
- **Wealth changes materials, not the building.** Poor and modest layouts are identical for the inn, the merchant house and the farmstead. Wealthy and elite are identical for the manor and the farmstead, and nearly so for the inn and castle. The programme never grows: the inn has 2 guest beds at every tier, the castle barracks 2 beds, and the manor 1 bed upstairs. Elite tiers only swap in luxury pieces, sometimes absurdly: curtained beds and majolica lavers in the barracks, brass strongboxes in the dairy.
- **Multi-storey wings with too few rooms get filler.** The assembler pads them with empty "Store" and "Store 2" rooms. Some are 1-tile strips, some take up two-thirds of a keep floor, and they are usually reached through a bedroom.
- **The private room is the thoroughfare.** The manor's Great chamber and the castle keep's Great chamber are each wing's entrance and hold its stair, so every upper floor and the keep's Guardroom are reached through the lord's bed-chamber.
- **Main rooms are smaller than bedrooms.** At wealthy and elite, the lord's bedroom outgrows the great hall: the manor's 13x13 Great chamber against an 11x8 Great hall, and the castle's 10x18 against 12x7.

The worst individual defects:

- The farmhouse's only yard-side door sits on a wall corner at every tier, so the house can't be entered from its own yard.
- The castle's Great hall yard door is blocked by a plant (poor, modest).
- The inn's taproom yard door is blocked by a candle stand (wealthy, elite).
- The stable-loft Store is sealed off by a chair at every inn tier.
- The elite merchant house's living wing has no furniture at all, and 3 of its 4 rooms have no door.
- The castle has no kitchen.

Stair cells don't line up between storeys in most multi-storey wings. That is the known issue being fixed separately, so it isn't listed per building.

### inn.courtyard

**What holds up:**
- The Kitchen opens straight into the Taproom, and the Pantry opens off the Kitchen.
- The cellar stair `v` comes down from the Kitchen, a service room, as the basement definition asks.
- The brew-house, sleeping range and stable doors all face the yard.
- The Keepers' chamber and the guest rooms are reached from a Landing, so no private room is a passage.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | The Taproom's yard door is on the Taproom's NE wall corner (30,38) and leads only into the Taproom/Kitchen doorway (30,39), with the bulkhead `H` outside it. In the stable loft, chair `J` (3,8) blocks the Loft→Store door (3,9), so the Store can't be reached (all tiers). The tack room comes out as a "Pantry" with larder shelves `q`/`t` behind the Stable. The Brewhouse has no brewing equipment, only a table, chair, bench and chest. A poor inn yard has orange trees and a fountain. Only 2 guest beds (Best chamber `A`, Guest chamber `G`). | Keep yard doors off corner cells and add a mid-wall Taproom door onto the yard. Keep door-approach cells free of objects. Give the tack room a tack/storage template. Use plain yard furnishings for poor/modest. |
| modest | fix | Same layout as poor, only the materials differ. 2 guest bedrolls is too few for a modest inn. The Landing has a 2x2 well `x` indoors (5,26). | As poor. Add a common sleeping room at modest and above. Put the well in the yard. |
| wealthy | rework | The Taproom yard door (32,38) opens straight into candle stand `b` (32,39). The 17x8 Taproom holds only 2 tables and 6 chairs. There are still just 2 guest beds (Best/Guest chamber `B`, `F`), and the two chambers are identical. The cellar shrinks to a single 10x8 room with a blank `rooms:` line and two `^` (7,1) and (8,5), while the poor cellar has 3 rooms. The Kitchen has a brazier `d` but no oven or worktop. | Scale guest rooms with wealth (see recipe section). Keep door approaches clear. Make the cellar's size grow with the inn's, not shrink. Make the Best chamber distinct. |
| elite | rework | Same defects as wealthy (yard door (38,45) into `b` (38,46), 2 guest beds). The Keepers' chamber is 13x8 with a statue `5` and an orange tree `1`, bigger than both guest rooms together. Upstairs has two 1x3 "Store" strips (x=8 and x=18), empty and pointless. | As wealthy. Turn the upstairs strips into guest rooms or drop them. |

### merchant.house

**What holds up:**
- In the shop range, the Shop is the hub, with the Counting room and Store room each opening off it, and it has street and yard doors.
- The Kitchen opens off the Hall.
- The Hall door faces the yard.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | The back yard is the formal fountain-and-orange-tree courtyard. The living wing is 2 storeys in the definition but is built all on the ground floor, and its filler stores are reached through bedrooms: Store 2 via the Bedchamber (39,9), Store via the Master bedchamber (39,23). A poor merchant's Hall has an oak pipe organ `i` (37,13). The shop and the living wing are only linked across the open yard. | Use plain yard furnishings (well, water butt, woodpile). Put the bedchambers upstairs with a stair off the Hall, or drop the filler stores. Keep the organ out of poor/modest halls. |
| modest | fix | Identical to poor. The shop counter is an "Elm kitchen board" `R`. | As poor. |
| wealthy | fix | The Master bedchamber is 14x8, the largest room in the house and bigger than the Shop (9x7) and Hall (7x7). The Hall has a hearth and 2 chairs but no table to eat at. The Store is reached only through the Bedchamber (38,10). The Kitchen has a trade counter `g` and a brazier `e`, and no oven. | Cap bedchamber size below the Hall's. Add a table to the Hall. Open the Store off the Hall or Kitchen. |
| elite | rework | The living wing is completely unfurnished: Hall 5x13, Kitchen, Master bedchamber and Bedchamber all empty. The last three are 13x2 strips with no door at all (no D on the x=36/37 walls), so they can't be reached. The build reports `failures: none`. Its programme is smaller than wealthy's. | Treat empty or unreachable rooms as a build failure. Regenerate the wing with real proportions; the 13x2 strips come from slicing a long thin wing. |

### manor.u

**What holds up:**
- The service wing works well: Kitchen with oven `4`/`$`, hearth and table; Pantry behind it; staff rooms upstairs off a proper Corridor.
- The Parlour opens off the Great hall.
- The family, service and hall doors all face the garden.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | The Great hall has a larder shelf `Y` and a clothes press `Z`, but no hearth and no high table. The family wing is entered through the Great chamber (13,15), which also holds the stair `^` (7,14) and the only door to the Nursery. Upstairs, the stair lands inside the Bedchamber (7,3), and the corridor-like "Store" (row 6) and the larder "Store 2" are reached through it. The Kitchen is about 15 tiles from the Hall across open garden. | Add a stair hall/lobby to manor.family (see recipe section). Give the great hall a hearth and tables. Join the service wing to the hall's east end, by the Parlour. |
| modest | fix | The Great hall has a church pew `W` and a bookcase `Y`, and still no hearth. The stair `^` (8,15) sits against the bed `i`. Upstairs, the Bedchamber holds the stair `v` (8,4) and leads to a larder Store (6,3) and an empty 1-wide Store 2 (x=15). | As poor. Drop the 1-wide filler. |
| wealthy | rework | The Great chamber (13x13) is larger than the Great hall (11x8). The Hall has a pew and a clothes press and no table. Upstairs is a chain: the stair lands in an empty 16x2 "Store 2" (9,10), the Bedchamber (2,8) leads to an empty 11x6 "Store", and that leads to a dead-end 16x2 "Landing" (12,2). The family Store (ground) and the Nursery are reached through the Great chamber. | Make the great hall the largest room in the recipe. Make the upstairs Landing the stair room, with bedchambers off it, and no filler. |
| elite | rework | Same layout as wealthy. Upstairs, the stair lands in an empty "Store" (9,10), which leads through the Bedchamber (3,8) to the Landing and an empty 11x5 "Store 2". An elite manor has one single bed upstairs, and the servants sleep in hammocks. | As wealthy. Add more family chambers at elite. |

### farmstead.l

**What holds up:**
- The house chain follows the definition: Hall, then Kitchen, then Dairy, with the Bedchamber off the Hall.
- The dairy has churns and butter workers.
- The barn door faces the yard.
- The hayloft is over the barn.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | The house's yard door is on the Kitchen's NE wall corner (18,31), with wall cells on both sides inside, so it can't be used. The house is entered only from the south (street) door (24,37), so the farmhouse has no door to its own farmyard. The Farmyard has a limestone fountain and marble benches. The Byre has no stalls, troughs or manger, only haystacks `p`/`s` and a candle stand `u`, and it opens only through the Barn. The barn floor and the hayloft repeat the same hay-rick layout. Upstairs, an 8x9 "Store" is empty. | Put the yard door mid-wall on the Hall. Furnish the farmyard as a farmyard (well, trough, woodpile, cart, coop). Give the Byre stalls and its own yard door. Drop or furnish the loft store. |
| modest | fix | Identical to poor. | As poor. |
| wealthy | fix | Same corner door (18,31), here on the Hall's NW corner. One single bed `Z` for the whole household. | As poor. Add a second sleeping room or a loft. |
| elite | fix | As wealthy. The Dairy's barrels become brass strongboxes `e`/`f`, and the Hall has a marble bench `S`. | As poor. Keep wealth substitutions within the room's function. |

### castle.courtyard

**What holds up:**
- The chapel opens off the great hall.
- The barracks door faces the bailey.
- The Stable has stalls `2`/`3`/`7` and a trough `6`.
- The keep is 4 storeys, as defined.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | rework | There is no kitchen, pantry, well or store anywhere. The way in is through the Great hall's south door: there's no gatehouse. The Great hall's yard door (27,32) is blocked by a herb pot `T` (27,33). The keep is entered through the Great chamber (29,7), and the Guardroom is reached only through it. On keep floors 3 and 4, a 10x8 "Store" fills two-thirds of the floor and is empty. The barracks has 2 straw pallets, and the Armoury has shelves and crates but no weapons. The hayloft has stalls `B`/`F`/`I`, and the stable Store has 3 book shelves. | Add a service wing or kitchen, a gate and a basement to the recipe. Make the Guardroom the keep entrance. Size keep floors to their rooms. Furnish the barracks and armoury by function. |
| modest | rework | As poor. The yard door (28,23) is blocked by an orange tree `T` (28,24). Floor 2 has a 1-wide empty Store 2 (x=16). Floor 3 has an empty 11x6 Store. Every stair lands in a chamber. | As poor. |
| wealthy | rework | The Great chamber (10x18) is more than twice the Great hall's area (12x7) and holds an indoor fountain `l`. The Great hall has no hearth and no table, only a marble bench, rocking chairs and a bookcase. Floors 2–4 are identical: one chamber plus an empty 4x16 Store reached through the chamber door (2,17). The barracks still has 2 beds. | Make the hall the largest room, with a hearth and trestle tables. Drop the filler stores, or make them real rooms (solar, wardrobe, chapel) entered off the Corridor. |
| elite | rework | As wealthy. The 17x10 Barracks has 2 fine-linen curtained beds `x`/`4`, an armoire `z`, high-backed chairs and 2 majolica lavers `7`/`8`, which reads as a guest suite, not a garrison. | Give barracks a negative wealth offset and a bed count that scales with room size. |

### Problems in the recipe and wing definitions

These are in `library/buildings/medieval.json` and `library/wings/medieval.json`, and in how the assembler reads them, as opposed to one seed's layout.

1. **sleeping.inn has exactly 2 `guest_room` rooms**, so the inn has 2 guest beds at every tier. Add a common or dormitory room (purpose `barracks` or a dormitory purpose) and more guest chambers that scale with wealth. The "Best chamber" has the same purpose as the "Guest chamber" and comes out identical. Give it its own purpose or a wealth bump.
2. **Courtyard recipes have no gate.** inn.courtyard (`inn.front`, entry south), castle.courtyard (`castle.hall`, entry south) and the other courtyard/L/U recipes have no gate passage or arch, so the yard is reached through the main room (taproom, great hall) or around the outside. The inn's stables are cut off from the road. Add a gate or arch to the front wing or the outdoor definition, and give the main room a second entry onto the yard.
3. **Yard purpose and name are ignored.** `outdoor` entries with purpose `yard` or `courtyard` all get the same 11x11 "Compound Courtyard" layout: fountain, orange trees, marble benches or settles. Only `garden` (manor) gets its own layout. The yard is also not sized to the space between the wings, and nothing encloses it. Furnish by purpose and building kind (inn yard: trough, mounting block, well; farmyard: well, woodpile, cart, coop, dung heap; castle yard: well, forge, pell). Fill the area between the wings, and keep paths clear from each wing door to the gate.
4. **`storage` rooms render as pantries.** stables.loft "Tack room" and brew.house "Store room" come out named "Pantry" with larder shelves and barrels, and the stables.yard Tack room also gets a larder shelf. Add a tack-room purpose and a non-food store.
5. **Multi-storey wings with too few rooms get filler.** manor.family (3 rooms, 2 storeys), castle.keep (3 rooms, 4 storeys), farm.barn (3 rooms, 2 storeys) and stables.loft/stables.yard all get "Store" and "Store 2" padding: empty, 1-wide, or doing a corridor's job, and usually opening off a bedroom. Give each upper floor a landing or stair room plus enough real rooms (castle.keep: solar, wardrobe, chapel, wall-walk access). Otherwise cut the storeys or let upper floors be smaller than the ground floor.
6. **The bed-chamber is the entrance and hub.** manor.family and castle.keep make the Great chamber both the `entrance` and the only link to everything else, and the stair goes in it. Add a hallway or stair-hall room as the entrance. In castle.keep, put the Guardroom at the entrance (Guardroom → Great chamber).
7. **castle.courtyard has no kitchen or stores.** castle.hall is just Great hall + Chapel, and the recipe has no `basement`. Add a kitchen, buttery and pantry (in castle.hall or as a service wing), a well and a cellar, as inn.courtyard does.
8. **castle.barracks has no `wealth` offset.** Elite barracks get curtained beds and lavers. Set the offset to about -2, as stables.loft does, and scale the bed count with the room's area: 2 beds in a 17x10 room is far too few.
9. **Room shares are compared only within a wing.** The `medium` Great chamber of manor.family or castle.keep outgrows the `large` Great hall of the main wing at wealthy and elite. Cap other wings' rooms against the recipe's `main` room, or size wings by importance.
10. **The great_hall rooms in manor.hall and castle.hall** come out with pews, clothes presses, armoires, bookcases and rocking chairs, and wealthy/elite have no hearth. A great hall needs a hearth, a high table and trestle tables. This is partly the room library, but it is the recipe's main room.
11. **farm.barn: the Byre opens only through the Barn**, and the wing's single west entry gives it no door of its own. The `stable` purpose there yields haystacks, not stalls. Allow a second exterior entry for the Byre. The stables.yard hayloft also places stalls `B`/`F`/`I` upstairs.
12. **farm.house has a single Bedchamber** and `sleeps: residents`, so one bed serves the household. Add a second chamber or a sleeping loft (storeys 2).
13. **merchant.living declares `storeys: 2` but never gets an upper floor**, because its 4 rooms all fit on the ground, and the filler stores open off the bedchambers. Say which rooms go upstairs, or reduce to one storey.
14. **The inn.courtyard basement shrinks as the inn grows.** Poor and modest get a 27x7 cellar with 3 rooms; wealthy and elite get a single 10x8 room whose `rooms:` line is blank.
15. **Wealth tiers change materials only.** For the inn, merchant house and farmstead, poor = modest, and wealthy = elite in the manor and farmstead. Room count, bed count and the optional rooms in each definition never respond to wealth. Add wealth-gated optional rooms: a solar or wardrobe for the manor at wealthy and above, extra guest chambers for the inn, a parlour for the farmhouse.
16. **Door placement bugs** (assembler rather than definitions, but they recur in every recipe): the main wing's yard door can land on a wall corner (inn poor/modest (30,38), farmhouse all tiers (18,31)), and door approach cells aren't kept clear of objects (castle hall `T`, inn taproom `b`, stable-loft chair `J`). Also, `failures: none` is reported even for unreachable or entirely empty rooms (elite merchant house).

## Building review: industrial inn and farmstead, modern clinic and ranch, sci-fi research and agri stations (seed 1)

Coordinates are sheet coordinates: x counts from the first column of the drawing (the 4-space indent is not counted), y counts from the first drawn row, and both are zero-based.

### Summary

The same few faults come back in every building.

- **Outdoor space is not built to the recipe.** The courtyard and spine recipes never get usable ground between their wings. Every courtyard is the same 11x11 "Compound Courtyard" patch, dressed the same way at every tier, and it sits 6–12 tiles away from every wing door. It has no enclosure and no gate. The recipe's outdoor purpose (farmyard, riding paddock plus feed yard, grow terrace) is ignored: the farmyard gets wicker palms, a terrazzo fountain and marble benches, the ranch yard gets loose horse stalls, kegs and a wood burner, and the agri station's terrace is missing. The spine recipes (clinic, research station, agri station) draw no corridor at all. The wing doors open onto a blank strip, which for a clinic means patients walk outdoors between rooms, and for a sci-fi station means every module opens onto open ground or vacuum.
- **Doors are often placed badly.** Wings with two rooms on the spine wall put the second door on the wall corner shared by the two rooms, so it serves neither room. This happens in the clinic, the research station, the agri quarters, and the elite farmhouse and ranch house. Other doors open straight onto furniture: the ranch yard door lands on the toilet, the inn courtyard door on a candelabrum, a lab door on the research bench, the stable loft door on a chair. Sci-fi rooms get extra outside doors that skip the airlock.
- **Room names from the wing definitions are lost.** The template name replaces the wing's name: "Tack room" becomes "Pantry", "Store room" becomes "Pantry", and the clinic's "Staff room" becomes a second "Waiting room". Unrequested "Store"/"Store 2"/"Store 3" filler rooms, often empty and 1–3 tiles wide, are added.
- **Wealth does not scale the buildings.** The farmstead and clinic get smaller as wealth rises.
- **The worst problems:**
  - The elite ranch house and the elite station quarters (both stations) come out unfurnished, with missing internal doors. In the stations the captain's berth can only be entered from outside. All of these report `failures: none`.
  - The ranch has two identical machine-shed wings (two combine harvesters, two milking parlours) and no barn or stable.
  - The clinic has no corridor and no WC.
- **Stairs:** the only misalignments are in the inn. The cellar has two `^` but the kitchen has one `v`. At wealthy and elite, the sleeping.inn ground-floor Landing has a `v` although that wing has no cellar. Every upper storey is reachable, and no stair is boxed in.

### inn.courtyard (industrial)

**What holds up:** The front wing flows from the street door (23,44) through the Taproom to the Kitchen and then the Pantry. The kitchen stair goes down to the cellar. The Keepers' chamber is off the ground-floor Landing, and the guest chambers are upstairs off a corridor. The stable has a grooms' loft above it. The brew house, stable and sleeping wing each face inward. Gas and paraffin lamps, bentwood and deal tables suit the band, and the wealth swaps (hammock to iron bedstead to brass bedstead, burr elm chairs) read correctly.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | The courtyard door (30,38) is on the Taproom/Kitchen corner and lands on the Kitchen door (30,39), and the cellar bulkhead H (30,37) sits on its threshold. | Move the courtyard door to Taproom interior wall cells (for example x26) and put the bulkhead 2+ tiles to one side. |
| poor | fix | There is a well (x, 10–11,26–27) inside the sleeping-wing Landing. | Ban `well` from indoor hallway rooms and put a pump or trough in the yard instead. |
| poor | fix | In the stable loft (storey 2), chair J (3,8) blocks the door (3,9) to the Store, so the Store is unreachable. The Store (9x5) is empty anyway. | Keep the door's inner cell clear. Drop the filler Store, or make it the tack/feed store. |
| poor | nit | Only 2 guest rooms, and the "Best chamber" sleeps in a hammock (A), the same as the Guest chamber (G). | See the recipe section (guest count). The Best chamber should get the best bed tier the building has. |
| modest | fix | The layout is identical to poor, so it has the same courtyard-door, well and loft-door faults. | As poor. |
| wealthy | fix | The courtyard door (32,38) opens onto candelabrum b (32,39). The Kitchen has no range, only pot-belly stove d and three small round tables c/e/g. The 17x8 Taproom has 2 tables for 6 chairs. | Keep the door's inner cell clear. Kitchen must place a cookstove or range at every tier. Scale the Taproom's table count with its area, or shrink it. |
| wealthy | nit | The Best and Guest chambers are identical (one iron bedstead and a chest each in 7x6). | Give the Best chamber a washstand, wardrobe and chair. |
| elite | fix | The courtyard door (38,45) opens onto candelabrum b (38,46). The Kitchen has brazier d and three walnut occasional tables (c/e/g) but nothing to cook on. | As wealthy. |
| elite | fix | On storey 2, Store and Store 2 are 3x5 rooms with 1-tile-wide interiors, both empty. The Keepers' chamber (13x8, with a marble statue) is larger than the two guest rooms combined (7x5 each). There are still only 2 guest rooms. | Use the space for 2 more guest chambers instead of the closets. Cap the Keepers' chamber share. |

### farmstead.industrial (industrial)

**What holds up:** The house runs Dairy, Kitchen, Hall, Bedchamber in sensible order, with the bedchamber off the hall and the dairy off the kitchen. The threshing barn is the sheds' entrance, with the granary and dairy off it and a hayloft above (stairs line up). Churns, butter worker, granary bins, hay ricks and icebox suit the band.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | There are two Dairies with identical kit (house d/e/f/g at x1–5, and sheds x/y/z/0 at x41–46,y8–11). The only bed in the farm is one hammock (Z). The upper Hayloft holds animal stalls (B, F, I). | Drop one Dairy (see recipe section). Give the farm at least a double bed plus a farmhands' bed. Ban `stall` from `hayloft` rooms. |
| poor | fix | The farmyard (16–26, 14–24) is dressed as a hotel court with wicker palms, a terrazzo fountain I and marble benches F/L. It is 13 tiles from the barn door (40,17). | Use the farmyard purpose: a pump or trough, cart, muck heap and woodpile, with a path from the house door (21,36) to the barn door. |
| poor | nit | Kitchen: shop counter X and an open "cooking fire" V instead of a range. The Hall has no table to eat at. | Use a kitchen counter or dresser and a range. Put a deal table in the Hall. |
| modest | fix | The layout is identical to poor and has the same faults. | As poor. |
| wealthy | fix | The kitchen has only brazier T, walnut occasional tables S/U and shop counter V. The Hall has 1 chair and 1 occasional table. The house is 25 wide against poor's 29, so the wealthier farm is smaller. | Require a range and a dining table. Scale house area up with wealth. |
| elite | fix | The yard door (18,36) is on the Hall/Kitchen wall corner. The kitchen is the same as wealthy. The only bed is one single bedstead X. Coal furnace O stands in the upper hay and crate Store. | Keep the door off the corner. Give the Bedchamber a double bed and add more bedrooms. Ban furnaces from hayloft and store rooms. |

### clinic.spine (modern)

**What holds up:** Reception leads to the Waiting room. Each care wing pairs a Consultation room with a Treatment room. Stores sit with the staff room at the far end of the spine, away from the entry. Exam tables, IV stands, medicine cabinets and autoclaves suit the band.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | rework | There is no spine corridor: the strip at y7–9, x17–41 is blank, so every care door opens outdoors. Doors (23,6), (23,10) and (35,10) sit on wall corners. The staff room is named and furnished as a second "Waiting room" (h, i, k). The building has no WC, and the consultation rooms have no desk. | Build the spine as an enclosed corridor. Keep doors off corners. Restore the "Staff room" name and give it a kitchenette. Add a patient WC off the waiting room and a staff WC in the service wing. Put a desk and two chairs in each Consultation room. |
| poor | nit | Kitchen sinks S/W/b serve as exam-room basins. The waiting room has a wood burner L, and lighting is battery lanterns. The Waiting room's north door (11,6) opens onto nothing. | Use clinical hand basins and mains light fittings. Drop the north door. |
| modest | rework | The layout is identical to poor and has the same faults. | As poor. |
| wealthy | rework | It has the same missing spine (y10–12) and corner door (27,13). Consultation room 2 has a second door (13,7) to the outside. Consultation and Treatment rooms are identical (exam table, autoclave, cabinet, sink). Reception (5x7) is smaller than poor's 8x6. Seating is 2 "flight seats" plus 1 in the reception. | Do the poor fixes, give Consultation and Treatment different purposes, and scale the entry wing up with wealth. Use waiting chairs, not aircraft seats. |
| elite | rework | All the wealthy faults, plus an operating table and 2 autoclaves in each of the 4 rooms: 4 operating tables and 8 autoclaves in a village clinic. | As wealthy. At most one treatment room per building gets surgical kit. |

### ranch.courtyard (modern)

**What holds up:** At poor, modest and wealthy, the house is a reasonable bungalow: living room in the middle, kitchen and bedrooms off it, washroom with toilet and bath. Inside each shed wing, the machine shed leads to the granary and the milking parlour. Tractor, seed drill, milking stalls and feed sacks suit the band.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | rework | The two shed wings are mirror copies (combines q and 9, two milking parlours, two granaries). There is no barn or stable, and the horse stalls F/I/J stand loose in the yard (11–21, 15–26) beside kegs and a wood burner P. | Replace one ranch.sheds with a livestock barn or stable wing. Use the recipe's paddock and feed-yard outdoor areas, not the shared courtyard set. |
| poor | fix | The yard door (20,38) enters through the Washroom straight onto toilet m (20,39). The milking parlours open only through the machine sheds, so cows would walk past the combine. Store (3x5, 1-wide interior) is empty. The kitchen has no fridge, while both milking parlours have two each. | Put the yard door in the Living room or Kitchen. Give the Milking parlour its own yard door. Drop the filler Store. Kitchen gets a fridge and a counter. |
| poor | nit | A combine harvester (3x4) is shut in a shed with a 1-tile door. Lighting is battery lanterns. | Make machine-shed doors 3 wide, or drop the combine at village scale. |
| modest | rework | Same as poor. Capsule bunk g (a sci-fi object) is in the Bedroom. | As poor. Ban `capsule bunk` from the modern band. |
| wealthy | rework | The sheds and yard are the same as poor. The yard door (20,39) opens into the Master bedroom onto floor lamp f (20,40). The Master bedroom (11x7) is bigger than the Living room (9x7). Steel equipment cases are in the bedrooms and washroom. The Kitchen has a shop counter Z. | As poor, and limit the yard door to the entrance room. |
| elite | rework | The house is broken. Four empty 5x9 rooms in a row (x11–30, y38–46) have no doors to each other or to the empty 20x4 Living room strip below. The yard door (20,38) is on a wall corner, and the street door (20,50) reaches only the Living room. Nothing is furnished, and the sheet reports `failures: none`. | Refuse this split, and report unfurnished or unreachable rooms as failures. See the recipe section. |

### station.research (sci-fi)

**What holds up:** The airlock leads to the Hub. Each lab wing pairs a Laboratory with its Data room. Quarters are at the far end of the spine, well away from the labs, and the captain's berth is reached through the crew quarters. Consoles, research benches, terminals and smart boards suit the band.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | There is no spine corridor: y7–9, x6–34 is blank, so the airlock protects nothing. Doors (13,6), (13,10) and (27,10) are on wall corners. Crew quarters have lockers and "fold-down racks" (c, g) but no clear bunk. | Build an enclosed spine and keep doors off corners. Crew quarters need explicit bunks, one per locker. |
| poor | nit | Coat stand A in the Airlock. Hub I is an "access gate" with clothes closets. | Use a suit rack or EVA locker. |
| modest | fix | Same layout as poor, so the same faults. | As poor. |
| wealthy | fix | Data room 2 has a door (8,4) to the outside, and the Captain's berth has another (22,24), both bypassing the airlock. Lab door (14,11) opens onto research bench L (14,12). The 8x8 Laboratories hold 5 objects each. | Sci-fi rooms get no exterior doors except through the airlock. Keep the door's inner cell clear. Scale the lab kit with area. |
| elite | rework | The quarters are empty: Crew quarters and Captain's berth are each 13x5 with no objects and no door between them. The berth can only be entered from outside (22,18). The rest has the wealthy faults, plus a ship's "helm console" W in Data room 2. | Fix the station.quarters split (see the recipe section) and report it as a failure. |

### agri.station (sci-fi)

**What holds up:** At poor and modest the grow bays are properly full of hydroponic racks. Vat farm, seed lab and nutrient store each open off the grow bay as the wing asks. Quarters are separate from the growing areas. Algae vats, drone feeders and fluid drums suit the band.

| tier | verdict | problem | suggested fix |
|---|---|---|---|
| poor | fix | There is no airlock, and the entrance (0,8) goes straight into the Grow bay. There is no spine and no Grow terrace. The quarters door (46,9) is on a wall corner. The second dome's Nutrient store has two outside doors (24,17) and (24,19), and its 1-tile-wide Store (24–26, y20–26) is empty with another outside door (24,24). | Add an entry/airlock wing. Build the spine and terrace. Allow no exterior doors except the airlock. Drop the filler Store. |
| modest | fix | Same layout as poor, so the same faults. | As poor. |
| wealthy | fix | The front wing's main Grow bay (13x8) has no hydroponic racks, only vat-meat tank B and planters F/I. Store (5x13), Store 3 (5x4) and the second dome's Store (5x12) are all empty. The Grow bay has three east doors in 5 tiles, (12,14), (12,16) and (12,18), and the last opens onto mop bucket E (11,18). There are outside doors (14,32) and (33,31). | Require racks in `hydroponics_bay`, with vat tanks kept in the Vat farm. Drop the empty filler rooms. Use one spine door per room. Keep the door's inner cell clear. |
| elite | rework | The quarters are the same empty 13x5 pair as the research station, with the captain's berth reachable only from outside (33,25). The Seed lab has an outside door (14,42). "Lit display shelves" T/U are in a store. | As station.research elite. |

### Recipe and wing-definition problems (library/buildings, library/wings)

1. **Outdoor areas ignore the recipe.** `inn.courtyard` ("Inn yard", courtyard), `farmstead.industrial` ("Farmyard", farmyard), `ranch.courtyard` ("Riding paddock" paddock plus "Feed yard" farmyard) and `agri.station` ("Grow terrace" garden) all get either one fixed 11x11 "Compound Courtyard" with the same objects at every tier, or nothing. The patch never touches a wing and has no gate or enclosing wall. Size the outdoor area to the space between wings, dress it from its `purpose`, and add a gate on the entrance side.
2. **Spine shape has no corridor.** `clinic.spine`, `station.research` and `agri.station` draw no corridor region. The corridor needs to be enclosed: interior for modern, pressurised for sci-fi.
3. **Room names are overwritten by template names.** In `stables.loft` "Tack room" (storage) becomes "Pantry" and gets pantry shelves and barrels. In `brew.house` "Store room" becomes "Pantry". In `clinic.service` "Staff room" (purpose `lounge`) becomes "Waiting room" and is furnished as public seating. The wing's room name should win. The clinic staff room may need its own purpose (staff_room) so it isn't furnished as a public lounge.
4. **Unrequested filler rooms.** "Store", "Store 2" and "Store 3" appear in `stables.loft` upper, `sleeping.inn` upper (elite), `farm.sheds.industrial` upper, `ranch.house`, and `agri.dome` (up to 3 per wing). Most are empty and 1–3 tiles wide. Either merge the leftover area into a neighbouring room or furnish the filler, and never leave a room with a 1-tile-wide interior.
5. **Door placement in the assembler.** When a wing puts two rooms on its entry wall, the second door lands on the shared corner of the two rooms. This happens in every 2-room spine wing at poor and modest (clinic.care, clinic.service, station.lab, station.quarters), and in farm.house and ranch.house at elite. Doors must be at least one cell from a ring corner. A door's inner cell must be kept clear of objects (cases found: toilet, candelabrum, lamp, research bench, chair, mop bucket).
6. **Exterior doors.** Sci-fi wings (`station.lab`, `station.quarters`, `agri.dome`) get outside doors on rooms that are not the wing entrance. Sci-fi bands need a rule: exterior doors only through an airlock. For the courtyard recipes, the door that faces the yard should belong to the entrance room or a hall, never a washroom or bedroom (as in `ranch.house`).
7. **Failed elite splits are not reported.** `station.quarters` on a wide, shallow slot becomes two stacked 13x5 strips with no connection and no furniture. `ranch.house` elite becomes four cells and a strip with no doors and no furniture. Both are reported as `failures: none`. Unreachable rooms and rooms with zero objects should count as failures and trigger a retry.
8. **Programme gaps:**
   - `inn.courtyard` / `sleeping.inn` give only 2 guest rooms at every tier. Make the guest room count scale with wealth and storey area, and add a privy or WC.
   - The `stable` and `brewery` rooms have no stalls, manger or brewing plant. This is a room-library issue, but it empties the building's purpose.
   - `clinic.spine` has no WC.
   - `clinic.care` gives both rooms purpose `surgery`, so they come out identical and get operating tables at elite. Give Consultation a consulting-room purpose (desk plus couch).
   - `station.research` has no galley/mess, hygiene, medbay or power/life support room.
   - `agri.station` has no entry/airlock wing: add `station.entry`, or an airlock room to `agri.dome` when it is the entrance.
9. **Duplication:**
   - `farmstead.industrial` uses `farm.house` (which has a Dairy) with `farm.sheds.industrial` (which also has a Dairy), so the farm gets two identical dairies. Remove one.
   - `ranch.courtyard` uses `ranch.sheds` twice, giving two combines and two milking parlours. Make the second wing a livestock barn or stable.
   - `agri.station` repeating `agri.dome` gives two seed labs and two nutrient stores. That is acceptable, but a single shared Seed lab would read better.
10. **Wing details:**
    - `farm.house` (storeys 1, one Bedchamber) houses one person, which is too few for a working farm. Add a second bedroom, or a loft for hands.
    - In `ranch.sheds`, the Milking parlour is connected only to the Machine shed. It needs its own exterior door, which needs a per-room `exterior` flag in the wing schema.
    - `farm.sheds.industrial` Hayloft gets barn furniture (stalls) because it copies the barn below. Furnish `hayloft` as fodder storage only.
11. **Wealth scaling.** `farmstead.industrial` (house 29 wide at poor, 24 at elite) and `clinic.spine` (footprint 43x17 at poor, 34x23 at elite; reception 8x6 down to 5x7) shrink as wealth rises, and the inn grows mainly by widening the empty gaps between wings. Wings marked `"wealth": "building"` should grow their area with tier.
