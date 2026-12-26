// AI-Generate World from ready-made buildings, library art, and the loader hooks under them.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { PATCHES } from '../patch.mjs';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = f => fs.readFileSync(path.join(ROOT, f), 'utf8');
const plain = x => JSON.parse(JSON.stringify(x));
const patch = name => PATCHES.find(p => p.name === name);
const apply = (name, src) => {
  assert.equal([...src.matchAll(patch(name).find)].length, 1, name);
  return src.replace(patch(name).find, patch(name).replace);
};

async function load() {
  const context = vm.createContext({ console: { ...console, info() {}, error() {}, warn() {} }, Blob, setTimeout, Uint8Array });
  vm.runInContext(read('runtime/loader.js'), context);
  const arpg = context.__arpg;
  arpg.dataIndex = { 'place-packs': ['medieval', 'industrial', 'modern', 'scifi'].map(b => `${b}/places.json`) };
  arpg.loadData = async (mod, f) => f.endsWith('.json')
    ? JSON.parse(read(`examples/${mod}/data/${f}`)) : new Uint8Array(fs.readFileSync(path.join(ROOT, `examples/${mod}/data/${f}`)));
  vm.runInContext(read('examples/library-art/mod.js'), context);
  vm.runInContext(read('examples/place-packs/mod.js'), context);
  await arpg.libraryArt.loading;
  await new Promise(r => setTimeout(r, 50));
  return { arpg, context, P: arpg.placePacks.internals, packs: arpg.placePacks.packs, L: arpg.libraryArt.internals, index: arpg.libraryArt.index };
}
const ids = kept => plain(kept.pieces.map(p => p.id.split('.')[p.id.startsWith('small.') ? 1 : 0]));

test('a world is built of what its player asked for, and only then', async () => {
  const { P, packs } = await load();
  const make = (instructions, name = '') => P.worldPieces(packs, { name, instructions, maxNpcs: 20 }, 'job-1');
  const castle = make('An old castle in the middle of a large medieval city.');
  assert.equal(ids(castle)[0], 'castle');
  assert.ok(castle.pieces.length >= 6, 'the city stands round it');
  assert.deepEqual(ids(make('A lonely roadside inn.')), ['inn']);
  assert.equal(make('A research station on a moon, sci fi.').band, 'scifi');
  assert.ok(make('').pieces.length >= 5, 'an empty box is a small town');
  for (const no of ['A dungeon crawl in endless caverns', 'A ruined castle in the wastes']) assert.equal(make(no), null, no);
  assert.deepEqual(plain(castle), plain(make('An old castle in the middle of a large medieval city.')), 'the same job, the same map');
});

test('the buildings of a world never touch and stay on the map', async () => {
  const { P, packs } = await load();
  for (const text of ['castle in a city', 'a farming village', 'wild west frontier town with a saloon', 'an inn, a chapel and a smithy in a hamlet']) {
    for (const seed of ['a', 'b', 'c']) {
      const kept = P.worldPieces(packs, { name: '', instructions: text, maxNpcs: 30 }, seed);
      const box = kept.pieces.map(p => ({ at: p.at, size: packs.flatMap(k => k.places).find(b => b.id === p.id).size }));
      box.forEach((a, i) => {
        assert.ok(a.at[0] >= 0 && a.at[1] >= 0 && a.at[0] + a.size[0] <= 96 && a.at[1] + a.size[1] <= 96);
        for (const b of box.slice(i + 1)) {
          assert.ok(a.at[0] + a.size[0] < b.at[0] || b.at[0] + b.size[0] < a.at[0] || a.at[1] + a.size[1] < b.at[1] || b.at[1] + b.size[1] < a.at[1], `${text} ${seed}`);
        }
      });
    }
  }
});

test('a castle among houses is called a castle, not its grounds', async () => {
  const { P, packs } = await load();
  const names = P.worldPlan(packs, P.worldPieces(packs, { name: '', instructions: 'a castle in a city', maxNpcs: 20 }, 's'), '').regions.map(r => r.name);
  assert.ok(names.includes('Castle grounds'));
  assert.ok(names.some(n => /^Castle great hall/i.test(n)), names.join());
  assert.ok(!names.some(n => /castle castle/i.test(n)), names.join());
  assert.ok(names.includes('Townhouse grounds') && names.includes('Townhouse 2 grounds'), 'houses of some size stand in a city');
  assert.ok(names.some(n => /^Townhouse 2 shop/.test(n)) && !names.some(n => /^grounds/i.test(n)), names.join());
  assert.equal(new Set(names.map(n => n.toLowerCase())).size, names.length);
});

