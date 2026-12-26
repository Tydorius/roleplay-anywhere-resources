// Library art: before the game draws an object or an item, looks for a picture of it among the
// world generator's reviewed art (this mod's data folder) and uses that. Nothing is drawn, and
// the text call that says what to draw isn't made either. What the library lacks is drawn as ever.
(() => {
  const arpg = globalThis.__arpg;
  const MOD = 'library-art';

  // ---- plain functions, no game needed (the tests call them through `internals`)

  const list = s => new Set(s.trim().split(/\s+/));
  // What something is made of has to be in the picture.
  const MADE_OF = list(`stone marble granite iron steel brass bronze copper tin pewter gold golden silver glass crystal
    wicker leather bone clay brick ceramic porcelain concrete plastic chrome wood wooden oak pine bamboo straw canvas velvet silk ice obsidian jade`);
  const WOODS = list('wood wooden oak pine elm beech ash walnut mahogany birch chestnut timber plank');
  // Words that change nothing a player would miss from above.
  const STONES = list('stone marble granite');
  const SOFT = list(`a an the old new worn small little large big great long short tall low high wide narrow heavy light simple plain rough
    sturdy fine good common basic main spare extra single double shared private guest visitor servant staff family master
    side corner wall back front north south east west upper lower left right inner outer indoor
    dusty faded scratched scarred battered polished carved cracked rickety rustic antique ornate cosy cozy neat clean dark pale
    and of with for in on personal local house home room hall public water folding camp`);
  // Whatever is in it or whoever owns it, these look the same from above.
  const ANY = list('crate barrel sack chest cot bedroll pallet stool rug trough basket vat bucket candle lantern shelf');
  // Two side by side are a longer one.
  const ROWS = list('rack shelf bookcase cabinet crate barrel sack chest locker counter');
  const BEDS = list('bed cot bedroll pallet mattress');
  // One thing, two words for it.
  const SAME = { bookshelf: 'bookcase', shelving: 'shelf', settee: 'sofa', couch: 'sofa', armoire: 'wardrobe', closet: 'wardrobe',
    trunk: 'chest', strongbox: 'chest', footlocker: 'chest', cask: 'barrel', keg: 'barrel', hogshead: 'barrel', refrigerator: 'fridge',
    carpet: 'rug', cupboard: 'cabinet', lavatory: 'toilet', washtub: 'tub', bathtub: 'tub', cooker: 'stove', hearth: 'fireplace',
    settle: 'bench', pew: 'bench', bunk: 'bunk bed', fourposter: 'four poster bed', haybale: 'hay bale', woodpile: 'wood pile',
    firewood: 'wood', trash: 'rubbish', garbage: 'rubbish', waste: 'rubbish', armour: 'armor', pc: 'computer', tv: 'television',
    pouch: 'purse', notebook: 'journal', doublet: 'tunic', rag: 'cloth scrap', skull: 'bone', medallion: 'medal', inkpot: 'inkwell' };

  // An item's own words for a piece of something: "bread crust" is bread.
  const PIECES = list(`crust heel scrap slice piece chunk strip offering portion morsel ration
    coil tin jar bundle packet bottle`);
  // Two words that are one thing: a key ring is no ring.
  const PAIRS = /\b(key ring|rolling pin|playing card|water skin|spy glass)s?\b/g;

  const single = w => w.length < 4 || /(ss|us|is)$/.test(w) ? w : /ies$/.test(w) ? `${w.slice(0, -3)}y`
    : /(sh|ch|x|ss)es$/.test(w) ? w.slice(0, -2) : /lves$/.test(w) ? `${w.slice(0, -3)}f` : /s$/.test(w) ? w.slice(0, -1)
    : /^(washing|bathing|drying|writing|cooking|brewing|sleeping)$/.test(w) ? w.slice(0, -3) : w;

  function wordsOf(text) {
    return String(text ?? '').toLowerCase().replace(/\([^)]*\)|\[[^\]]*\]/g, ' ').replace(/[’']s?\b/g, '')
      .replace(PAIRS, m => m.replace(' ', ''))
      .replace(/[^a-z]+/g, ' ').trim().split(' ').filter(Boolean).map(single)
      .flatMap(w => (SAME[w] ?? w).split(' '));
  }

  // A name as its last word and the words before it. "Bin of coal" is a coal bin.
  function parse(name) {
    const [first, ...rest] = String(name ?? '').split(/\s+(?:of|with|for|from|in|full of)\s+/i);
    const w = wordsOf(first);
    const head = w.pop() ?? '';
    return { head, mods: [...new Set([...w, ...wordsOf(rest.join(' '))])].filter(x => x !== head), all: [...new Set([...w, head, ...wordsOf(rest.join(' '))])].sort().join(' ') };
  }

  function prepare(rows) {
    return rows.map(r => ({ ...r, parsed: r.names.map(parse), seen: new Set([...r.names.flatMap(wordsOf), ...wordsOf(r.looks)]) }));
  }

  // How well a row's picture passes for `name`: 0 is not at all. An item is a small picture in a
  // list, so `loose` takes one that differs in what the name adds, at a price; the nearest wins.
  function score(ask, row, loose = false) {
    let best = 0;
    row.parsed.forEach((p, i) => {
      if (!p.head) return;
      // a row's further names may be other things its picture only stands in for
      const free = loose && (i === 0 || row.parsed[0].all.split(' ').includes(p.head));
      if (p.all === ask.all) best = Math.max(best, 100 - i);
      if (p.head !== ask.head) return;
      let n = 20 - i * 0.1;
      for (const m of ask.mods) {
        if (p.mods.includes(m)) n += 10;
        else if (MADE_OF.has(m)) {
          if (!(row.seen.has(m) || [WOODS, STONES].some(k => k.has(m) && [...k].some(w => row.seen.has(w))))) {
            if (!free) return;
            n -= 5;
          } else n += 5;
        } else if (row.seen.has(m)) n += 4;
        else if (SOFT.has(m)) n -= 1;
        else if (free || ANY.has(ask.head)) n -= 2;
        else return;
      }
      // what the picture adds that nobody asked for
      for (const m of p.mods) if (!ask.mods.includes(m)) n -= SOFT.has(m) ? 1 : MADE_OF.has(m) ? 3 : free ? 4 : 6;
      best = Math.max(best, n);
    });
    return best >= 12 ? best : 0;
  }

  // The best row for a name, in the world's era. `size` keeps an object's picture from being
  // squashed; an item has none, and is matched loosely.
  function find(rows, name, era, size = null, loose = !size) {
    const ask = parse(name);
    if (!ask.head) return null;
    const row = nearest(rows, ask, era, size, loose);
    if (row || !loose || !PIECES.has(ask.head) || !ask.mods.length) return row;
    const mods = [...ask.mods];
    return nearest(rows, { ...ask, head: mods.pop(), mods }, era, size, loose);
  }

  function nearest(rows, ask, era, size, loose) {
    let best = null, most = 0;
    for (const row of rows) {
      if (row.band ? row.band !== era : !row.bands.includes(era)) continue;
      let turn = false, times = 1;
      if (size && row.size) {
        const fits = (w, h) => Math.abs(Math.log((size[0] / size[1]) / (w / h))) <= Math.log(1.55);
        turn = !fits(...row.size);
        if (turn && ROWS.has(ask.head) && row.size[1] === size[1] && size[0] % row.size[0] === 0) {
          turn = false;
          times = size[0] / row.size[0];
        }
        if (turn && !(BEDS.has(ask.head) && fits(row.size[1], row.size[0]))) continue;
      }
      const n = score(ask, row, loose);
      if (n > most) [best, most] = [turn || times > 1 ? { ...row, turn, times } : row, n];
    }
    return best;
  }

  // ---- the game's side

  let index = null;
  const loading = arpg.loadData(MOD, 'index.json').then(data => {
    if (data.format !== 1) throw new Error(`index format ${data.format}, not 1`);
    index = { objects: prepare(data.objects), items: prepare(data.items) };
    console.info(`[library-art] ${index.objects.length} object and ${index.items.length} item pictures`);
  }).catch(e => console.error('[library-art] no pictures; the game draws everything', e));

  // Off for one world by its scenario, and for a world that was given an art style of its own.
  const off = world => world?.arpgMods?.libraryArt?.off === true || !!world?.imageSettings?.promptFormat?.trim();

  // A bed that lies the other way round, or a rack twice as long.
  async function redrawn(blob, { turn, times = 1 }) {
    const img = await createImageBitmap(blob);
    const c = turn ? new OffscreenCanvas(img.height, img.width) : new OffscreenCanvas(img.width * times, img.height);
    const g = c.getContext('2d');
    if (turn) {
      g.translate(0, img.width);
      g.rotate(-Math.PI / 2);
    }
    for (let i = 0; i < times; i++) g.drawImage(img, i * img.width, 0);
    img.close();
    return c.convertToBlob({ type: 'image/webp', quality: 0.9 });
  }

  arpg.registerMod(MOD);
  arpg.onArt(async ({ type, subject, world }) => {
    if (type !== 'sprite' && type !== 'item') return null;
    await loading;
    if (!index || !world || off(world)) return null;
    const era = arpg.eraOf(world);
    const row = type === 'sprite' ? find(index.objects, subject.name, era, subject.size) : find(index.items, subject.name, era);
    if (!row) return null;
    const bytes = await arpg.loadData(MOD, row.file);
    console.info(`[library-art] ${subject.name}: ${row.file}`);
    const blob = new Blob([bytes], { type: 'image/webp' });
    return row.turn || row.times > 1 ? redrawn(blob, row) : blob;
  });

  arpg.libraryArt = { get index() { return index; }, loading, internals: { parse, prepare, score, find } };
})();
