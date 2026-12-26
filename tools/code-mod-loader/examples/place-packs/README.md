# place-packs

Anywhere RPG asks its model for every wall, door, table and chair of a new world, then draws a
picture of each kind. This mod uses ready-made, furnished buildings instead: in **AI-Generate World**,
and in the places you come across in an open world.

In an open world, the game draws up a place when you come near it. This mod puts a ready-made building there, built and furnished
by this repository's [world generator](../../../world-generator). The model is still asked who
lives there, so the people, their work and their days fit your world.

- **164 buildings** in four eras. Medieval has cottages, smithies, workshops, taverns, shops,
  bakeries, chapels, apothecaries, guardhouses, coaching inns, manors, merchant houses and castles.
  Industrial, modern and sci-fi have their own.
- Large buildings are one building: a castle has a gatehouse, corner towers, a keep in its yard and
  wall passages between its ranges, and the wings of a manor, farm or merchant's house share walls.
- Upper floors, cellars, stairs, doors and beds are all in place, and the furniture has its
  pictures, so the game draws far fewer.
- A village or town gets several buildings: its trades and some homes.
- What you find in chests and cupboards is still up to the game.

**Needs Anywhere RPG 1.8.** Use it with [`library-art`](../library-art/README.md), which covers the
pictures of everything else.

## AI-Generate World

The mod reads the name and description you type. Ask for "an old castle in a medieval city" and you
get the castle with houses, workshops and a tavern round it; "a lonely roadside inn" gives just the
inn. An empty description gives a small town. The model still writes the background, the people and
the open ground: streets, squares, gardens, wells and stalls.

A description with no settlement and no building the packs have (a dungeon, a ruin, a ship) is left
to the game. So is one written in another language than English, unless you leave it empty.

On the Official service the map request has a fixed price that this mod can't lower. What it saves is
most of the pictures and the requests that describe furniture and rooms. Portraits and perk icons are
still drawn.

## Which places it takes

The mod reads a place's kind ("coaching inn", "blacksmith's") and, if that says nothing, its name.
It leaves a place to the game when:

- no building in the pack fits the words,
- it's a ruin, a camp, a cave or a graveyard,
- there's no room clear of water and roads.

If something goes wrong while a building goes in, the game lays that place out itself on its next
try. Places you have already visited never change.

The mod also asks the game to put more inhabited places in the land around you, of the kinds it has
buildings for. Ruins, towers and standing stones still turn up, and those are the game's own.

## Cost

**A place can cost more on the Official service**, which charges by a place's size (about 9
generation points a tile). Most places are one tile of 32×32 cells. An inn or a castle doesn't fit
on one, so such a place is given 2×2 or 3×3 tiles. Small buildings and villages keep the size the
game chose. With your own model, the reply is much shorter than for a place drawn from nothing.

## Settings

They go in the scenario's `scenario.json`, so its author sets them:

```json
"arpgMods": { "placePacks": { "band": "industrial" } }
```

- `band`: the era, `medieval`, `industrial`, `modern` or `scifi`. Without it the mod goes by the
  words of the world background, and takes medieval when they don't say.
- `off`: `true` leaves every place to the game.

## Your own buildings

Any building in a scenario zip can go in, such as one you drew in the Scenario Editor. From
`tools/world-generator`:

```bash
python -m worldgen places add --out "<code-mods>/place-packs/data/mine" --scenario my-world.zip --region "Old Mill" --kind mill --kind watermill --band medieval --wealth modest
python -m worldgen places check --out "<code-mods>/place-packs/data/mine"
```

`<code-mods>` is the [folder your mods live in](../../README.md#your-own-mods). `--region` names the
region that holds the building and its yard, at most 92 cells a side. Then run
`node patch.mjs install` again with the game closed.

## How a pack is made

Each folder in `data` with a `places.json` is a pack: the buildings, the kinds of furniture they
use, and a picture for each in `sprites`. The four that ship here come from
`python -m worldgen places build`; see the
[generator's README](../../../world-generator/README.md#buildings-for-the-running-game-places).