test('the model may lay out the open air, not cut into a building', async () => {
  const { P, packs } = await load();
  const plan = P.worldPlan(packs, P.worldPieces(packs, { name: '', instructions: 'a lonely inn' }, 's'), 'X');
  const main = plan.regions[0];
  const got = P.outdoors({
    regions: [
      { name: 'Woods', walled: true, position: [0, 0], size: [96, 8], openings: [[1, 1]] },
      { name: 'All round', position: [0, 0], size: [96, 96] },
      { name: 'Cutting', position: main.position, size: [3, 3] },
      { name: 'Outside', position: [90, 90], size: [20, 20] },
      { name: main.name, position: [0, 90], size: [4, 4] }, { name: 'Broken' }, null,
    ],
    objectTemplates: [
      { name: 'Well', size: [2, 2], positions: [[2, 2], [2, 3], [main.position[0] + 1, main.position[1] + 1], ['x']] },
      { name: 'Statue', size: [1, 1], positions: [main.position] },
    ],
  }, plan, [96, 96]);
  assert.deepEqual(plain(got.regions.map(r => [r.name, r.walled, r.openings])).map(r => r.slice(0, 2)), [['Woods', false], ['All round', false]]);
  assert.deepEqual(plain(got.things.map(t => [t.name, t.positions])), [['Well', [[2, 2]]]]);
});

test('a world through the loader: planned, read back after a restart, and finished', async () => {
  const { arpg, packs } = await load();
  const inputs = { name: 'Oak', instructions: 'a lonely inn', maxNpcs: 10 };
  const prompt = await arpg.worldStart(inputs, 'job-9', 'GAME PROMPT');
  assert.match(prompt, /^GAME PROMPT[^]*already built and furnished/);
  const saved = plain(inputs);
  const bed = /- "([^"]+)"[^\n]*, \d+ beds?/.exec(prompt)[1];
  const answer = { worldBackground: 'B', placeName: 'Oak', regions: [{ name: 'Yard', position: [0, 0], size: [9, 9] }],
    npcs: [{ name: 'Ann', isPlayer: true, position: [1, 1], schedule: [{ start: '22:00', end: '06:00', location: bed, role: 'sleep' }] }] };
  const read = await arpg.worldRead(saved, answer);
  assert.equal(read.input.worldBackground, 'B');
  assert.equal(read.input.regions[0].name, 'Yard');
  const scenario = {
    regions: read.input.regions.map((r, i) => ({ ...r, id: `s${i}` })), npcTemplates: [],
    objectTemplates: read.input.objectTemplates.map((t, i) => ({ ...t, id: `t${i}` })),
    entities: [{ id: 'player_1', type: 'player', name: 'Ann', pos: [1, 1], schedule: [{ start: '22:00', end: '06:00', location: 'Yard', role: 'sleep' }] }],
  };
  await read.build(scenario);
  assert.equal(scenario.entities.filter(e => e.type === 'player').length, 1);
  assert.equal(scenario.entities.find(e => e.type === 'player').schedule[0].location, bed);
  assert.ok(scenario.regions.some(r => r.name === 'Yard'));
  assert.ok(scenario.regions.some(r => r.pocket), 'its floors came drawn');
  assert.ok(!scenario.regions.some(r => r.takingIsTheft), 'nothing is stolen in the player\'s own inn');
  assert.equal(scenario.arpgMods.placePacks.band, 'medieval');
  assert.ok(scenario.regions.filter(r => r.name !== 'Yard').every(r => arpg.isFinished(r)));
  const own = scenario.objectTemplates.filter(t => packs.some(p => p.templates.some(x => x.sprite && x.name === t.name)));
  arpg.game.putMedia = async () => {};
  for (const t of own) assert.equal(await arpg.artFor({ type: 'sprite', ownerId: t.id, subject: plain(t), world: { arpgWorld: scenario, root: 'r' } }), true, t.name);
});

test('a world of the game\'s own is left alone', async () => {
  const { arpg } = await load();
  const inputs = { name: '', instructions: 'a dungeon crawl', arpgWorld: { mod: 'place-packs', plan: {} } };
  assert.equal(await arpg.worldStart(inputs, 'j', 'P'), 'P');
  assert.equal(inputs.arpgWorld, undefined);
  assert.equal(await arpg.worldRead(inputs, {}), null);
});

test('a model that copies the buildings back changes nothing', async () => {
  const { arpg, P, packs } = await load();
  const town = { name: '', instructions: 'a village' };
  await arpg.worldStart(town, 'j', 'P');
  const plan = P.worldPlan(packs, town.arpgWorld.plan, '');
  const copied = plan.regions.map(r => ({ name: r.name, walled: true, position: r.position, size: r.size }));
  const [a, b] = [await arpg.worldRead(town, { regions: copied }), await arpg.worldRead(town, {})];
  assert.deepEqual(plain(a.input.regions.map(r => r.name)), plain(b.input.regions.map(r => r.name)));
});

test('the free ground offered to the model is clear, and the reader keeps it', async () => {
  const { P, packs } = await load();
  for (const text of ['an old castle in a city', 'a village', 'a lonely inn']) {
    const plan = P.worldPlan(packs, P.worldPieces(packs, { name: '', instructions: text, maxNpcs: 30 }, 'k'), 'X');
    const free = plain(P.clearings(plan, [96, 96]));
    assert.ok(free.length >= 3, text);
    const kept = P.outdoors({ regions: free.map((f, i) => ({ name: `Free ${i}`, ...f })),
      objectTemplates: free.map((f, i) => ({ name: `Thing ${i}`, size: [2, 2], positions: [[f.position[0] + 1, f.position[1] + 1]] })) }, plan, [96, 96]);
    assert.deepEqual([kept.regions.length, kept.things.length], [free.length, free.length], text);
  }
});

