# Better Images for Anywhere RPG (ComfyUI)

Anywhere RPG's built-in ComfyUI workflow is Stable Diffusion 1.5 at 512 px, and its image prompts
are written for that model. On the newer models most people run, that gives mushy or garish map
objects and icons, and **map objects (sprites) and items keep their background**: the Official
image service removes it on its server, but the ComfyUI path never does.

These mod packs replace the workflow and prompts for each image type.

**Game version:** Anywhere RPG 1.0. The packs replace the game's `prompts/img_*.txt` and
`comfyui/comfyui-workflow*.json`; 1.0's copies of those files are byte-identical to 0.18's, so the
same packs work on both (0.18 users can also take them from the `0.18` branch). If an update
changes those defaults, compare them with the pack's copies. Checked in the 1.0 game (Steam build
26557354): each pack made a map object, an item, a perk and portraits through ComfyUI, with map
objects and items cut out. On SD1.5 (tested with DreamShaper 8 and Realistic Vision 6) map
objects come out as front or perspective views rather than top-down; its PACK-NOTES has details.

| Pack | Image types | Models | Speed |
|---|---|---|---|
| `better-images-flux2-klein` | all | Flux.2 [klein] 9B | fast (4 steps) |
| `better-images-qwen-image` | all | Qwen-Image | slow (20 steps), most literal |
| `better-images-flux1` | all | Flux.1 [dev] or [schnell] | medium (20 steps) |
| `better-images-sdxl` | all | any SDXL checkpoint, 1024 px | medium |
| `better-images-sdxl-portraits` | portraits only (add-on) | an SDXL / Illustrious checkpoint | medium |
| `better-images-sd15` | all | any SD1.5 checkpoint, 512 px | fast, small GPUs; loosest |

Each pack's `PACK-NOTES.md` lists the exact files it expects and where they go.

## Install

1. Copy one or more folders from `packs/` into the game's mods folder:
   - **Windows:** `%APPDATA%\Anywhere RPG\mods`
   - **Other systems:** open it from **Options → Mods → Open mods folder** in the game.
2. In **Options → Mods**, enable **one** main pack. (To use several at once, each for the pictures
   it's best at, also install the [`image-models`](../../tools/code-mod-loader/examples/image-models)
   code mod: the menus then list every enabled pack's models.) To keep anime-style portraits with Flux or Qwen
   props, also enable `sdxl-portraits` **after** it. If a pack shows "⚠ 1 file isn't in a folder
   the game reads", that file is its `PACK-NOTES.md`: the game ignores it, so the warning is
   harmless (or delete the file from the copy in your mods folder). `setup_image_mod.py --install`
   leaves it out.
3. In **Options → AI Images**, set the image service to ComfyUI and check the model menus
   (*Default portrait model*, *Default icon model* for items and perks, and, new in 1.0,
   *Default object sprite model* for map objects):
   - With the Flux or Qwen pack they list your *diffusion models* instead of checkpoints.
   - Each menu starts on the file the pack names. Leave it there, or pick another model **of the
     same family** (another SDXL checkpoint with the SDXL pack, say). A Qwen file picked for the
     Flux.2 klein pack, or a video model, is loaded into the pack's workflow and fails or comes out
     as noise.
   - A pick the workflow's loader can't take (a checkpoint for a Flux workflow) is ignored, and the
     pack's own file is used. That is why the `sdxl-portraits` add-on still works when the
     portrait menu shows a Flux file.
   - **When you switch packs, check the menus again.** A pick left from the old pack stays, and if
     the new pack's loader lists it too, it is used. Flux, Qwen and Flux.2 klein files are all
     diffusion models, so after switching from Flux.2 klein to Qwen-Image every portrait, item and
     perk fails until the menus show the Qwen file. (Tested on 1.0: the sprite, whose menu was
     never set, worked.)
   - A world can pick its own models in **New Game**, or in game under **Options → Scenario**;
     the same advice applies there.
4. Sprites and items need a background-removal node. The packs use **WAS Node Suite**'s
   `Image Rembg (Remove Background)`; install it with ComfyUI Manager. 1.0's own ComfyUI notes now
   recommend the same thing (they name ComfyUI-RMBG, which the `--remover ben2` option below uses).

**Image prompt format (1.0).** New Game → *generate a world* now asks for an optional "Image prompt
format", as the world settings (**Options → Scenario**) have since 0.18
(`${prompt}, watercolor, muted colors`). The game puts it around the description inside the
pack's prompt, and since 1.0 it does that for **map objects too**. Keep it to style words. Scene words (landscape, background, room) fight the packs' "single
object, isolated" sprite prompts and leave the background remover more to cut.

**Vehicles (1.0)** can be drawn with one of the game's built-in animation sheets (bicycle, dune
buggy…) instead of their sprite. The packs still make the sprite; the map just doesn't show it.

