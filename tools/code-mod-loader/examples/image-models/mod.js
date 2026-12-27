// Image models: every enabled ComfyUI image pack counts, not just the last one. The model menus list
// what all of them can draw with, and the model picked decides whose workflow and prompt are used.
(() => {
  const arpg = globalThis.__arpg;
  const MOD = 'image-models';
  const MENU_OF = { portrait: 'portrait', item: 'icon', perk: 'icon', sprite: 'sprite' };
  const KINDS_OF = { portrait: ['portrait'], icon: ['item', 'perk'], sprite: ['sprite'] };
  const KEEP_MS = 60_000;

  // ---- plain functions, no game needed (the tests call them through `internals`)

  // Diffusion models all come through one loader node, so only the name tells their kinds apart.
  // The first that fits; a kind no enabled pack draws with stays out of the menus.
  const UNET_KINDS = [
    ['encoder', /text_?encoder|\bt5|\bclip_|qwen[\d.]*_?vl|(^|[/_])vae([/_.]|$)/],
    ['qwen-edit', /qwen.?image.*edit/], ['qwen', /qwen.?image/],
    ['flux2', /flux[._-]?2|klein/], ['flux1', /flux[._-]?1|flux.*(dev|schnell)/],
    ['z-image', /z.?image/], ['krea', /krea/], ['anima', /anima(?!g)/], ['hidream', /hidream/],
    ['video', /\bltx|ltxv|\bwan[\d._-]|hunyuan|minimax|cosmos|mochi/],
  ];
  const CHECKPOINT_KINDS = [
    ['video', /ltx|svd|\bwan[\d._-]/], ['flux1', /flux/],
    ['sdxl', /xl|illustrious|pony|noob/],
    ['sd15', /sd.?v?1[._-]?[45]|v1-5|dreamshaper_?[1-8](?!\d)|realistic.?vision/],
  ];
  const kindOf = (model, loader) =>
    (loader === 'UNETLoader' ? UNET_KINDS : CHECKPOINT_KINDS).find(([, re]) => re.test(model.toLowerCase()))?.[0] ?? null;

  // What a workflow needs to know about itself: its model slot, and the kind of model it is made for.
  function readFlow(text) {
    let graph;
    try { graph = JSON.parse(text); } catch { return null; }
    if (!graph || typeof graph !== 'object') return null;
    const nodes = Object.values(graph).filter(n => n && typeof n === 'object');
    const slot = nodes.map(n => ({ n, input: /(\w+)=(?:MODEL|AIRL_CKPT_NAME)\b/.exec(n._meta?.title ?? '')?.[1] })).find(x => x.input);
    if (!slot) return null;
    const loader = slot.n.class_type, model = String(slot.n.inputs?.[slot.input] ?? '');
    const clip = nodes.map(n => /CLIPLoader/.test(n.class_type ?? '') ? n.inputs?.type : null).find(Boolean);
    const size = Math.max(0, ...nodes.map(n => Number(n.inputs?.width) || 0));
    const family = clip === 'flux2' ? 'flux2' : clip === 'qwen_image' ? 'qwen' : clip === 'flux' ? 'flux1'
      : kindOf(model, loader) ?? (loader === 'CheckpointLoaderSimple' ? (size > 0 && size <= 768 ? 'sd15' : 'sdxl') : null);
    return { loader, model, family };
  }

  // The packs that can draw one kind of picture, in load order. The game's own workflow only
  // stands in where no pack has one.
  function drawersOf(packs, kind) {
    const all = packs.flatMap(p => {
      const file = [`comfyui/comfyui-workflow-${kind}.json`, 'comfyui/comfyui-workflow.json'].find(f => p.text[f] !== undefined);
      const flow = file && readFlow(p.text[file]);
      return flow ? [{ pack: p.id, title: titleOf(p), file, own: p.id === 'default', ...flow }] : [];
    });
    const added = all.filter(d => !d.own);
    return added.length ? added : all;
  }

  function titleOf(pack) {
    try { return JSON.parse(pack.text['mod-info.json']).title || pack.id; } catch { return pack.id; }
  }

  // Who draws with this model: the pack that names it, else the last pack made for its kind.
  // `sure` is false when the name says nothing and the last pack with that loader has to do.
  function drawerFor(drawers, model, loader) {
    const last = f => drawers.filter(f).at(-1);
    const named = last(d => d.model === model);
    if (named) return { drawer: named, sure: true };
    const able = last(d => d.loader === loader);
    if (!able) return null;
    if (able.own) return { drawer: able, sure: true };
    const kind = kindOf(model, loader);
    if (!kind) return { drawer: able, sure: false };
    const made = last(d => d.loader === loader && d.family === kind);
    return made ? { drawer: made, sure: true } : null;
  }

  // One menu: what is used when nothing is picked first, then every model a pack is made for,
  // then the ones whose name says nothing.
  function menuFor(packs, menu, lists) {
    const [kind] = KINDS_OF[menu];
    const drawers = drawersOf(packs, kind);
    const sure = [], unsure = [];
    for (const loader of new Set(drawers.map(d => d.loader))) {
      for (const id of lists.get(loader) ?? []) {
        const hit = drawerFor(drawers, id, loader);
        if (hit) (hit.sure ? sure : unsure).push({ id, label: hit.sure ? id : `${id} (kind unknown, drawn with ${hit.drawer.title})` });
      }
    }
    // With nothing picked the last pack draws, with its own model or, where ComfyUI lacks that
    // file, with the first one its loader lists: the menu shows whichever it is.
    const last = drawers.at(-1), able = lists.get(last?.loader) ?? [];
    const first = able.includes(last?.model) ? last.model : able[0];
    const all = [...sure, ...unsure];
    return first === undefined ? all : [all.find(c => c.id === first) ?? { id: first, label: first }, ...all.filter(c => c.id !== first)];
  }

  // ---- the game's side

  let packs = [];
  let lists = new Map();
  let read = 0;
  const pathOf = (pack, file) => `arpg-packs/${pack}/${file}`;
  const active = () => packs.some(p => p.id !== 'default' && Object.keys(p.text).some(f => f.startsWith('comfyui/')));

  // What each loader node can open, asked of ComfyUI once a minute at most.
  async function refresh(force) {
    if (!force && Date.now() - read < KEEP_MS) return;
    const paths = new Map();
    for (const kind of Object.keys(MENU_OF)) for (const d of drawersOf(packs, kind)) paths.set(d.loader, pathOf(d.pack, d.file));
    const found = await Promise.all([...paths].map(async ([loader, p]) => [loader, await arpg.game.loaderModels(p)]));
    lists = new Map(found);
    read = Date.now();
  }

  arpg.registerMod(MOD);
  arpg.onConfig(path => {
    if (!path.startsWith('arpg-packs/')) return undefined;
    const [, id, ...file] = path.split('/');
    return packs.find(p => p.id === id)?.text[file.join('/')];
  });
  arpg.onImages({
    packs(found) {
      packs = found.map(p => ({ id: p.id, text: Object.fromEntries(Object.entries(p.text)
        .filter(([f]) => f.startsWith('comfyui/') || f.startsWith('prompts/img_') || f === 'mod-info.json')) }));
      read = 0;
    },
    async file(what, kind, model) {
      if (!model || !active()) return null;
      const drawers = drawersOf(packs, kind);
      if (!drawers.some(d => d.model === model)) await refresh();
      const loader = [...lists].find(([, ids]) => ids.includes(model))?.[0];
      const drawer = drawerFor(drawers, model, loader)?.drawer;
      if (!drawer) return null;
      if (what === 'workflow') return pathOf(drawer.pack, drawer.file);
      const prompt = `prompts/img_${kind}.txt`;
      const from = [drawer.pack, 'default'].find(id => packs.find(p => p.id === id)?.text[prompt] !== undefined);
      return from ? pathOf(from, prompt) : null;
    },
    async models() {
      if (!active()) return null;
      await refresh(true);
      return [...new Set(Object.keys(KINDS_OF).flatMap(m => menuFor(packs, m, lists).map(c => c.id)))];
    },
    menu(menu, choices) {
      if (!active() || !lists.size || !choices.length) return choices;
      return menuFor(packs, menu, lists).map(c => ({ ...c, disabled: false }));
    },
  });
  arpg.imageModelsMod = { internals: { kindOf, readFlow, drawersOf, drawerFor, menuFor } };
})();