test('art is found by what a thing is, and not by a word it shares', async () => {
  const { L, index } = await load();
  const art = (name, size, era = 'medieval') => L.find(index.objects, name, era, size)?.file.split('/').pop().replace('.webp', '') ?? null;
  assert.equal(art('Canopy bed', [2, 2]), 'bed.fourposter');
  assert.equal(art('Iron-bound chest', [1, 1]), 'chest.ironbound');
  assert.equal(art('Barrels 3', [1, 1]), 'barrel.wooden');
  assert.equal(art('Produce crate', [1, 1]), 'crate.wooden');
  assert.equal(art('Stone bench', [2, 1]), 'bench.stone');
  assert.equal(L.find(index.objects, 'Weapon rack', 'medieval', [3, 1]).times, 3);
  assert.equal(L.find(index.objects, "Captain's cot", 'medieval', [2, 1]).turn, true);
  for (const [name, size] of [['Planting bed', [3, 2]], ['Saddle rack', [2, 1]], ['Apple tree', [2, 2]], ['Iron bed frame rack', [2, 1]], ['Stone golem', [1, 1]], ['', [1, 1]]]) assert.equal(art(name, size), null, name);
  assert.equal(L.find(index.items, 'Rusty lantern', 'medieval').file, 'items/light.lantern.tin.webp');
  // an item is matched loosely: what it is counts, not how the name dresses it up
  const item = name => L.find(index.items, name, 'medieval')?.names[0] ?? null;
  for (const [name, want] of [['Folded linen shirt', 'linen shirt'], ['Red orchard apple', 'apple'], ['Leather-bound household ledger', 'ledger'],
    ['Iron household key ring', 'key ring'], ['Stolen bread crust', 'loaf of bread'], ['Sealed letter from Mirelle', 'letter'], ['Tarnished locket', 'locket']]) assert.equal(item(name), want, name);
  // but another thing is another thing, though a picture stands in for its like
  for (const name of ['Wooden rolling pin', 'Leather strap', 'Brass thimble', 'Wet pebble']) assert.equal(item(name), null, name);
  assert.equal(L.find(index.items, 'Smartphone', 'medieval'), null, 'another era');
});

test('every picture in the art index is there', async () => {
  const { index } = await load();
  for (const r of [...index.objects, ...index.items]) {
    assert.ok(fs.existsSync(path.join(ROOT, 'examples/library-art/data', r.file)), r.file);
    assert.ok(r.names.length, r.file);
  }
});

test('the image queue asks the mods once, and a redraw or a styled world is the game\'s', async () => {
  const { arpg, context } = await load();
  const put = [], landed = [];
  const world = { worldBackground: 'a medieval barony' };
  Object.assign(arpg.game, { artWorld: () => world, putMedia: async (...a) => { put.push(a); }, artLanded: k => landed.push(k) });
  const job = { ownerId: 'o1', type: 'sprite', subject: { name: 'Anvil', size: [1, 1] } };
  assert.equal(await arpg.artFor(job), true);
  assert.deepEqual([put.length, put[0].length, landed], [1, 3, ['o1/sprite']]);
  assert.equal(await arpg.artFor({ ...job, subject: { name: 'Orrery of doom', size: [5, 1] } }), false);
  assert.equal(await arpg.artFor({ ...job, type: 'portrait' }), false);
  assert.equal(await arpg.artFor({ ...job, world: { root: 'generated/1', arpgWorld: { ...world, imageSettings: { promptFormat: 'pixel art' } } } }), false);
  assert.equal(await arpg.artFor({ ...job, world: { root: 'generated/1', cancelled: true, arpgWorld: world } }), false);
  assert.equal(put.length, 1);
  const src = 'function LW(e){return e.force?Promise.resolve(!1):Promise.resolve(e.have)}';
  vm.runInContext(`${apply('art-lookup', src)};globalThis.LW=LW`, context);
  let asked = 0;
  arpg.artFor = async () => { asked++; return true; };
  assert.deepEqual([await context.LW({ have: true }), asked], [true, 0]);
  assert.deepEqual([await context.LW({ have: false }), asked], [true, 1]);
  assert.deepEqual([await context.LW({ have: false, force: true }), asked], [false, 1]);
});

test('the land beyond the map is asked for places there are buildings for', async () => {
  const { arpg } = await load();
  const text = arpg.areaPrompt('LAND', { background: 'a medieval barony' });
  assert.match(text, /^LAND[^]*village, hamlet,[^]*smithy/);
  assert.match(arpg.areaPrompt('LAND', { background: 'a space station in a galactic empire' }), /habitat|station/);
});
