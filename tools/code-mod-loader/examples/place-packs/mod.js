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
  const RICH = ['wealthy', 'rich', 'grand', 'opulent', 'lavish', 'noble', 'prosperous', 'fine', 'luxurious'];
  const POOR = ['poor', 'shabby', 'humble', 'ramshackle', 'run down', 'squalid', 'impoverished', 'meagre',
    'meager', 'crude', 'lonely', 'isolated', 'cramped'];

  const bandOf = world => arpg.eraOf(world);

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
  // A starting map brings `first`, the sorts of building its player asked for (each a list to
  // choose from), and `most`, how many buildings to stop at.
  function arrange(packs, place, band, ground, { first = null, fill = true, most: cap = 0 } = {}) {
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
    if (!first && !isSettlement(place)) {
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
    const most = cap || Math.max(3, Math.round(site[0] * site[1] / 420));
    const out = [];
    for (const group of first ?? []) {
      for (const x of group) {
        const got = put(x);
        if (!got) continue;
        out.push(got);
        trades.delete(x.b.kinds[0]);
        break;
      }
    }
    if (!fill) return out;
    const roll = rng(`${place.id}|${place.name}`);
    const line = [...trades.values()].map(x => [roll(), x]).sort((a, b) => a[0] - b[0]).map(p => p[1]);
    const big = !first?.length && place.tiles[0] >= 3 ? order(all.filter(x => x.b.kinds.includes('inn')), place)[0] : null;
    const queue = [];
    const add = list => { for (const x of list) { const got = put(x); if (got) return out.push(got); } return 0; };
    if (big) add([big]);
    // On a map of nine tiles one or two houses of some size stand among the small ones.
    if (place.tiles[0] >= 3) {
      const text = words(`${place.kind} ${place.name} ${place.summary}`);
      const urban = ['city', 'town', 'district', 'street', 'capital', 'port'].some(w => says(text, w));
      for (const kind of urban ? ['townhouse', 'townhouse'] : ['farmstead']) {
        if (out.length < most) add(order(all.filter(x => x.b.kinds.includes(kind) && !out.some(o => o.b === x.b)), place));
      }
    }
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
    return out.length >= (first?.length ? 1 : 2) ? out : [];
  }

  // ---- AI-Generate World: the starting map

  const TOWNISH = [...SETTLEMENTS, 'city', 'cities', 'street', 'streets', 'district', 'neighbourhood', 'neighborhood', 'community', 'marketplace', 'market', 'suburb'];
  // Kinds too common in a sentence to be a wish for that building.
  const WEAK = new Set(['house', 'home', 'dwelling', 'store', 'shop', 'post', 'habitat', 'estate', 'unit']);
  const WORLD_TILES = 3;

  // What the player typed as buildings: {band, first, fill, most, text}, or null when nothing in it
  // is a settlement or a building there is a pack for. An empty box is a small town, as in the game.
  function wishes(packs, inputs, seed) {
    const typed = `${inputs.name ?? ''} . ${inputs.instructions ?? ''}`;
    const text = words(typed);
    const band = arpg.eraOf({ worldBackground: typed });
    const spoilt = k => NOT_BUILT.some(w => text.includes(` ${w}${words(k)}`));
    const groups = new Map();
    for (const p of packs) {
      for (const b of p.places) {
        if (b.band !== band) continue;
        const n = Math.max(0, ...b.kinds.filter(k => !WEAK.has(k) && says(text, k) && !spoilt(k)).map(k => text.split(words(k).trimEnd()).length - 1));
        if (!n) continue;
        const key = b.kinds[0];
        if (!groups.has(key)) groups.set(key, { n, list: [] });
        groups.get(key).list.push({ pack: p, b });
      }
    }
    const like = { name: seed, kind: '', summary: typed };
    const area = g => Math.max(...g.list.map(x => x.b.size[0] * x.b.size[1]));
    const first = [...groups.values()].sort((a, b) => b.n - a.n || area(b) - area(a)).map(g => order(g.list, like));
    const town = !String(inputs.instructions ?? '').trim() || TOWNISH.some(w => says(text, w));
    if (!first.length && !town) return null;
    const people = Number(inputs.maxNpcs) || 20;
    return { band, first, fill: town, most: Math.max(first.length, Math.min(14, Math.max(5, Math.round(people / 2) + 2))), text: typed };
  }

  // The chosen buildings as [{id, at}], which is all a world has to remember.
  function worldPieces(packs, inputs, seed) {
    const w = wishes(packs, inputs, seed);
    if (!w) return null;
    const place = { id: seed, name: seed, kind: '', summary: w.text, tile: [0, 0], tiles: [WORLD_TILES, WORLD_TILES] };
    const pieces = arrange(packs, place, w.band, () => ({}), w);
    return pieces.length ? { band: w.band, pieces: pieces.map(p => ({ id: p.b.id, at: p.at })) } : null;
  }

  function worldPlan(packs, kept, name) {
    const pieces = kept.pieces.map(({ id, at }) => {
      for (const pack of packs) {
        const b = pack.places.find(x => x.id === id);
        if (b) return { pack, b, at };
      }
      throw new Error(`no building ${id} in the packs`);
    });
    return compose({ name: name || 'The Old House', tiles: [WORLD_TILES, WORLD_TILES] }, pieces, []);
  }

  const cutsInto = (a, b) => a.position[0] < b.position[0] + b.size[0] && b.position[0] < a.position[0] + a.size[0]
    && a.position[1] < b.position[1] + b.size[1] && b.position[1] < a.position[1] + a.size[1];
  const holds = (a, b) => a.position[0] <= b.position[0] && a.position[1] <= b.position[1]
    && a.position[0] + a.size[0] >= b.position[0] + b.size[0] && a.position[1] + a.size[1] >= b.position[1] + b.size[1];
  const pair = v => Array.isArray(v) && v.length >= 2 && v.slice(0, 2).every(n => Number.isFinite(Number(n))) ? [Math.round(v[0]), Math.round(v[1])] : null;

  // The open-air part of the model's answer that leaves the buildings and their doors alone.
  function outdoors(answer, plan, site) {
    const built = plan.regions.filter(r => r.level === 0);
    const inside = r => r.position[0] >= 0 && r.position[1] >= 0 && r.position[0] + r.size[0] <= site[0] && r.position[1] + r.size[1] <= site[1];
    const names = new Set(plan.regions.map(r => r.name.toLowerCase()));
    const regions = [];
    for (const r of Array.isArray(answer?.regions) ? answer.regions : []) {
      const position = pair(r?.position), size = pair(r?.size), name = String(r?.name ?? '').trim();
      if (!position || !size || size[0] < 2 || size[1] < 2 || !name || names.has(name.toLowerCase()) || regions.length >= 10) continue;
      const box = { position, size };
      if (!inside(box) || built.some(b => cutsInto(box, b) && !holds(box, b))) continue;
      names.add(name.toLowerCase());
      const { floors, openings, keyHolders, walled, wall, ...rest } = r;
      regions.push({ ...rest, name, position, size, walled: false });
    }
    const down = built.map(b => ({ position: [b.position[0] - 1, b.position[1] - 1], size: [b.size[0] + 2, b.size[1] + 2] }));
    const things = [];
    for (const t of Array.isArray(answer?.objectTemplates) ? answer.objectTemplates : []) {
      const size = pair(t?.size) ?? [1, 1], name = String(t?.name ?? '').trim();
      if (!name || size.some(n => n < 1 || n > 12) || things.length >= 16) continue;
      const positions = [];
      for (const at of Array.isArray(t.positions) ? t.positions : []) {
        const box = { position: pair(at), size };
        if (!box.position || !inside(box) || down.some(d => cutsInto(box, d)) || positions.length >= 40) continue;
        positions.push(box.position);
        down.push(box);
      }
      if (positions.length) things.push({ ...t, name, size, positions });
    }
    return { regions, things };
  }

  // The biggest rectangles of ground at least a cell clear of every building, largest first, and
  // clear of each other: models are poor at finding these for themselves.
  function clearings(plan, site, most = 7) {
    const [W, H] = site;
    const taken = new Uint8Array(W * H);
    const fill = (at, size, by) => {
      for (let y = Math.max(0, at[1] - by); y < Math.min(H, at[1] + size[1] + by); y++) {
        for (let x = Math.max(0, at[0] - by); x < Math.min(W, at[0] + size[0] + by); x++) taken[y * W + x] = 1;
      }
    };
    for (const r of plan.regions) if (r.level === 0) fill(r.position, r.size, 1);
    const out = [];
    while (out.length < most) {
      let best = null;
      const high = new Array(W).fill(0);
      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) high[x] = taken[y * W + x] ? 0 : high[x] + 1;
        for (let x = 0; x < W; x++) {
          let h = Infinity;
          for (let w = 1; x + w <= W && high[x + w - 1]; w++) {
            h = Math.min(h, high[x + w - 1]);
            if (w >= 5 && h >= 5 && w * h > (best?.area ?? 59)) best = { area: w * h, position: [x, y - h + 1], size: [w, h] };
          }
        }
      }
      if (!best) break;
      fill(best.position, best.size, 0);
      out.push({ position: best.position, size: best.size });
    }
    return out;
  }

  // Outdoor things there is art for, so a new world needs less drawing.
  const OUTDOOR_ART = {
    medieval: 'Well, Market stall table, Hay cart, Wagon, Hay bale, Barrel, Crate, Stone bench, Plank bench, Notice board, Banner stand, Basin fountain, Water trough, Hitching rail, Woodpile, Beehive, Chicken coop',
    industrial: 'Well, Hay cart, Wagon, Hay bale, Barrel, Crate, Bench, Notice board, Fountain, Water trough, Hitching rail, Woodpile, Beehive, Chicken coop',
    modern: 'Bench, Notice board, Fountain, Dumpster, Trash can, Crate, Barrel, Potted shrub',
    scifi: 'Bench, Notice board, Crate, Barrel, Potted shrub',
  };

  function worldPrompt(prompt, plan, band) {
    return `${prompt}

---
CHANGE TO THE TASK ABOVE. The buildings of this map are already built and furnished; their regions, floors and objects are final. Do not return any of them. Return the same JSON object, with "worldBackground", "placeName", "defaultTile", "weather", "npcs", "hostiles" and "populations" filled in by the rules above, and only these two lists changed:
- "regions": only new open-air regions, 3 to 8 of them, each "walled": false and with no "floors": the streets, squares, gardens, woods or water between the buildings. Use the free ground below, whole or in part, and name each for this world
- "objectTemplates": 4 to 10 kinds of outdoor object with their "positions", all of them on the free ground below, several positions each. Where they suit, use these names: ${OUTDOOR_ART[band] ?? OUTDOOR_ART.medieval}

The finished buildings (name, bottom-left cell, size):
${rowsOf(plan)}

The free ground (bottom-left cell, size):
${clearings(plan, [WORLD_TILES * CELLS, WORLD_TILES * CELLS]).map(c => `- [${c.position}] size [${c.size}]`).join('\n')}

- Every "location" and "region" is a finished building or room above, exactly as written, or one of your own open-air regions. "hostiles" and "populations" only use names that have cells
- A "position" is a cell inside a region that has cells
${bedRule(plan)}
- The player's character lives in one of these buildings unless the instructions say otherwise
- Fit each person's work to the rooms that are really there, and write as many characters as the task asks for
- Never copy a finished building or room into "regions", or furniture into "objectTemplates": the game already has them`;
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
    for (const [piece, { pack, b, at }] of pieces.entries()) {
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
      // a castle or an inn among other buildings is called that, not by its yard
      const sort = b.kinds?.[0] && /^grounds$/i.test(main.name) ? b.kinds[0][0].toUpperCase() + b.kinds[0].slice(1) : null;
      const title = whole ?? main.name;
      // the second one is "Townhouse 2", its yard "Townhouse 2 grounds"
      let label = sort;
      for (let i = 2; sort && taken.has(`${label} grounds`.toLowerCase()); i++) label = `${sort} ${i}`;
      let own = null;
      for (const r of b.regions) {
        const f = frameOf(r.position[0], r.position[1]);
        const low = r.name[0].toLowerCase() + r.name.slice(1);
        const name = r === main ? unique(whole, whole ? `${whole} grounds` : sort ? `${label} grounds` : main.name, main.name)
          : pieces.length > 1 ? unique(`${own} ${sort && low.startsWith(`${sort.toLowerCase()} `) ? low.slice(sort.length + 1) : low}`) : unique(r.name, `${title} ${low}`);
        if (r === main) own = !whole && sort ? label : name;
        const out = { ...r, id: newId('rgn'), name, position: [r.position[0] + f.dx, r.position[1] + f.dy],
          openings: (r.openings ?? []).map(o => [o[0] + f.dx, o[1] + f.dy, ...o.slice(2)]), level: f === frames[0] ? 0 : null, piece };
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

  function rowsOf(plan) {
    const rooms = bedrooms(plan);
    return plan.regions.filter(r => !/ path( \d+)?$/i.test(` ${r.name}`)).map(r => {
      const n = rooms.get(r)?.length ?? 0;
      return `- "${r.name}"${floorWord(r.level)}: ${r.level === 0 ? `[${r.position}] size [${r.size}]` : 'no cells to give'}${r.wall ? '' : ', open air'}${n ? `, ${n} bed${n > 1 ? 's' : ''}` : ''}`;
    }).join('\n');
  }

  function bedRule(plan) {
    const total = [...bedrooms(plan).values()].reduce((n, b) => n + b.length, 0);
    return `- Sleep blocks use a region with beds, no more sleepers there than its beds hold (a double bed holds two). There are ${total} beds in all: at most ${Math.max(1, Math.ceil(total * 1.5))} residents`;
  }

  // What the model is told of the finished layout, after the game's own prompt.
  function peoplePrompt(prompt, plan) {
    return `${prompt}

---
CHANGE TO THE TASK ABOVE. This place is already built and furnished; its regions, floors and objects are final. Leave out everything about regions, floors and object templates: return "regions": [] and "objectTemplates": []. Return the same JSON object with only the people and creatures filled in: "npcs", "hostiles" and "populations", by the rules above.

The finished place (name, bottom-left cell, size):
${rowsOf(plan)}

- Every "location" and "region" is one of the names above, exactly as written. "hostiles" and "populations" only use names that have cells
- A "position" is a cell inside a region above that has cells
${bedRule(plan)}
- Fit each person's work to the rooms this place really has`;
  }

  // The model's people, in a layout the game's parser can check them against.
  function readAnswer(answer, plan, site, world = false) {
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
    const own = world ? outdoors(answer, plan, site) : { regions: [], things: [] };
    return {
      ...(world ? { worldBackground: answer?.worldBackground, placeName: answer?.placeName, defaultTile: answer?.defaultTile, weather: answer?.weather } : {}),
      gridSize: site,
      regions: [...own.regions, ...ground.map(r => ({ name: r.name, walled: !!r.wall, position: r.position, size: r.size, openings: r.openings }))],
      objectTemplates: [...kinds.values(), ...own.things],
      npcs: list('npcs'), hostiles: list('hostiles'), populations: [...list('populations'), ...animals],
    };
  }

  // Puts the pack's regions and objects where the parser's stand-ins are.
  function build(scenario, answer, plan, place) {
    const real = new Map(plan.regions.map(r => [r.name.toLowerCase(), r]));
    // A starting map also has the open-air regions and outdoor things the model gave it.
    const openAir = scenario.regions.filter(r => !real.has(r.name.toLowerCase()));
    const anywhere = new Map([...openAir.map(r => [r.name.toLowerCase(), r]), ...real]);
    const stands = new Set(plan.objects.filter(o => o.level === 0).map(o => `${o.template.name}|${o.size}`)).size;
    const outside = new Set(scenario.objectTemplates.slice(stands));
    const things = scenario.entities.filter(e => e.type === 'object' && outside.has(e.objectTemplate));
    const ids = new Map();
    for (const r of scenario.regions) {
      const mine = real.get(r.name.toLowerCase());
      if (!mine) continue;
      ids.set(r.id, mine.id);
      if (r.hostile) mine.hostile = true;
    }
    const people = scenario.entities.filter(e => e.type === 'npc' || e.type === 'player');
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
      const asked = b => anywhere.get(String(b.location).trim().toLowerCase());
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
    // Nothing is stolen in the building the player sleeps in.
    const own = people.find(e => e.type === 'player')?.schedule?.find(b => b.role === 'sleep')?.location.toLowerCase();
    const home = own === undefined ? undefined : real.get(own)?.piece;
    scenario.regions = [...openAir, ...plan.regions.map(({ level, piece, ...r }) => ({ ...r, ...(owned && r.wall && !r.hostile && piece !== home ? { takingIsTheft: true } : {}) }))];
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
    scenario.objectTemplates = [...templates.values(), ...outside];
    scenario.entities = [...objects, ...things, ...people];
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
  const loading = loadPacks().then(p => { packs = p; });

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

  // One picture for an object kind: it goes in as the kind's own, so the game draws none.
  const pictures = new WeakMap();
  arpg.onArt?.(async ({ type, subject, world }) => {
    if (type !== 'sprite' || !packs || !world?.arpgMods?.placePacks) return null;
    let file = pictures.get(subject);
    if (!file) {
      // a world saved and loaded again: the kind's name in its own era says which it was
      const era = bandOf(world), name = subject.name.toLowerCase();
      for (const p of packs) {
        if (!p.places.some(b => b.band === era)) continue;
        const t = p.templates.find(x => x.sprite && x.name.toLowerCase() === name && x.size.join() === subject.size.join());
        if (t) file = `${p.dir}sprites/${t.sprite}`;
      }
    }
    return file ? new Blob([await arpg.loadData(MOD, file)], { type: 'image/webp' }) : null;
  }, { order: -10 });

  arpg.onWorld?.(MOD, {
    async start(inputs, { id, prompt }) {
      await loading;
      const kept = worldPieces(packs, inputs, String(id));
      if (!kept) return null;
      console.info(`[place-packs] new world "${inputs.name}": ${kept.pieces.map(p => p.id).join(', ')}`);
      return { prompt: worldPrompt(prompt, worldPlan(packs, kept, inputs.name), kept.band), plan: kept };
    },
    async finish(kept, answer) {
      await loading;
      return worldRead(packs, kept, answer);
    },
  });

  function worldRead(packs, kept, answer) {
    const plan = worldPlan(packs, kept, answer?.placeName);
    return {
      input: readAnswer(answer, plan, [WORLD_TILES * CELLS, WORLD_TILES * CELLS], true),
      build(scenario) {
        const art = build(scenario, answer, plan, {});
        const byId = new Map(art.map(a => [a.id, a]));
        for (const t of scenario.objectTemplates) {
          const a = byId.get(t.id);
          if (a) pictures.set(t, `${a.pack.dir}sprites/${a.sprite}`);
          if (a && t.description) arpg.markFinished(t);
        }
        const mine = new Set(plan.regions.map(r => r.id));
        for (const r of scenario.regions) if (mine.has(r.id)) arpg.markFinished(r);
        scenario.arpgMods = { ...scenario.arpgMods, placePacks: { ...scenario.arpgMods?.placePacks, band: kept.band } };
      },
    };
  }

  // What to put in the land beyond the map: places there are buildings for.
  function landPrompt(prompt, packs, band) {
    const kinds = [...new Set(packs.flatMap(p => p.places.filter(b => b.band === band).map(b => b.kinds[0])))];
    if (!kinds.length) return prompt;
    return `${prompt}

About "places": this is country people live in. Give most of the areas a place, and make at least two in three of those lived in: a village or hamlet (size_m 60 to 95), or a building of its own. For these write the "kind" with one of these words: village, hamlet, ${kinds.join(', ')}. Pick what suits the land and the story, a different kind each time. Ruins, markers, graves and camps are the exception.`;
  }
  arpg.onAreaPrompt?.((prompt, ask) => packs && !off(arpg.lastWorld) ? landPrompt(prompt, packs, areaEra(ask)) : prompt);
  const areaEra = ask => {
    const w = arpg.lastWorld;
    return w && w.worldBackground === ask.background ? bandOf(w) : arpg.eraOf({ worldBackground: ask.background });
  };

  arpg.placePacks = { get packs() { return packs; }, internals: { bandOf, wealthOf, suited, tilesFor, arrange, compose, peoplePrompt, readAnswer, build, wishes, worldPieces, worldPlan, worldPrompt, worldRead, outdoors, clearings, landPrompt } };
})();
