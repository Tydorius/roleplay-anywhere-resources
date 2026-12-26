// The place-packs mod and the loader hooks under it, on a small pack and the shipped ones.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { PATCHES, wrapData } from '../patch.mjs';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = f => fs.readFileSync(path.join(ROOT, f), 'utf8');
const DATA = path.join(ROOT, 'examples/place-packs/data');
const plain = x => JSON.parse(JSON.stringify(x));

const PACK = {
  format: 1,
  templates: [
    { name: 'Bed', size: [1, 2], forSleep: true, walkability: 0.3, description: 'A bed.', maxHp: 50, sprite: 'bed.webp' },
    { name: 'Stairs up', size: [1, 1], description: 'Steps.' }, { name: 'Stairs down', size: [1, 1], description: 'Steps.' },
    { name: 'Chest', size: [1, 1], sprite: 'chest.webp' },
  ],
  places: [
    { id: 'inn', kinds: ['inn'], band: 'medieval', wealth: 'modest', size: [40, 20],
      regions: [
        { id: 'r0', name: 'Grounds', position: [0, 0], size: [40, 20], openings: [] },
        { id: 'r1', name: 'Range', wall: 'wood', position: [2, 2], size: [10, 8], openings: [[2, 5, 'w']] },
        { id: 'r2', name: 'Taproom', wall: 'wood', position: [2, 2], size: [10, 8], openings: [[2, 5, 'w']] },
        { id: 'r3', name: 'Range upper floor', wall: 'wood', position: [44, 0], size: [10, 8], openings: [], pocket: { anchor: 'r1', level: 1 } },
        { id: 'r4', name: 'Loft', wall: 'wood', position: [44, 0], size: [10, 8], openings: [] },
      ],
      objects: [[1, 4, 4, 1, 1, 0, 1], [2, 46, 2, 1, 1, 0, 0], [0, 48, 2, 1, 2, 90, -1], [3, 6, 4, 1, 1, 0, -1]],
      animals: [{ name: 'Horses', stance: 'skittish', animationId: 'horse', homes: [{ region: 'r0', count: 2 }] }] },
    { id: 'hut', kinds: ['cottage', 'house'], band: 'medieval', wealth: 'poor', size: [8, 6],
      regions: [{ id: 'r0', name: 'Cottage', wall: 'wood', position: [0, 0], size: [8, 6], openings: [] }], objects: [[0, 2, 2, 1, 2, 0, -1]] },
    { id: 'smithy', kinds: ['smithy', 'blacksmith'], band: 'medieval', wealth: 'modest', size: [9, 6],
      regions: [{ id: 'r0', name: 'Smithy', wall: 'wood', position: [0, 0], size: [9, 6], openings: [] }], objects: [[3, 2, 2, 1, 1, 0, -1]] },
  ],
};

async function load(files = { 'a/places.json': PACK }) {
  const context = vm.createContext({ console: { ...console, info() {}, error() {}, warn() {} }, Blob, setTimeout, atob, Uint8Array });
  vm.runInContext(read('runtime/loader.js'), context);
  const arpg = context.__arpg;
  arpg.dataIndex = { 'place-packs': Object.keys(files) };
  arpg.loadData = async (_mod, f) => files[f] ?? new Uint8Array([1]);
  vm.runInContext(read('examples/place-packs/mod.js'), context);
  await new Promise(r => setTimeout(r, 10));
  return { arpg, I: arpg.placePacks.internals, packs: arpg.placePacks.packs };
}
const dry = () => ({ wet: false, path: false });
const place = (kind, tiles, more = {}) => ({ id: 'site_1', name: 'The Red Hart', kind, summary: '', tile: [3, 4], tiles: [tiles, tiles], ...more });

test('a place takes the building its kind names, and ruins and camps stay the game\'s', async () => {
  const { I, packs } = await load();
  assert.deepEqual(plain(I.arrange(packs, place('coaching inn', 2), 'medieval', dry).map(p => p.b.id)), ['inn']);
  assert.deepEqual(plain(I.arrange(packs, place("blacksmith's", 1), 'medieval', dry).map(p => p.b.id)), ['smithy']);
  for (const kind of ['ruined inn', 'hidden camp', 'stone marker', 'dinner party']) {
    assert.equal(I.arrange(packs, place(kind, 2, { name: 'X' }), 'medieval', dry).length, 0, kind);
  }
  assert.equal(I.arrange(packs, place('inn', 2), 'scifi', dry).length, 0, 'another era has none');
});

