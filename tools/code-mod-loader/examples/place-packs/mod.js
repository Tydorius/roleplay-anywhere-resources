// Place packs: as an open world is explored, puts ready-made buildings down where the game would
// have asked its model to draw every room and chair. The model is still asked who lives there.
// Buildings come from the packs in this mod's data folder (see the README); a place no building
// suits, a ruin or a camp, stays the game's own.
(() => {
  const arpg = globalThis.__arpg;
  const MOD = 'place-packs';
  const CELLS = 32;              // a tile's cells
  const MARGIN = 2;              // free cells round a building
  const LANE = 3;                // cells between two buildings of a settlement
  const PLANE_GAP = 4;

  // ---- plain functions, no game needed (the tests call them through `internals`)

  // A small repeatable generator, so a place reloads to the same choice.
  function rng(text) {
    let h = 2166136261;
    for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
    return () => {
      h = Math.imul(h ^ (h >>> 15), 2246822507);
      h = Math.imul(h ^ (h >>> 13), 3266489909);
      return ((h ^= h >>> 16) >>> 0) / 4294967296;
    };
  }

  const words = s => ` ${String(s ?? '').toLowerCase().replace(/[’']s\b/g, '').replace(/[^a-z0-9]+/g, ' ').trim()} `;
  const says = (text, word) => text.includes(words(word)) || text.includes(`${words(word).trimEnd()}s `);

  const NOT_BUILT = ['ruin', 'ruined', 'abandoned', 'collapsed', 'burnt', 'burned', 'derelict', 'sunken',
    'overgrown', 'crumbling', 'camp', 'encampment', 'cave', 'cavern', 'grave', 'graveyard', 'cemetery'];
  const SETTLEMENTS = ['hamlet', 'village', 'town', 'township', 'settlement', 'colony', 'thorp'];
  const BANDS = {
    scifi: ['spaceship', 'starship', 'space station', 'orbital', 'android', 'hyperspace', 'galactic',
      'galaxy', 'terraformed', 'cyberpunk', 'planetary', 'spaceport', 'sci fi', 'science fiction'],
    modern: ['smartphone', 'internet', 'modern day', 'cell phone', 'highway', 'suburb', 'television',
      'present day', '21st century', '20th century', 'zombie', 'automobile', 'supermarket'],
    industrial: ['steam engine', 'steam powered', 'locomotive', 'railway', 'railroad', 'steampunk', 'victorian', 'factory', 'factories',
      'wild west', 'frontier town', 'revolver', 'telegraph', '19th century', 'saloon', 'gunslinger'],
  };
  // Words that speak for the default: another era has to outweigh them.
  const MEDIEVAL = ['medieval', 'feudal', 'baron', 'barony', 'kingdom', 'crown', 'knight', 'castle', 'duchy',
    'peasant', 'wizard', 'sorcerer', 'mage', 'elf', 'elves', 'dwarves', 'sword', 'enchanted', 'tavern'];
  const RICH = ['wealthy', 'rich', 'grand', 'opulent', 'lavish', 'noble', 'prosperous', 'fine', 'luxurious'];
  const POOR = ['poor', 'shabby', 'humble', 'ramshackle', 'run down', 'squalid', 'impoverished', 'meagre',
    'meager', 'crude', 'lonely', 'isolated', 'cramped'];

  // The era of a world: what its scenario says, else the words of its background.
  function bandOf(world) {
    const own = world?.arpgMods?.placePacks?.band;
    if (own) return own;
    const text = words(world?.worldBackground);
    let best = 'medieval', most = MEDIEVAL.filter(w => says(text, w)).length;
    for (const [band, list] of Object.entries(BANDS)) {
      const n = list.filter(w => says(text, w)).length;
      if (n > most) [best, most] = [band, n];
    }
    return best;
  }

  function wealthOf(place) {
    const text = words(`${place.kind} ${place.summary}`);
    const n = RICH.filter(w => says(text, w)).length - POOR.filter(w => says(text, w)).length;
    return n > 0 ? 'wealthy' : n < 0 ? 'poor' : 'modest';
  }

  // The buildings a place's own words ask for: the longest kind its kind (or else its name) holds.
  // The better its wealth fits, the earlier it stands in the list; ties are shuffled by the place.
  function suited(packs, place, band) {
    const kind = words(place.kind), name = words(place.name);
    if (NOT_BUILT.some(w => says(kind, w) || says(name, w))) return [];
    const all = packs.flatMap(p => p.places.filter(b => b.band === band).map(b => ({ pack: p, b })));
    for (const text of [kind, name]) {
      const scored = all.map(x => ({ ...x, n: Math.max(0, ...x.b.kinds.filter(k => says(text, k)).map(k => k.length)) }));
      const top = Math.max(0, ...scored.map(x => x.n));
      if (top) return order(scored.filter(x => x.n === top), place);
    }
    return [];
  }

  function order(list, place) {
    const roll = rng(`${place.name}|${place.kind}`);
    const tiers = ['poor', 'modest', 'wealthy', 'elite'];
    const want = tiers.indexOf(wealthOf(place));
    return list.map(x => ({ x, far: Math.abs(tiers.indexOf(x.b.wealth) - want), r: roll() }))
      .sort((a, b) => a.far - b.far || a.r - b.r).map(o => o.x);
  }

  const isSettlement = place => SETTLEMENTS.some(w => says(words(place.kind), w))
    && !NOT_BUILT.some(w => says(words(place.kind), w) || says(words(place.name), w));

  // How many tiles a side a place should have, or undefined to keep the game's number. Only a
  // place whose buildings are all too big for it grows.
  function tilesFor(packs, ask, tiles, band) {
    if (isSettlement(ask)) return undefined;
    const fits = suited(packs, ask, band).map(x => Math.ceil((Math.max(...x.b.size) + 2 * MARGIN) / CELLS));
    if (!fits.length || fits.some(n => n <= tiles)) return undefined;
    const need = Math.min(...fits);
    return need <= 3 ? need : undefined;
  }

  // The nearest spot to the middle where a building stands clear of water, roads and what is
  // already down; null when there is none.
  function spot(size, site, taken) {
    const [w, h] = size;
    const free = (x, y) => {
      for (let i = x - 1; i <= x + w; i++) for (let j = y - 1; j <= y + h; j++) if (taken(i, j)) return false;
      return true;
    };
    const cx = (site[0] - w) / 2, cy = (site[1] - h) / 2;
    const all = [];
    for (let x = MARGIN; x + w + MARGIN <= site[0]; x++) {
      for (let y = MARGIN; y + h + MARGIN <= site[1]; y++) all.push([Math.hypot(x - cx, y - cy), x, y]);
    }
    all.sort((a, b) => a[0] - b[0]);
    for (const [, x, y] of all) if (free(x, y)) return [x, y];
    return null;
  }

  // Which buildings go where: [{pack, b, at}], empty when the pack has nothing for this place.
  function arrange(packs, place, band, ground) {
    const site = [place.tiles[0] * CELLS, place.tiles[1] * CELLS];
    const blocked = new Uint8Array(site[0] * site[1]);
    for (let y = 0; y < site[1]; y++) {
      for (let x = 0; x < site[0]; x++) {
        const g = ground(x, y);
        if (g.wet || g.path) blocked[y * site[0] + x] = 1;
      }
    }
    const taken = (x, y) => x < 0 || y < 0 || x >= site[0] || y >= site[1] || !!blocked[y * site[0] + x];
    const put = x => {
      const at = spot(x.b.size, site, taken);
      if (!at) return null;
      const lane = LANE - 1;
      for (let j = at[1] - lane; j < at[1] + x.b.size[1] + lane; j++) {
        for (let i = at[0] - lane; i < at[0] + x.b.size[0] + lane; i++) {
          if (i >= 0 && j >= 0 && i < site[0] && j < site[1]) blocked[j * site[0] + i] = 1;
        }
      }
      return { ...x, at };
    };
    if (!isSettlement(place)) {
      for (const x of suited(packs, place, band)) {
        const got = put(x);
        if (got) return [got];
      }
      return [];
    }
    // A settlement: one of each trade first, then homes, while there is room and no more than the
    // ground can carry.
    const all = packs.flatMap(p => p.places.filter(b => b.band === band).map(b => ({ pack: p, b })));
    const home = x => x.b.kinds.some(k => ['cottage', 'house', 'home', 'habitat'].includes(k)) && x.b.size[0] * x.b.size[1] < 400;
    const small = x => x.b.size[0] * x.b.size[1] < 400;
    const trades = new Map();
    for (const x of order(all.filter(x => small(x) && !home(x)), place)) {
      const key = x.b.kinds[0];
      if (!trades.has(key)) trades.set(key, x);
    }
    const homes = order(all.filter(home), place);
    const most = Math.max(3, Math.round(site[0] * site[1] / 420));
    const out = [];
    const roll = rng(`${place.id}|${place.name}`);
    const line = [...trades.values()].map(x => [roll(), x]).sort((a, b) => a[0] - b[0]).map(p => p[1]);
    const big = place.tiles[0] >= 3 ? order(all.filter(x => x.b.kinds.includes('inn')), place)[0] : null;
    const queue = big ? [big] : [];
    while (line.length || homes.length) {
      if (line.length) queue.push(line.shift());
      if (homes.length) queue.push(homes[queue.length % homes.length]);
      if (queue.length >= most * 2) break;
    }
    // one tile holds a building or three: the small ones first, or the first takes it all
    if (Math.max(...place.tiles) === 1) queue.sort((x, y) => x.b.size[0] * x.b.size[1] - y.b.size[0] * y.b.size[1]);
    for (const x of queue) {
      if (out.length >= most) break;
      const got = put(x);
      if (got) out.push(got);
    }
    return out.length >= 2 ? out : [];
  }

  let serial = 0;
  const newId = kind => `${kind}_${Date.now().toString(36)}_${(serial++).toString(36)}_${Math.random().toString(36).slice(2, 6)}`;

  // The arranged buildings as one plan in the place's own cells. Region names are unique within
  // the place and against `used`, the names the world already has.
  function compose(place, pieces, used) {
    const taken = new Set([...used].map(n => n.toLowerCase()));
    const unique = (...tries) => {
      for (const n of tries) if (n && !taken.has(n.toLowerCase())) { taken.add(n.toLowerCase()); return n; }
      const base = tries[tries.length - 1];
      let i = 2;
      while (taken.has(`${base} ${i}`.toLowerCase())) i++;
      taken.add(`${base} ${i}`.toLowerCase());
      return `${base} ${i}`;
    };
    const plan = { regions: [], objects: [], animals: [] };
    let planeAt = place.tiles[0] * CELLS + PLANE_GAP;
    for (const { pack, b, at } of pieces) {
      const frames = [{ x: 0, y: 0, w: b.size[0], h: b.size[1], dx: at[0], dy: at[1] }];
      for (const r of b.regions) {
        if (!r.pocket) continue;
        frames.push({ x: r.position[0], y: r.position[1], w: r.size[0], h: r.size[1], dx: planeAt - r.position[0], dy: -r.position[1] });
        planeAt += r.size[0] + PLANE_GAP;
      }
      const frameOf = (x, y) => frames.find(f => x >= f.x && y >= f.y && x < f.x + f.w && y < f.y + f.h);
      const local = new Map();
      const main = b.regions[0];
      // one building is the place itself; in a settlement each one goes by its own name
      const whole = pieces.length === 1 ? place.name : null;
      const title = whole ?? main.name;
      let own = null;
      for (const r of b.regions) {
        const f = frameOf(r.position[0], r.position[1]);
        const low = r.name[0].toLowerCase() + r.name.slice(1);
        const name = r === main ? unique(whole, whole ? `${whole} grounds` : main.name, main.name)
          : pieces.length > 1 ? unique(`${own} ${low}`) : unique(r.name, `${title} ${low}`);
        if (r === main) own = name;
        const out = { ...r, id: newId('rgn'), name, position: [r.position[0] + f.dx, r.position[1] + f.dy],
          openings: (r.openings ?? []).map(o => [o[0] + f.dx, o[1] + f.dy, ...o.slice(2)]), level: f === frames[0] ? 0 : null };
        local.set(r.id, out);
        plan.regions.push(out);
      }
      for (const r of b.regions) {
        const out = local.get(r.id);
        if (r.pocket) {
          out.pocket = { ...r.pocket, anchor: local.get(r.pocket.anchor).id };
          out.level = r.pocket.level;
        } else if (out.level === null) {
          const f = frameOf(r.position[0], r.position[1]);
          out.level = b.regions.find(p => p.pocket && p.position[0] === f.x && p.position[1] === f.y).pocket.level;
        }
      }
      const base = plan.objects.length;
      for (const [t, x, y, w, h, rot, link] of b.objects) {
        const f = frameOf(x, y);
        plan.objects.push({ pack, template: pack.templates[t], pos: [x + f.dx, y + f.dy], size: [w, h], rot, link: link < 0 ? -1 : base + link, level: f === frames[0] ? 0 : 1 });
      }
      for (const a of b.animals ?? []) {
        for (const home of a.homes) plan.animals.push({ ...a, homes: undefined, region: local.get(home.region).name, level: a.level, count: home.count });
      }
    }
    return plan;
  }

  const floorWord = n => n === 0 ? '' : n > 0 ? (n === 1 ? ', upstairs' : `, ${n} floors up`) : ', below ground';

  // The rooms with beds in them: Map(region → its beds).
  function bedrooms(plan) {
    const beds = r => plan.objects.filter(o => o.template.forSleep && o.pos[0] >= r.position[0] && o.pos[1] >= r.position[1]
      && o.pos[0] < r.position[0] + r.size[0] && o.pos[1] < r.position[1] + r.size[1]);
    // A room holds the beds, not the shell round it; a shell of one room has the room's own cells,
    // and the room comes after it in the list.
    const inner = r => !plan.regions.some((o, i) => o !== r && o.wall
      && (o.size[0] * o.size[1] < r.size[0] * r.size[1] || i > plan.regions.indexOf(r)) && o.position[0] >= r.position[0] && o.position[1] >= r.position[1]
      && o.position[0] + o.size[0] <= r.position[0] + r.size[0] && o.position[1] + o.size[1] <= r.position[1] + r.size[1]);
    return new Map(plan.regions.filter(r => r.wall && inner(r)).map(r => [r, beds(r)]).filter(([, b]) => b.length));
  }

  // What the model is told of the finished layout, after the game's own prompt.
  function peoplePrompt(prompt, plan) {
    const rooms = bedrooms(plan);
    const rows = plan.regions.filter(r => !/ path( \d+)?$/i.test(` ${r.name}`)).map(r => {
      const n = rooms.get(r)?.length ?? 0;
      return `- "${r.name}"${floorWord(r.level)}: ${r.level === 0 ? `[${r.position}] size [${r.size}]` : 'no cells to give'}${r.wall ? '' : ', open air'}${n ? `, ${n} bed${n > 1 ? 's' : ''}` : ''}`;
    });
    const total = [...rooms.values()].reduce((n, b) => n + b.length, 0);
    return `${prompt}

---
CHANGE TO THE TASK ABOVE. This place is already built and furnished; its regions, floors and objects are final. Leave out everything about regions, floors and object templates: return "regions": [] and "objectTemplates": []. Return the same JSON object with only the people and creatures filled in: "npcs", "hostiles" and "populations", by the rules above.

The finished place (name, bottom-left cell, size):
${rows.join('\n')}

- Every "location" and "region" is one of the names above, exactly as written. "hostiles" and "populations" only use names that have cells
- A "position" is a cell inside a region above that has cells
- Sleep blocks use a region with beds, no more sleepers there than its beds hold (a double bed holds two). There are ${total} beds in all: at most ${Math.max(1, Math.ceil(total * 1.5))} residents
- Fit each person's work to the rooms this place really has`;
  }

  // The model's people, in a layout the game's parser can check them against.
  function readAnswer(answer, plan, site) {
    const ground = plan.regions.filter(r => r.level === 0);
    const kinds = new Map();
    for (const o of plan.objects) {
      if (o.level !== 0) continue;
      const key = `${o.template.name}|${o.size}`;
      if (!kinds.has(key)) kinds.set(key, { name: o.template.name, size: o.size, walkability: o.template.walkability, for_sleep: !!o.template.forSleep, positions: [] });
      kinds.get(key).positions.push(o.pos);
    }
    const list = k => Array.isArray(answer?.[k]) ? answer[k].filter(x => x && typeof x === 'object') : [];
    const animals = plan.animals.map(a => ({ name: a.name, description: a.description, physicalDescription: a.physicalDescription, gender: a.gender, stance: a.stance, level: a.level, region: a.region, count: a.count }));
    return {
      gridSize: site,
      regions: ground.map(r => ({ name: r.name, walled: !!r.wall, position: r.position, size: r.size, openings: r.openings })),
      objectTemplates: [...kinds.values()],
      npcs: list('npcs'), hostiles: list('hostiles'), populations: [...list('populations'), ...animals],
    };
  }

  // Puts the pack's regions and objects where the parser's stand-ins are.
  function build(scenario, answer, plan, place) {
    const real = new Map(plan.regions.map(r => [r.name.toLowerCase(), r]));
    const ids = new Map();
    for (const r of scenario.regions) {
      const mine = real.get(r.name.toLowerCase());
      if (!mine) continue;
      ids.set(r.id, mine.id);
      if (r.hostile) mine.hostile = true;
    }
    const people = scenario.entities.filter(e => e.type === 'npc');
    for (const e of people) if (e.npcHome) e.npcHome = ids.get(e.npcHome) ?? e.npcHome;
    for (const t of scenario.npcTemplates ?? []) {
      for (const h of t.homes ?? []) h.regionId = ids.get(h.regionId) ?? h.regionId;
      const animal = plan.animals.find(a => a.name.toLowerCase() === t.name.toLowerCase());
      if (animal?.animationId) t.animationId = animal.animationId;
    }
    for (const e of people) if (e.npcTemplate?.animationId) e.animationId = e.npcTemplate.animationId;
    // The parser only knew the ground floor, so it moved whoever sleeps or works upstairs: put them
    // back. Someone sent to sleep where there is no bed gets one that is still free, on any floor.
    const rooms = bedrooms(plan);
    const free = new Map([...rooms].map(([r, beds]) => [r, beds.reduce((n, b) => n + (Math.min(...b.size) > 1 ? 2 : 1), 0)]));
    const named = people.filter(e => !e.npcTemplate && !e.hostile);
    (answer?.npcs ?? []).filter(n => n && typeof n === 'object').forEach((n, i) => {
      const e = named[i];
      const blocks = (Array.isArray(n.schedule) ? n.schedule : []).filter(b => b && b.start && b.end && b.location);
      if (!e?.schedule || blocks.length !== e.schedule.length) return;
      let bed = null;
      const asked = b => real.get(String(b.location).trim().toLowerCase());
      if (blocks.some(b => b.role === 'sleep')) {
        const own = blocks.filter(b => b.role === 'sleep').map(asked).find(r => rooms.has(r));
        bed = own ?? [...free].find(([, n]) => n > 0)?.[0] ?? null;
        if (bed) free.set(bed, free.get(bed) - 1);
      }
      blocks.forEach((b, k) => {
        const r = b.role === 'sleep' ? bed : asked(b);
        if (r) e.schedule[k].location = r.name;
      });
    });
    const owned = place.inhabited !== false;
    scenario.regions = plan.regions.map(({ level, ...r }) => ({ ...r, ...(owned && r.wall && !r.hostile ? { takingIsTheft: true } : {}) }));
    const templates = new Map();
    const objects = plan.objects.map(o => {
      let t = templates.get(o.template.name.toLowerCase());
      if (!t) {
        const { sprite, ...rest } = o.template;
        t = { ...rest, id: newId('otpl'), size: [...rest.size] };
        templates.set(o.template.name.toLowerCase(), t);
        t.source = o;
      }
      const hp = t.maxHp ?? 50;
      return { id: newId('obj'), type: 'object', name: t.name, objectTemplate: t, pos: [...o.pos], size: [...o.size],
        hp, maxHp: hp, statusEffects: [], inventory: [], ...(o.rot ? { rot: o.rot } : {}) };
    });
    plan.objects.forEach((o, i) => { if (o.link >= 0) objects[i].portal = { to: objects[o.link].id }; });
    const art = [...templates.values()].map(t => {
      const { pack, template } = t.source;
      delete t.source;
      return template.sprite && { id: t.id, name: t.name, pack, sprite: template.sprite };
    }).filter(Boolean);
    scenario.objectTemplates = [...templates.values()];
    scenario.entities = [...objects, ...people];
    return art;
  }

  // ---- the game's side

  let packs = null;
  async function loadPacks() {
    const out = [];
    for (const file of arpg.dataFiles(MOD).filter(f => f.endsWith('places.json'))) {
      try {
        const data = await arpg.loadData(MOD, file);
        if (data.format !== 1) throw new Error(`pack format ${data.format}, not 1`);
        out.push({ dir: file.slice(0, -'places.json'.length), templates: data.templates, places: data.places });
      } catch (e) {
        console.error(`[place-packs] ${file} left out`, e);
      }
    }
    console.info(`[place-packs] ${out.reduce((n, p) => n + p.places.length, 0)} buildings in ${out.length} pack(s)`);
    return out;
  }
  // Region names in use: the game keeps a place's regions with the place while the player is away.
  const usedNames = world => [...world.regions, ...(world.unbounded.sites ?? []).flatMap(s => s.content?.regions ?? [])].map(r => r.name);
  const off = world => world?.arpgMods?.placePacks?.off === true;

  arpg.registerMod(MOD);
  loadPacks().then(p => { packs = p; });

  arpg.onPlaceSize((ask, tiles, world) => packs && !off(world) ? tilesFor(packs, ask, tiles, bandOf(world)) : undefined);

  arpg.onPlace((world, place, { prompt, ground }) => {
    if (!packs || off(world)) return undefined;
    const pieces = arrange(packs, place, bandOf(world), ground);
    if (!pieces.length) return undefined;
    const plan = compose(place, pieces, usedNames(world));
    console.info(`[place-packs] ${place.name} (${place.kind}): ${pieces.map(p => p.b.id).join(', ')}`);
    return {
      prompt: peoplePrompt(prompt, plan),
      read: answer => readAnswer(answer, plan, [place.tiles[0] * CELLS, place.tiles[1] * CELLS]),
      async build(scenario, answer) {
        const art = build(scenario, answer, plan, place);
        const have = new Set(world.objectTemplates.map(t => t.name.toLowerCase()));
        // The picture goes in before the object kind does, so the game draws none of its own.
        await Promise.all(art.filter(a => !have.has(a.name.toLowerCase())).map(async a => {
          try {
            const bytes = await arpg.loadData(MOD, `${a.pack.dir}sprites/${a.sprite}`);
            await arpg.game.putMedia(a.id, 'sprite', new Blob([bytes], { type: 'image/webp' }));
          } catch (e) {
            console.warn(`[place-packs] no picture for ${a.name}; the game draws one`, e);
          }
        }));
      },
    };
  });

  arpg.placePacks = { get packs() { return packs; }, internals: { bandOf, wealthOf, suited, tilesFor, arrange, compose, peoplePrompt, readAnswer, build } };
})();