## Your files are named differently?

The packs use the standard Comfy-Org filenames. If yours differ (subfolders, fp8/bf16 variants,
SwarmUI layouts), let the setup script read your ComfyUI and rewrite the packs:

```
python setup_image_mod.py --detect http://127.0.0.1:8188
python setup_image_mod.py --detect http://127.0.0.1:8188 --install
```

The script needs only the Python standard library. With `--detect` it only *reads* ComfyUI's model
lists; it does not queue any work.
- `--packs flux2-klein sdxl-portraits` writes only the packs you name.
- `--remover ben2|rembg|none` picks the background remover (`ben2` needs ComfyUI-RMBG).
- `--out DIR` writes the packs elsewhere.

**Why the names matter:** unless a model menu says otherwise, the game uses the file named in the
workflow, and if that file is missing, the first model on ComfyUI's list, which may not even be an
image model. In 0.18 map objects had no menu at all, so this was the only way to set their model;
in 1.0 the object sprite menu can also fix it, but a pack whose names match needs no picking.

## Image Gallery: see and redo every image

`image_gallery.py` opens a page in your browser showing every image of a scenario or a save:
map objects, items, perks and portraits, on a checkerboard so you can see which cutouts kept
their background. Each one has **Regenerate**. The new image appears next to the old one, and you
choose **Keep**, **Retry** or **Discard**. You can also tick several and regenerate them in one go.

In 1.0 scenarios, **NPC templates** have their own portrait card: hostile templates from 0.18
(now stored under `htpl_…` ids) and templates made in 1.0's template editor (`ntpl_…`). NPCs
spawned from a template show the template's portrait in game, so they get no card of their own.
Doors get no card either (the game draws them itself), and a vehicle drawn with a built-in
animation sheet says so on its card.

![New portraits ready to keep, retry or discard, each with the old image in the corner](media/image-gallery-2.png)

Each request goes straight onto ComfyUI's queue. The card shows where it is ("Waiting in ComfyUI: #3",
"Generating… 0:24") and switches to the new image when it's done; **Keep all ready** saves every
finished one at once, and **Needs review** narrows the page to just those. **Cancel** takes a waiting job off the queue or stops a running one (only
that job). Tick **Keep automatically** to save each image as soon as it finishes, without
reviewing it.

