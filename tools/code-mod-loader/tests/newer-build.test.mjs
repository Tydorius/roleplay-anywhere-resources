// Installing on a game build the loader doesn't know: what fits goes in, the rest is reported.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { PATCHES, FEATURES, patchBundle, patchWhatMatches, patchForInstall, skippedWarnings } from '../patch.mjs';

// Shapes cut down from the real bundles, as in the other tests.
const PATHFINDER = 'function Pf(e,t,n,i,a={}){const g=i?[Math.round(t[0]),Math.round(t[1])]:t;return g}';
const PERCEPTION = 'function Lu(e,t,n,i=Tn){return un(t,n)<=i}function fA(e,t,n=Tn){return Lu(e,Be(e),t,n)}';
const REGISTRY = 'const E2={flavor_text:1};';
const CONFIG = 'function gc(e){ok||lg.warn("config",`getConfigFile before loadConfig(${e})`);return e}';
const PROMPT = 'function gp(w,l){const{head:h,sections:s,tail:t}=bp(w,l);return h}';

const patchBundleText = () => patchWhatMatches(PROMPT).text;

test('every feature names real patches, and no patch is in two', () => {
  const known = new Set(PATCHES.map(p => p.name)), seen = new Set();
  for (const n of FEATURES.flatMap(f => f.patches)) {
    assert.ok(known.has(n), n);
    assert.ok(!seen.has(n), `${n} is in two features`);
    seen.add(n);
  }
  assert.deepEqual([...known].filter(n => !seen.has(n)), []);
});

test('patches that fit are applied, and the rest are reported', () => {
  const r = patchWhatMatches(REGISTRY + CONFIG + PROMPT);
  assert.deepEqual(r.applied, ['api-registry', 'config-reader', 'gm-prompt']);
  assert.match(r.text, /__arpg\.prompt\(/);
  assert.equal(r.missed.length, PATCHES.length - 3);
});

test('a missing patch takes its group with it: perception never calls a function that isn\'t there', () => {
  const r = patchWhatMatches(PERCEPTION + PROMPT);
  assert.deepEqual(r.applied, ['gm-prompt']);
  assert.doesNotMatch(r.text, /__arpgPathOrig/);
  assert.ok(!r.missed.some(m => m.name === 'perception'), 'it fits, it just can\'t be used alone');
  assert.equal([...PATHFINDER.matchAll(PATCHES.find(p => p.name === 'pathfinder').find)].length, 1);
});

test('a patch that matches twice is left out too', () => {
  const r = patchWhatMatches(PROMPT + PROMPT.replace('gp', 'gq') + REGISTRY + CONFIG);
  assert.deepEqual(r.missed.find(m => m.name === 'gm-prompt'), { name: 'gm-prompt', hits: 2 });
  assert.deepEqual(r.applied, ['api-registry', 'config-reader']);
});

test('the strict form still names every patch that doesn\'t match', () => {
  assert.throws(() => patchBundle(REGISTRY), /patch "config-reader" matched 0 times \(expected 1\)/);
});

test('install refuses 0.18, a build nothing fits, and a result that isn\'t valid JavaScript', () => {
  assert.throws(() => patchForInstall('KI="0.18",Bg={},KC={error:0,warn:1};' + REGISTRY + CONFIG), /1\.0 and later/);
  assert.throws(() => patchForInstall(patchBundleText()), /already carries/);
  assert.throws(() => patchForInstall('const a=1;'), /none of the loader's patches fit/);
  assert.throws(() => patchForInstall(PROMPT + 'const =;'), /would not run on this game build/);
  assert.equal(patchForInstall(PROMPT).applied.length, 1);
});

test('the warnings name the patches, the features and the mods that need them', () => {
  const w = skippedWarnings(patchWhatMatches(PROMPT), {
    lorebooks: 'arpg.onPrompt(() => {})', 'library-art': 'arpg.onArt(() => null)', caller: '__arpg.addCall("x", f)',
  }).join('\n');
  assert.match(w, /api-registry/);
  assert.match(w, /GM calls and prompt files/);
  assert.match(w, /won't work, or only in part: library-art, caller/);
  assert.match(w, /expect little/);
  assert.deepEqual(skippedWarnings({ applied: PATCHES.map(p => p.name), missed: [], features: [] }), []);
});
