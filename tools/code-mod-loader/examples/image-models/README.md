# image-models

Lets you use several ComfyUI image packs side by side, such as the
[Better Images](../../../../mods/better-images) packs: SDXL for portraits, Flux.2 klein for map
objects and Qwen-Image for icons, say.

Without it the game keeps only the **last** enabled pack's workflows and prompts, because all packs use
the same file names. The model menus then list only what that pack can load, and a model picked from
another pack is reported as "not installed".

With it, in **Options → AI Images** and in a world's own art settings:

- Each menu lists the models of **every enabled pack** that draws that kind of picture. The
  portraits-only SDXL pack adds its models to the portrait menu alone.
- The model you pick brings **its own pack's workflow and prompt**.
- The order of the packs only decides what is used when a menu has never been set, which is what the
  menu shows first.

**How it tells models apart.** Flux.2, Qwen-Image, Flux.1 and video models all go through the same
loader node, so it goes by the file name. Kinds no enabled pack draws with are left out of the menus
(video models, text encoders, Qwen-Image-*Edit*, SD1.5 checkpoints without the SD1.5 pack). A name that
says nothing stays in, marked "kind unknown", with the pack that would draw it: that may not work.

**Needs Anywhere RPG 1.0 or later** and ComfyUI as the image service. It changes nothing for the
Official service, or with no image pack enabled. A pick made earlier is kept, even if it has left the
menu.