**Variations** (under each image type's model, 1 to 8) draws that many images in one ComfyUI job.
The card shows them all; click the one you like and **Keep** saves it the usual way, while the others
are dropped. **Keep all ready** and **Keep automatically** take the picked one, or the first if you
didn't pick. ComfyUI draws a batch from one seed, so the job records the seed and each image's place
in the batch. A batch shares the prompt's text encoding. That saves a lot with Flux.2 klein, whose
encoder takes about as long as drawing one image: on a Mac Studio, 4 variations cost about 19 s an
image instead of 32 s. SDXL's encoder is quick, so there it saves almost nothing (22 s instead of 24 s).

![Cards following their jobs on ComfyUI: one generating, the rest waiting in order](media/image-gallery-3.png)

Finished results you haven't kept or discarded are picked up again from ComfyUI's history when the
page loads, even after the gallery or your browser was closed. ComfyUI forgets its history when it
restarts, so keep results before restarting ComfyUI. What you kept or discarded is noted in
`image_gallery.state.json` so it isn't offered again. Images the game generated itself are
recovered the same way when the copy on disk is older (a New Game reset wiped it, say), matched by
the description in their prompt.

**Use your own pictures.** **Browse…** on a card, or dropping an image file onto its picture,
opens a crop window, so you can use asset packs or art you already have:
- **Portraits, items and perks** get a square frame. A portrait's frame starts at the top, where
  faces usually are. Drag the frame and use **Size** to choose what's kept; it's saved at
  512 × 512.
- **Map objects** keep the shape the game draws their footprint at. **Fit** shows the whole
  picture, padded with transparency; **Crop to fill** fills the shape and cuts the rest. The
  window warns you when the picture has no transparent background (anything around the object
  would show on the map), or when its shape is far off the footprint's.

Saving converts the picture to WebP at the game's quality and backs up the old image, the same as
**Keep**.

**Workspaces: work outside the game.** Starting or importing a New Game replaces the game's staging
area, and with it every image you made there. To keep your work safe:

- **Copy to workspace** copies the current New Game (scenario and images) into
  `gallery-scenarios/`, where the game never touches it.
- **Open zip…** opens any scenario zip (an export, or one from this repo) as a workspace, so you
  can make its images without loading it in the game first.
- **Download zip** saves a workspace as a zip for **New Game → Import** when you're done.

**No terminal needed:** double-click the launcher for your system in this folder. It finds Python,
opens the page in your browser, and stops when you close its window.

| System | Launcher |
|---|---|
| Windows | `Start Image Gallery.bat` |
| macOS | `Start Image Gallery.command`. The first time, right-click it and choose **Open** if macOS says it can't verify it. |
| Linux | `start-image-gallery.sh` (run it, or mark it executable and double-click it) |

They need Python 3.8 or newer ([python.org](https://www.python.org/downloads/); on Windows tick
*Add python.exe to PATH*), and say so if it is missing. From a terminal it is:

```
python image_gallery.py
```

![The models panel: a model family and model for each image type, and the background remover](media/image-gallery-1.png)

- **Models per image type:** pick a model family (Flux.2 klein, Flux.1, Qwen-Image, SDXL, SDXL
  portraits, SD1.5) and then a model from the ones your ComfyUI actually has. Encoders and VAE are
  matched for you and can be changed under *Encoders and VAE*. Your choices are kept in
  `image_gallery.settings.json`.
- **Edit prompt** changes the description for that one image only; the scenario isn't changed. The edit stays in this browser through a Reload, a workspace switch or a page reload, and **Reset text** goes back to the scenario's own description. If the scenario's own description changes later, the old edit is dropped (a notice names the images) so it never hides the corrected text.

  ![A card with its edit panel open: the description box and the Reset text button beside it](media/image-gallery-4.png)
- **Portraits** get a subject: "one woman", "one man", "one girl", "one boy" or "one creature",
  read from the character's gender, age and animation, which you can override. It is worded for
  the model: booru tags (`1girl, solo` against `2girls, multiple girls`) for Illustrious, Pony
  and other anime checkpoints; plain words (`one woman, solo` against `two women, group`) for
  other SDXL and SD1.5 checkpoints; a sentence for Flux and Qwen.
- **Creatures** (characters whose animation isn't a person, such as wolves, drakes and ghosts)
  have their own row in the models panel and their own prompt: a bestiary portrait of the beast's
  real anatomy, with `anthro, humanoid, shoulders, arms, hands` in the negative and no name or
  gender in the description. The game's own portrait prompt asks for a "character portrait, head
  and shoulders", which turns monsters into person-shaped busts. Flux.2 klein handles them well
  with this prompt; for a stronger monster look, an SDXL checkpoint trained on *feral* (non-anthro)
  animals does well.
- **Spirits and custom prompts:** *A spirit or light* draws a bodiless glowing thing (wisps,
  lights, apparitions) instead of a person or a beast. For anything else (robots, aliens, statues),
  pick **Custom prompt…** and write the whole prompt yourself, or fill it from another subject with
  *Start from…* and edit it. `${DESC}` stands for the description, so one custom prompt works for
  many cards; the last one you wrote is offered on the next card.
- **Keep** writes the same WebP file the game writes, deletes the shadow and outline files the
  game made from the old map-object image (it remakes them), and moves the old image to
  `gallery-backups/`. **Delete** removes an image so the game draws a new one when it next loads.
- The game reads images when it loads: **reload the scenario or save** to see the new ones.
- The page is served on `127.0.0.1:8765` only (`--port` to change, `--store` if the game's data
  folder is elsewhere). Python standard library only; save pages in Chrome, Edge or Firefox.

## How it plugs into the game

All of this is standard Anywhere RPG modding; nothing in the game's own files is changed.
- **Workflows:** the game uses `comfyui/comfyui-workflow-<kind>.json` per image type (portrait,
  sprite, item, perk).
- **Slots:** node titles containing `<input>=PROMPT|WIDTH|HEIGHT|SEED|MODEL` mark what the game
  fills in. A `UNETLoader` titled `unet_name=MODEL` makes the model menu list diffusion models.
- **Prompts:** `prompts/img_<kind>.txt` is the prompt, with `${DESC}` replaced by the description
  (wrapped in the world's image prompt format, if it has one). **Sprites receive only the object's
  description, not its name.** The gallery builds its prompts the same way.

## Writing good descriptions for scenario authors

The generator never sees the object's name, so describe the thing in a way that can't be misread.
For example, "bed of roses" can come out as a frame of roses. "Square garden plot of dark soil
planted with pale pink rose bushes, low stone edging" works. Describe one object in one colour
scheme, with no "red or blue" choices.
