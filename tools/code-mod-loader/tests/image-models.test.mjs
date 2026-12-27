// Several ComfyUI image packs at once: the menus, and whose workflow and prompt a model gets.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { PATCHES } from '../patch.mjs';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const PACKS = path.join(ROOT, '../../mods/better-images/packs');
const plain = x => JSON.parse(JSON.stringify(x));
const KLEIN = 'FLUX.2-klein-9B/flux-2-klein-9b.safetensors', QWEN = 'qwen_image_2512_bf16.safetensors';
const HASSAKU = 'hassakuXLIllustrious_v34.safetensors', WAI = 'waiIllustriousSDXL_v170.safetensors', SD15 = 'dreamshaper_8.safetensors';
const LISTS = {
  UNETLoader: [KLEIN, 'LTX-2.3/ltx-2.3-22b-distilled-1.1.safetensors', 'Z-Image-Turbo/text_encoder/model-00001-of-00003.safetensors',
    'flux1-dev.safetensors', 'molKeunMix_deepcobaltV2.safetensors', 'nyaIrisAnima_base1V21.safetensors', QWEN, 'qwen_image_edit_2511_bf16.safetensors',
    'qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors'],
  CheckpointLoaderSimple: [SD15, HASSAKU, WAI],
};
const GAME = { id: 'default', text: {
  'comfyui/comfyui-workflow.json': JSON.stringify({ 1: { class_type: 'CheckpointLoaderSimple', inputs: { ckpt_name: SD15 }, _meta: { title: 'ckpt_name=MODEL' } },
    2: { class_type: 'EmptyLatentImage', inputs: { width: 512, height: 512 }, _meta: { title: 'width=WIDTH' } } }),
  ...Object.fromEntries(['sprite', 'item', 'perk', 'portrait'].map(k => [`prompts/img_${k}.txt`, `the game's own ${k}: \${DESC}`])),
} };

function pack(id, names = true) {
  const dir = path.join(PACKS, id), text = {};
  for (const f of fs.readdirSync(dir, { recursive: true })) {
    // with this ComfyUI's file names, as setup_image_mod.py leaves them
    if (/\.(json|txt)$/.test(f)) text[f.replace(/\\/g, '/')] = fs.readFileSync(path.join(dir, f), 'utf8')
      .replaceAll('"flux-2-klein-9b.safetensors"', `"${KLEIN}"`).replaceAll('qwen_image_2512_fp8_e4m3fn.safetensors', QWEN)
      .replaceAll('sd_xl_base_1.0.safetensors', names ? WAI : 'sd_xl_base_1.0.safetensors');
  }
  return [id, { text }];
}

function load(...ids) {
  const names = !ids.includes('as shipped');
  ids = ids.filter(id => id !== 'as shipped');
  const context = vm.createContext({ console: { ...console, info() {}, error() {}, warn() {} } });
  for (const f of ['runtime/loader.js', 'examples/image-models/mod.js']) vm.runInContext(fs.readFileSync(path.join(ROOT, f), 'utf8'), context);
  const arpg = context.__arpg;
  const asked = [];
  arpg.game.loaderModels = async p => {
    const loader = Object.values(JSON.parse(arpg.cfg(p, () => ''))).find(n => /MODEL/.test(n._meta?.title)).class_type;
    asked.push(loader);
    return LISTS[loader];
  };
  arpg.imagePacks(['default', ...ids], { default: GAME, ...Object.fromEntries(ids.map(id => pack(`better-images-${id}`, names)).map(([, p], i) => [ids[i], p])) });
  const menu = async kind => {
    const all = await arpg.imageModels();
    return plain(arpg.imageMenu('ComfyUI', kind, all.map(id => ({ id, label: id, disabled: false }))));
  };
  return { arpg, asked, menu, ids: async kind => (await menu(kind)).map(c => c.id) };
}

test('a menu lists what every enabled pack draws with', async () => {
  const { ids } = load('flux2-klein', 'qwen-image', 'sdxl', 'sdxl-portraits');
  for (const kind of ['portrait', 'icon', 'sprite']) {
    const got = await ids(kind);
    for (const m of [KLEIN, QWEN, HASSAKU, WAI]) assert.ok(got.includes(m), `${kind}: ${m}`);
  }
});

test('the order of the packs changes only what is used when nothing is picked', async () => {
  const a = await load('flux2-klein', 'qwen-image', 'sdxl').ids('icon');
  const b = await load('sdxl', 'qwen-image', 'flux2-klein').ids('icon');
  assert.deepEqual([...a].sort(), [...b].sort());
  assert.equal(b[0], KLEIN);
});