test('a building stands clear of water, or not at all', async () => {
  const { I, packs } = await load();
  const [p] = I.arrange(packs, place('inn', 2), 'medieval', x => ({ wet: x < 20, path: false }));
  assert.ok(p.at[0] > 20 && p.at[0] + 40 <= 62);
  assert.equal(I.arrange(packs, place('inn', 2), 'medieval', x => ({ wet: x === 32, path: false })).length, 0);
});

test('a place too small for its only building asks for more tiles; others keep theirs', async () => {
  const { I, packs } = await load();
  assert.equal(I.tilesFor(packs, place('inn', 1), 1, 'medieval'), 2);
  assert.equal(I.tilesFor(packs, place('smithy', 1), 1, 'medieval'), undefined);
  assert.equal(I.tilesFor(packs, place('village', 1), 1, 'medieval'), undefined);
});

test('a settlement gets several buildings that never touch', async () => {
  const { I, packs } = await load();
  const got = I.arrange(packs, place('village', 2), 'medieval', dry);
  assert.ok(got.length >= 4 && got.some(p => p.b.id === 'smithy') && got.some(p => p.b.id === 'hut'));
  for (const a of got) for (const b of got) {
    if (a === b) continue;
    assert.ok(a.at[0] + a.b.size[0] < b.at[0] || b.at[0] + b.b.size[0] < a.at[0] || a.at[1] + a.b.size[1] < b.at[1] || b.at[1] + b.b.size[1] < a.at[1]);
  }
  const plan = I.compose(place('village', 2), got, []);
  const names = plan.regions.map(r => r.name.toLowerCase());
  assert.equal(new Set(names).size, names.length);
});

test('the era comes from the scenario, or from words that outweigh the medieval ones', async () => {
  const { I } = await load();
  assert.equal(I.bandOf({ worldBackground: 'A broke barony with bathhouse steam and enchanted locks.' }), 'medieval');
  assert.equal(I.bandOf({ worldBackground: 'A starship crew between orbital colonies.' }), 'scifi');
  assert.equal(I.bandOf({ worldBackground: 'A kingdom.', arpgMods: { placePacks: { band: 'modern' } } }), 'modern');
  assert.equal(I.bandOf(undefined), 'medieval');
});

test('names the world already has are not used twice', async () => {
  const { I, packs } = await load();
  const p = place('inn', 2);
  const plan = I.compose(p, I.arrange(packs, p, 'medieval', dry), ['Taproom', 'The Red Hart']);
  assert.deepEqual(plain(plan.regions.map(r => r.name)), ['The Red Hart grounds', 'Range', 'The Red Hart taproom', 'Range upper floor', 'Loft']);
});

// What the game's parser makes of the stand-in layout: regions and people with ids of its own.
function parsed(raw) {
  const regions = raw.regions.map((r, i) => ({ id: `p${i}`, name: r.name, hostile: undefined }));
  const herd = raw.populations.map(p => ({ name: p.name, homes: [{ regionId: regions.find(r => r.name === p.region).id, count: p.count }] }));
  return { regions, objectTemplates: [], npcTemplates: herd, entities: [
    { type: 'object', id: 'x' },
    ...raw.npcs.map(n => ({ type: 'npc', name: n.name, schedule: n.schedule.map(b => ({ ...b, location: regions[0].name })) })),
    ...herd.map(t => ({ type: 'npc', name: `${t.name} 1`, npcTemplate: t, npcHome: t.homes[0].regionId })),
  ] };
}

