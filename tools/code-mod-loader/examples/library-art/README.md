# library-art

Anywhere RPG draws a new picture for every kind of object and item in a world. This mod looks in
this repository's art first and only lets the game draw what isn't there, which saves time and
image cost. It works in AI-Generate World, in open worlds as you explore, and in any scenario with
pictures missing.

- **956 object pictures and 429 item icons**, all reviewed, in four eras: medieval, industrial,
  modern and sci-fi.
- It goes by name. "Canopy bed" finds the four-poster, "Produce crate" the wooden crate. A material
  in an object's name has to match, and a thing it isn't sure of is left to the game.
- Items are matched more freely, since an icon is small: "Red orchard apple" is an apple and
  "Leather-bound household ledger" a ledger. In one real castle world this covered 113 of 157 items.
- A row of racks or shelves repeats one picture, and a bed is turned to fit its space.
- Portraits and perk icons are always the game's.

**Needs Anywhere RPG 1.8.** A picture you already have is never replaced, and asking the game to
redraw one still draws it.

## When it stays out of the way

A world with its own **Image prompt format** has an art style of its own, so the mod leaves its
pictures to the game. An author can also turn it off, or set the era, in `scenario.json`:

```json
"arpgMods": { "era": "industrial", "libraryArt": { "off": true } }
```

Without `era`, the mod goes by the words of the world background.

## Where the data comes from

`data` is written from the library by the [world generator](../../../world-generator). From
`tools/world-generator`:

```bash
python -m worldgen places art --out ../code-mod-loader/examples/library-art/data
```