test('models no enabled pack is made for stay out, and an unknown one says who draws it', async () => {
  const { menu } = load('flux2-klein', 'qwen-image');
  const got = await menu('icon');
  assert.deepEqual(got.map(c => c.id), [QWEN, KLEIN, 'molKeunMix_deepcobaltV2.safetensors']);
  assert.match(got[2].label, /drawn with Better Images: Qwen/);
});

test('a pack whose own model is missing shows what the game falls back to', async () => {
  const { ids } = load('flux2-klein', 'sdxl', 'as shipped');
  assert.equal((await ids('icon'))[0], LISTS.CheckpointLoaderSimple[0]);
});

test('a portraits-only pack adds its models to portraits alone', async () => {
  const { ids } = load('flux2-klein', 'sdxl-portraits');
  assert.ok((await ids('portrait')).includes(HASSAKU));
  assert.ok((await ids('portrait')).includes(KLEIN));
  assert.ok(!(await ids('icon')).includes(HASSAKU));
  assert.ok((await ids('icon')).includes(KLEIN));
});

test('the model picked decides the workflow and the prompt', async () => {
  const { arpg } = load('flux2-klein', 'qwen-image', 'sdxl', 'sdxl-portraits');
  const of = async (kind, model) => [await arpg.imageFile('workflow', kind, model), await arpg.imageFile('prompt', kind, model)].map(p => p?.split('/')[1]);
  assert.deepEqual(await of('portrait', HASSAKU), ['sdxl-portraits', 'sdxl-portraits']);
  assert.deepEqual(await of('portrait', KLEIN), ['flux2-klein', 'flux2-klein']);
  assert.deepEqual(await of('item', KLEIN), ['flux2-klein', 'flux2-klein']);
  assert.deepEqual(await of('perk', QWEN), ['qwen-image', 'qwen-image']);
  assert.deepEqual(await of('sprite', WAI), ['sdxl', 'sdxl']);
  const file = await arpg.imageFile('workflow', 'item', KLEIN);
  assert.match(arpg.cfg(file, () => assert.fail('read from the game')), /flux2/);
  assert.match(arpg.cfg(await arpg.imageFile('prompt', 'item', KLEIN), () => ''), /\$\{DESC\}/);
});

test('nothing picked, no pack, or another image service: the game goes its own way', async () => {
  const { arpg } = load('flux2-klein', 'sdxl');
  assert.equal(await arpg.imageFile('workflow', 'item', undefined), null);
  assert.equal(await arpg.imageFile('prompt', 'item', KLEIN, 'Official'), null);
  assert.equal(await arpg.imageFile('workflow', 'item', 'gone.safetensors'), null);
  const bare = load().arpg;
  assert.equal(await bare.imageModels(), null);
  assert.equal(await bare.imageFile('workflow', 'item', SD15), null);
});

test('ComfyUI is asked once per loader, not once per picture', async () => {
  const { arpg, asked } = load('flux2-klein', 'qwen-image', 'sdxl');
  for (let i = 0; i < 5; i++) await arpg.imageFile('workflow', 'item', HASSAKU);
  assert.deepEqual([...asked].sort(), ['CheckpointLoaderSimple', 'UNETLoader']);
});

test('an unreachable ComfyUI is reported by the menu and leaves drawing to the game', async () => {
  const { arpg } = load('flux2-klein', 'sdxl');
  arpg.game.loaderModels = async () => { throw new Error('down'); };
  await assert.rejects(arpg.imageModels());
  assert.equal(await arpg.imageFile('workflow', 'item', HASSAKU), null);
});

test('the six image patches leave code that parses, on every build here', () => {
  const root = 'E:/Misc Projects/Anywhere RPG builds';
  const builds = fs.existsSync(root) ? fs.readdirSync(root).filter(d => /^1\.[\d.]+-build\d+$/.test(d)) : [];
  for (const b of builds) {
    const dir = path.join(root, b, 'resources/app/dist/assets');
    for (const f of fs.readdirSync(dir).filter(x => /^index-.*\.js$/.test(x))) {
      let src = fs.readFileSync(path.join(dir, f), 'utf8');
      if (src.length < 1e6) continue;
      for (const p of PATCHES.filter(q => q.name.startsWith('image-'))) {
        assert.equal([...src.matchAll(p.find)].length, 1, `${b} ${p.name}`);
        src = src.replace(p.find, p.replace);
      }
      execFileSync(process.execPath, ['--check', '--input-type=module', '-'], { input: src });
    }
  }
});