test('through the loader: the prompt asks for people alone, and the pack\'s inn comes back', async () => {
  const { arpg } = await load();
  const stored = [];
  arpg.game.tileGround = () => ({ media: new Uint8Array(1024), paths: new Uint8Array(1024) });
  arpg.game.putMedia = async (id, type, blob) => stored.push([id, type, blob.size]);
  const world = { worldBackground: '', unbounded: { sites: [{ content: { regions: [{ name: 'Range' }] } }] }, regions: [], objectTemplates: [{ name: 'chest' }] };
  const site = place('coaching inn', 2);
  const taken = await arpg.placeStart(world, site, 'GAME PROMPT');
  assert.ok(taken.prompt.startsWith('GAME PROMPT'));
  assert.match(taken.prompt, /"Loft", upstairs: no cells to give, 1 bed\n/);
  const answer = { npcs: [{ name: 'Ada', schedule: [{ start: '22:00', end: '06:00', location: 'loft', role: 'sleep' }, { start: '06:00', end: '22:00', location: 'Taproom', role: 'work' }] }] };
  const { scenario } = await arpg.placeDone(taken, () => answer, raw => ({ scenario: parsed(raw), repairs: [] }));
  const ada = scenario.entities.find(e => e.name === 'Ada');
  assert.deepEqual(plain(ada.schedule.map(b => b.location)), ['Loft', 'Taproom'], 'the upstairs bed is kept');
  const by = new Map(scenario.regions.map(r => [r.name, r]));
  assert.equal(by.get('Range upper floor').pocket.anchor, by.get('The Red Hart range').id);
  assert.ok(!('level' in by.get('The Red Hart range')));
  const [up, down] = ['Stairs up', 'Stairs down'].map(n => scenario.entities.find(e => e.name === n));
  assert.equal(up.portal.to, down.id);
  assert.equal(down.portal.to, up.id);
  assert.ok(!scenario.entities.some(e => e.id === 'x'), 'the stand-in objects are gone');
  const horse = scenario.entities.find(e => e.npcTemplate);
  assert.equal(horse.npcHome, by.get('The Red Hart').id);
  assert.equal(horse.animationId, 'horse');
  assert.equal(scenario.objectTemplates.find(t => t.name === 'Chest').description, undefined, 'the game fills it');
  assert.deepEqual(stored.map(s => s[1]), ['sprite'], 'the bed\'s picture; the world has a chest already');
  assert.equal(stored[0][0], scenario.objectTemplates.find(t => t.name === 'Bed').id);
});

test('someone sent to sleep where no bed stands gets a bed that is free', async () => {
  const { arpg } = await load();
  arpg.game.tileGround = () => ({ media: new Uint8Array(1024), paths: new Uint8Array(1024) });
  arpg.game.putMedia = async () => {};
  const taken = await arpg.placeStart({ unbounded: {}, regions: [], objectTemplates: [] }, place('inn', 2), 'P');
  const day = where => [{ start: '22:00', end: '06:00', location: where, role: 'sleep' }, { start: '06:00', end: '22:00', location: 'Taproom', role: 'work' }];
  const { scenario } = await arpg.placeDone(taken, () => ({ npcs: [{ name: 'A', schedule: day('Taproom') }, { name: 'B', schedule: day('Taproom') }] }),
    raw => ({ scenario: parsed(raw), repairs: [] }));
  const beds = ['A', 'B'].map(n => scenario.entities.find(e => e.name === n).schedule[0].location);
  assert.equal(beds[0], 'Loft', 'the one bed');
  assert.notEqual(beds[1], 'Loft', 'which is taken now: the parser\'s own answer stays');
});

test('a layout that fails is given back to the game', async () => {
  const { arpg } = await load();
  arpg.game.tileGround = () => ({ media: new Uint8Array(1024), paths: new Uint8Array(1024) });
  const world = { unbounded: {}, regions: [], objectTemplates: [] };
  const site = place('inn', 2);
  const taken = await arpg.placeStart(world, site, 'P');
  await assert.rejects(arpg.placeDone(taken, () => ({}), () => { throw new Error('no'); }));
  assert.equal(await arpg.placeStart(world, site, 'P'), null);
  assert.equal(await arpg.placeStart({ ...world, arpgMods: { placePacks: { off: true } } }, place('inn', 2, { id: 's2' }), 'P'), null);
});

test('the small world the game checks a place in does not become the last world', async () => {
  const { arpg } = await load();
  const live = { unbounded: { sites: [{ state: 'realizing' }] } };
  arpg.tick(live);
  arpg.worldCreated({}, {}, true);
  assert.equal(arpg.lastWorld, live);
  live.unbounded.sites[0].state = 'realized';
  const preview = {};
  arpg.worldCreated(preview, {}, true);
  assert.equal(arpg.lastWorld, preview);
});

test('the place-layout patch runs the game\'s way without a mod, and the mod\'s with one', async () => {
  const src = 'async function lay(e,t,n){const i=await ask(e,t),{text:a}=await Fn().complete({task:"site_grid",messages:[{role:"user",content:i}],signal:n}),' +
    'd=[t.tiles[0]*32,t.tiles[1]*32],{scenario:r,repairs:m}=SP(Ss(a),{name:t.name,playerInst:t.summary,site:{size:d}});log.push(m);if(r.regions.some(h=>h.pocket)&&await floors(r),1)return r}';
  const patch = PATCHES.find(p => p.name === 'place-layout');
  assert.equal([...src.matchAll(patch.find)].length, 1);
  const run = async arpg => {
    const calls = [];
    const ctx = vm.createContext({ __arpg: arpg, log: [], ask: async () => 'P', floors: async () => calls.push('floors'), Ss: JSON.parse,
      Fn: () => ({ complete: async q => { calls.push(q.messages[0].content); return { text: '{"a":1}' }; } }),
      SP: raw => ({ scenario: { raw, regions: [{ pocket: {} }] }, repairs: [] }) });
    vm.runInContext(src.replace(patch.find, patch.replace), ctx);
    const r = await ctx.lay({}, { tiles: [1, 1] });
    return [calls, plain(r.raw)];
  };
  assert.deepEqual(await run(undefined), [['P', 'floors'], { a: 1 }]);
  assert.deepEqual(await run({ placeStart: async () => ({ prompt: 'MINE' }), placeDone: async (_t, json, parse) => parse({ ...json(), b: 2 }) }), [['MINE'], { a: 1, b: 2 }]);
});

test('a mod\'s data folder goes in as scripts that hand it over', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'arpg-data-'));
  try {
    fs.mkdirSync(path.join(dir, 'in/p'), { recursive: true });
    fs.writeFileSync(path.join(dir, 'in/p/a.json'), '{"x": "\u2028"}');
    fs.writeFileSync(path.join(dir, 'in/p/b.webp'), Buffer.from([0, 255, 7]));
    assert.deepEqual(wrapData(path.join(dir, 'in'), 'm', path.join(dir, 'out')), ['p/a.json', 'p/b.webp']);
    const got = {};
    const ctx = vm.createContext({ __arpg: { dataLoaded: (_m, f, b) => { got[f] = b; } } });
    for (const f of ['p/a.json', 'p/b.webp']) vm.runInContext(fs.readFileSync(path.join(dir, 'out', `${f}.js`), 'utf8'), ctx);
    assert.equal(got['p/a.json'].x, '\u2028');
    assert.deepEqual([...Buffer.from(got['p/b.webp'], 'base64')], [0, 255, 7]);
    assert.deepEqual(wrapData(path.join(dir, 'none'), 'm', dir), []);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('two asks for one data file share its script, and a missing file can be asked for again', async () => {
  const context = vm.createContext({ console, atob, Uint8Array });
  const added = [];
  context.document = { createElement: () => ({ remove() {} }), head: { append: el => added.push(el) } };
  vm.runInContext(read('runtime/loader.js'), context);
  const arpg = context.__arpg;
  const both = Promise.all([arpg.loadData('m', 'a.json'), arpg.loadData('m', 'a.json')]);
  assert.equal(added.length, 1);
  arpg.dataLoaded('m', 'a.json', { x: 1 });
  assert.deepEqual(plain(await both), [{ x: 1 }, { x: 1 }]);
  const lost = arpg.loadData('m', 'b.json');
  added[1].onerror();
  await assert.rejects(lost, /no data file b.json/);
  arpg.loadData('m', 'b.json');
  assert.equal(added.length, 3);
});

test('the shipped packs: every era loads, every sprite is there, every building can be laid out', async () => {
  const files = {};
  for (const era of ['medieval', 'industrial', 'modern', 'scifi']) {
    const pack = JSON.parse(fs.readFileSync(path.join(DATA, era, 'places.json'), 'utf8'));
    files[`${era}/places.json`] = pack;
    for (const t of pack.templates) if (t.sprite) assert.ok(fs.existsSync(path.join(DATA, era, 'sprites', t.sprite)), `${era} ${t.sprite}`);
  }
  const { I, packs } = await load(files);
  for (const p of packs) for (const b of p.places) {
    const n = Math.ceil((Math.max(...b.size) + 4) / 32);
    assert.ok(n <= 3, b.id);
    const plan = I.compose(place(b.kinds[0], n), [{ pack: p, b, at: [2, 2] }], []);
    const names = plan.regions.map(r => r.name.toLowerCase());
    assert.equal(new Set(names).size, names.length, b.id);
    assert.ok(plan.regions.every(r => !r.wall || ['wood', 'brick', 'stone', 'steel'].includes(r.wall)), b.id);
  }
});
