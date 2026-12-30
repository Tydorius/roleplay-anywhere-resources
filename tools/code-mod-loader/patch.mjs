#!/usr/bin/env node
// Code-mod loader patcher for Anywhere RPG.
//
//   node patch.mjs status            [--game <install dir>]
//   node patch.mjs add [mods…]       [--game <install dir>]   (copy bundled mods in, then install)
//   node patch.mjs remove <mods…>    [--game <install dir>]
//   node patch.mjs pack <dir> [ids…] [--game <install dir>]   (third-party pack: replacement game
//                                    file + its config mods, layered under the loader's patches)
//   node patch.mjs pack-remove [ids…] [--game <install dir>]  (take pack mods out; no ids: all)
//   node patch.mjs install           [--game <install dir>]   (re-run after adding mods or a game update)
//   node patch.mjs uninstall         [--game <install dir>]
//
// It patches the installed renderer bundle by matching code content (never
// minified names), adds the loader and every mod in the code-mods folder
// to index.html, and keeps the untouched originals as *.arpg-orig beside them.
// Without --game it looks for the game in every Steam library.
//
// Third-party packs (SMAQ is the first) ship their own replacement game file plus
// config mods. Their file is kept as an *.arpg-pack base layered under the loader's
// patches, so both coexist: stock → pack's file → the loader's patches.

import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const EXAMPLES = path.join(HERE, 'examples');
const MARKER = '/*arpg-modloader*/';
const ORIG = '.arpg-orig';
const PACK = '.arpg-pack';
// This loader's release (README's version table), and the game version its patches were built
// against. main supports Anywhere RPG 1.0+; the 0.18 loader stays on the 0.18 branch.
const LOADER_VERSION = '2.10.0';
const TESTED = '1.8';
// memory-add only shows how to add a GM call, so "add" with no names leaves it out.
const SAMPLES = new Set(['memory-add']);
// Retired on main because Anywhere RPG 1.0 does them natively; they stay on the 0.18 branch.
// A copy left in the code-mods folder from 0.18 is skipped (it calls APIs that 2.0 removed).
export const RETIRED = new Set(['portals', 'floors', 'performance']);

// Where your code mods live; install copies them into the game. On Windows it sits beside the
// game's own mods folder, elsewhere in the usual per-user config folder.
export function defaultModsDir(platform = process.platform, env = process.env, home = os.homedir()) {
  if (platform === 'win32') return path.join(env.APPDATA ?? path.join(home, 'AppData', 'Roaming'), 'Anywhere RPG', 'code-mods');
  if (platform === 'darwin') return path.join(home, 'Library', 'Application Support', 'Anywhere RPG', 'code-mods');
  return path.join(env.XDG_CONFIG_HOME || path.join(home, '.config'), 'Anywhere RPG', 'code-mods');
}

// The game's own mods folder (config packs), where a third-party pack's mods go.
export function defaultPacksDir(platform = process.platform, env = process.env, home = os.homedir()) {
  if (platform === 'win32') return path.join(env.APPDATA ?? path.join(home, 'AppData', 'Roaming'), 'Anywhere RPG', 'mods');
  if (platform === 'darwin') return path.join(home, 'Library', 'Application Support', 'Anywhere RPG', 'mods');
  return path.join(env.XDG_CONFIG_HOME || path.join(home, '.config'), 'Anywhere RPG', 'mods');
}
const MODS_DIR = defaultModsDir();
const PACKS_DIR = defaultPacksDir();

export function sha256(text) {
  return crypto.createHash('sha256').update(text).digest('hex');
}

// Each patch: a regex that must match exactly once in the bundle, and its replacement.
export const PATCHES = [
  {
    name: 'api-registry',
    // The GM's api-call registry is the object literal whose first key is flavor_text.
    find: /const ([\w$]+)=\{flavor_text:/g,
    replace: (_m, name) => `const ${name}=(globalThis.__arpg??={}).api={flavor_text:`,
  },
  {
    name: 'config-reader',
    // The config-file getter, found by its own warning text. It is renamed and
    // wrapped so mods can add or rewrite prompt/config files.
    find: /function ([\w$]+)\(([\w$]+)\)\{([\w$]+)\|\|([\w$]+)\.warn\("config",`getConfigFile before loadConfig/g,
    replace: (_m, fn, arg, flag, log) =>
      `function ${fn}(${arg}){const __arpgH=globalThis.__arpg&&globalThis.__arpg.cfg;` +
      `return __arpgH?__arpgH(${arg},()=>__arpgCfgOrig(${arg})):__arpgCfgOrig(${arg})}` +
      `function __arpgCfgOrig(${arg}){${flag}||${log}.warn("config",\`getConfigFile before loadConfig`,
  },
  {
    name: 'world-create',
    // The scenario → world builder copies fields one by one, so extra scenario keys would be
    // lost. Its tail is `imageSettings:n.imageSettings};if(…,!editing){…new-game setup…}return world}`.
    // Hand mods the finished world and its scenario just before it returns.
    find: /imageSettings:([\w$]+)\.imageSettings\};(if\([^{}]{0,200},!([\w$]+)\)\{[^{}]{0,400}\})return ([\w$]+)\}/g,
    replace: (_m, scn, setup, flag, world) =>
      `imageSettings:${scn}.imageSettings};${setup}globalThis.__arpg&&globalThis.__arpg.worldCreated&&` +
      `globalThis.__arpg.worldCreated(${world},${scn},${flag});return ${world}}`,
  },
  {
    name: 'pathfinder',
    // The grid A* that every walk uses (GM beats, schedules, followers). Renamed and
    // wrapped so mods can route through places the grid doesn't connect.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+),([\w$]+),([\w$]+)=\{\}\)\{(?=const [\w$]+=\5\?\[Math\.round\(\3\[0\]\),Math\.round\(\3\[1\]\)\])/g,
    replace: (_m, fn, t, from, dest, ent, opts) =>
      `function ${fn}(${t},${from},${dest},${ent},${opts}={}){const __arpgH=globalThis.__arpg&&globalThis.__arpg.path;` +
      `return __arpgH?__arpgH(${t},${from},${dest},${ent},${opts},__arpgPathOrig):__arpgPathOrig(${t},${from},${dest},${ent},${opts})}` +
      `function __arpgPathOrig(${t},${from},${dest},${ent},${opts}={}){`,
  },
  {
    name: 'region-arrival',
    // "Is this cell in that region?" for arrivals and destination picking: the innermost region
    // at the cell must be that very region. Mods may also accept another piece of the same region.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+)\)\{return ([\w$]+)\(\2,\4\)===\3\}/g,
    replace: (_m, fn, t, region, cell, innermost) =>
      `function ${fn}(${t},${region},${cell}){const __arpgR=${innermost}(${t},${cell});` +
      `return __arpgR===${region}||!!(globalThis.__arpg&&globalThis.__arpg.sameRegion&&globalThis.__arpg.sameRegion(${t},__arpgR,${region}))}`,
  },
  {
    name: 'region-destination',
    // Picks a standing spot inside a region for a mover (MOVE_TO, schedules, teleports). Mods may
    // swap the region for another piece of it, such as the one nearest the mover.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+),([\w$]+)\)\{(?=const [\w$]+=new [\w$]+\(\2,\4\),[\w$]+=[\w$]+\(\2,\4\),[\w$]+=Math\.floor\(\3\.size\[0\]\/4\))/g,
    replace: (_m, fn, t, region, mover, rng) =>
      `function ${fn}(${t},${region},${mover},${rng}){` +
      `if(globalThis.__arpg&&globalThis.__arpg.pieceFor)${region}=globalThis.__arpg.pieceFor(${t},${region},${mover})??${region};`,
  },
  {
    name: 'region-same-room',
    // The GM prompt's "in the same space as the player" test compares walled rooms by identity.
    // Up to 1.6 the test is written out inside the prompt builder. 1.8 moved it into a function of
    // its own, `gz(e)`, which returns the test and also picks the prompt's nearby characters.
    find: /const ([\w$]+)=([\w$]+)\(([\w$]+),([\w$]+)\(([\w$]+)\)\),([\w$]+)=([\w$]+)=>\2\(\3,\4\(\7\)\)===\1|const ([\w$]+)=([\w$]+)\(([\w$]+),([\w$]+)\(([\w$]+\(\10\))\)\);return ([\w$]+)=>\9\(\10,\11\(\13\)\)===\8/g,
    replace: (_m, ...g) => {
      const inline = g[0] !== undefined;
      const [room, walled, t, cellOf, player] = inline ? g : g.slice(7);
      const other = inline ? g[6] : g[12];
      return `const ${room}=${walled}(${t},${cellOf}(${player}))${inline ? `,${g[5]}=` : ';return '}` +
        `${other}=>{const __arpgG=${walled}(${t},${cellOf}(${other}));` +
        `return __arpgG===${room}||!!(globalThis.__arpg&&globalThis.__arpg.sameRegion&&globalThis.__arpg.sameRegion(${t},__arpgG,${room}))}`;
    },
  },
  {
    name: 'sim-tick',
    // The start of each unpaused simulation step. 1.5 runs one call before the paused check
    // (`if(PTe(e),e.paused){…}`, which reconciles queued-action receipts); 1.0 to 1.2 have the
    // plain check. Both shapes match, and the call 1.5 makes is kept.
    find: /\.moving=!1;if\((?:([\w$]+)\(([\w$]+)\),)?([\w$]+)\.paused\)\{([\w$]+)\(\3\);return\}/g,
    replace: (_m, call, arg, world, idle) =>
      `.moving=!1;if(${call ? `${call}(${arg}),` : ''}${world}.paused){${idle}(${world});return}globalThis.__arpg&&globalThis.__arpg.tick&&globalThis.__arpg.tick(${world});`,
  },
  {
    name: 'perception',
    // The "within notice range" test (straight-line distance only) behind the player's
    // vicinity events, which NPC actions reach the GM, and the prompt's nearby lists.
    // Identified as the distance function that the player-relative wrapper right after it calls.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+),([\w$]+)=([\w$]+)\)\{return ([\w$]+)\(\3,\4\)<=\5\}(?=function [\w$]+\([\w$]+,[\w$]+,[\w$]+=\6\)\{return \1\()/g,
    // Mods see the game's answer and may change it either way. Hands them the game's own
    // path search too (__arpgPathOrig, from the pathfinder patch).
    replace: (_m, fn, t, a, b, range, def, dist) =>
      `function ${fn}(${t},${a},${b},${range}=${def}){const __arpgN=${dist}(${a},${b})<=${range};` +
      `return globalThis.__arpg&&globalThis.__arpg.perceive?globalThis.__arpg.perceive(${t},${a},${b},${range},__arpgPathOrig,__arpgN):__arpgN}`,
    // SMAQ's exploration fog edits this very test before the player-relative wrapper, keeping
    // only answers about cells the player has explored: `…<=range&&(a!==t.player||CodexWorldVisible(t,b))`.
    // The fog answer becomes the seed our hooks start from, so both compose.
    foreignFind: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+),([\w$]+)=([\w$]+)\)\{return ([\w$]+)\(\3,\4\)<=\5&&\(\3!==\2\.player\|\|CodexWorldVisible\(\2,\4\)\)\}(?=function [\w$]+\([\w$]+,[\w$]+,[\w$]+=\6\)\{return \1\()/g,
    foreignReplace: (_m, fn, t, a, b, range, def, dist) =>
      `function ${fn}(${t},${a},${b},${range}=${def}){const __arpgN=${dist}(${a},${b})<=${range}&&(${a}!==${t}.player||CodexWorldVisible(${t},${b}));` +
      `return globalThis.__arpg&&globalThis.__arpg.perceive?globalThis.__arpg.perceive(${t},${a},${b},${range},__arpgPathOrig,__arpgN):__arpgN}`,
  },
  {
    name: 'line-of-sight',
    // 1.0 stealth's line-of-sight test: a grid walk from one continuous point to another that
    // walls and shut doors stop (open doorways, bars and gates don't). Identified as the
    // boolean wrapper over the walk function it names.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+)\)\{return ([\w$]+)\(\2,\3,\4\)>=1\}(?=function \5\([\w$]+,[\w$]+,\{walls:[\w$]+,shut:[\w$]+\}\))/g,
    // Mods get the test itself, as __arpg.game.lineClear (see the loader's lineOfSight).
    replace: (_m, fn) =>
      `globalThis.__arpg&&globalThis.__arpg.game&&(globalThis.__arpg.game.lineClear=${fn});${_m}`,
  },
  {
    name: 'sight-blockers',
    // The blockers that test takes: the world's wall regions plus the door edges nobody is
    // holding open. Identified by its scan of the world's entities for shut, sight-blocking
    // doors (bars and gates are see-through). 1.8 adds every edge of a door wider than one cell,
    // in a nested loop where 1.6 had a `continue`; both shapes match.
    find: /function ([\w$]+)\(([\w$]+)\)\{const ([\w$]+)=new Set;for\(const ([\w$]+) of \2\.entities\)(?:\{if\(![\w$]+\(\4\)\|\|\4\.dead\|\|![\w$]+\[\4\.objectTemplate\.door\]\|\|[\w$]+\(\2,\4\)\)continue;|if\(!\(![\w$]+\(\4\)\|\|\4\.dead\|\|![\w$]+\[\4\.objectTemplate\.door\]\|\|[\w$]+\(\2,\4\)\)\)for\()(?=[^]{0,120}?return\{walls:[\w$]+\(\2\),shut:\3\}\})/g,
    // Mods get the builder, as __arpg.game.sightBlockers (see the loader's sightBlockers).
    replace: (_m, fn) =>
      `globalThis.__arpg&&globalThis.__arpg.game&&(globalThis.__arpg.game.sightBlockers=${fn});${_m}`,
  },
  {
    name: 'gm-prompt',
    // Where the GM prompt's head/sections/tail are built, from the world and the context limits
    // in force. Mods may add sections. The game rebuilds the prompt with lower limits while it is
    // over the character budget, so this runs once per attempt.
    // 1.6 passes the builder a third argument (n, default null); it is carried through untouched.
    find: /const\{head:([\w$]+),sections:([\w$]+),tail:([\w$]+)\}=([\w$]+)\(([\w$]+),([\w$]+)(?:,([\w$]+))?\)/g,
    replace: (_m, head, sections, tail, build, world, limits, extra) => {
      const call = `${build}(${world},${limits}${extra ? ',' + extra : ''})`;
      return `const{head:${head},sections:${sections},tail:${tail}}=` +
        `(globalThis.__arpg&&globalThis.__arpg.prompt?globalThis.__arpg.prompt(${call},${world},${limits}):${call})`;
    },
  },
  {
    name: 'liquid-canvas',
    // The liquid overlay painter (one 32×32-cell chunk of water and roads, plus a 2-cell margin).
    // It paints two canvases — the colour layer and a flow map (R/G = flow, B = liquid kind) —
    // then blurs a cropped copy of each into the tile. Right before that blur, mods get both
    // canvases and may override the blur radius (the closure that crops is rewritten to read a
    // local set from the hook's return instead of the game's constant).
    find: /build\(([\w$]+),([\w$]+),([\w$]+)\)\{const ([\w$]+)=([\w$]+)\+([\w$]+)\*2,([\w$]+)=\(\)=>\{[^{}]*\},([\w$]+)=\7\(\),([\w$]+)=\7\(\);([^]{0,1500}?)const ([\w$]+)=([\w$]+)=>\{const ([\w$]+)=document\.createElement\("canvas"\);\13\.width=\13\.height=\5\*([\w$]+);const ([\w$]+)=\13\.getContext\("2d"\);return \15\.filter=`blur\(\$\{([\w$]+)\}px\)`,\15\.drawImage\(\12\.canvas,-\6\*\14,-\6\*\14\),\13\},([\w$]+)=`terrain-overlay:/g,
    replace: (_m, t, n, i, o, cells, margin, mk, color, flow, mid, blurFn, src, f, px, v, blur, key) =>
      `build(${t},${n},${i}){const ${o}=${cells}+${margin}*2,${mk}=()=>{const __arpgCv=document.createElement("canvas");` +
      `return __arpgCv.width=__arpgCv.height=${o}*${px},__arpgCv.getContext("2d")},${color}=${mk}(),${flow}=${mk}();${mid}` +
      `const __arpgB=globalThis.__arpg&&globalThis.__arpg.liquidCanvas` +
      `?globalThis.__arpg.liquidCanvas({color:${color},flow:${flow},cellPx:${px},margin:${margin},chunkCells:${cells},chunk:${n},unbounded:${t},blur:${blur}})??${blur}:${blur};` +
      `const ${blurFn}=${src}=>{const ${f}=document.createElement("canvas");${f}.width=${f}.height=${cells}*${px};` +
      `const ${v}=${f}.getContext("2d");return ${v}.filter=\`blur(\${__arpgB}px)\`,` +
      `${v}.drawImage(${src}.canvas,-${margin}*${px},-${margin}*${px}),${f}},${key}=\`terrain-overlay:`,
  },
  {
    name: 'ground-fade',
    // The region ground fade, in the scene's groundOwners(): each region's ground art is faded
    // at its edges with a cached Float32Array of vertex alphas. Mods may replace that array
    // (the same mask must always return the same array, or the ground is refilled every sync).
    find: /fade:([\w$]+)\?([\w$]+)\(\1,([\w$]+)\.size\):null,alpha:/g,
    replace: (_m, mask, fade, region) =>
      `fade:${mask}?(globalThis.__arpg&&globalThis.__arpg.groundFade` +
      `?globalThis.__arpg.groundFade(${region},${mask},${fade}(${mask},${region}.size))` +
      `:${fade}(${mask},${region}.size)):null,alpha:`,
  },
  {
    name: 'wall-regions',
    // The wall-edge builder every wall-drawing path uses (the ground, buildWalls,
    // buildTexturedWalls, wall-caster shadows, door info and the minimap): each walled
    // region's openings decide which edges are drawn. The simulation never calls it, so a
    // mod may rewrite the region list first (drop an opening and its wall is drawn whole) —
    // that changes what is drawn, never where anyone can walk.
    find: /function ([\w$]+)\(([\w$]+)\)\{(?=const [\w$]+=new Map,[\w$]+=new Map,[\w$]+=new Map,[\w$]+=new Map,[\w$]+=new Map\(\2\.map\()/g,
    replace: (_m, fn, regions) =>
      `function ${fn}(${regions}){` +
      `${regions}=globalThis.__arpg&&globalThis.__arpg.wallRegions?globalThis.__arpg.wallRegions(${regions}):${regions};`,
  },
  {
    name: 'entity-hidden',
    // The scene's per-entity sprite sync. Its off-screen test hides the container, the overhead
    // label, both shadows and the light, then skips the entity. Mods may take an entity off
    // screen the same way, per world (identified by the camera-rect cull that ends at the
    // entity's own light sync).
    find: /if\(([\w$]+)\+([\w$]+)<([\w$]+)\.x\|\|\1-\2>\3\.right\|\|([\w$]+)\+([\w$]+)<\3\.y\|\|\4-\5>\3\.bottom\)\{([^]{0,250}?this\.syncEntityLight\(([\w$]+),\1,\4\))/g,
    replace: (_m, x, halfW, rect, y, halfH, culled, ent) =>
      `if(${x}+${halfW}<${rect}.x||${x}-${halfW}>${rect}.right||${y}+${halfH}<${rect}.y||${y}-${halfH}>${rect}.bottom` +
      `||globalThis.__arpg&&globalThis.__arpg.hidden(this.world,${ent})){${culled}`,
  },
  {
    name: 'pointer-hits',
    // The pointer hit test behind hover, click, select and the context menu: the scene's
    // entities that its own hidden (ghosted) test skips. Mods hide an entity from the pointer
    // the same way.
    find: /for\(const ([\w$]+) of this\.world\.entities\)\{if\(([\w$]+)\(this\.world,\1\)\)continue;/g,
    replace: (_m, ent, ghosted) =>
      `for(const ${ent} of this.world.entities){` +
      `if(${ghosted}(this.world,${ent})||globalThis.__arpg&&globalThis.__arpg.hidden(this.world,${ent}))continue;`,
    // SMAQ's fog also hides unexplored entities from the pointer: `…||!CodexWorldVisible(this.world,g))continue;`.
    // The two conditions stack — an entity needs to pass both to stay hoverable.
    foreignFind: /for\(const ([\w$]+) of this\.world\.entities\)\{if\(([\w$]+)\(this\.world,\1\)\|\|!CodexWorldVisible\(this\.world,\1\)\)continue;/g,
    foreignReplace: (_m, ent, ghosted) =>
      `for(const ${ent} of this.world.entities){` +
      `if(${ghosted}(this.world,${ent})||!CodexWorldVisible(this.world,${ent})||globalThis.__arpg&&globalThis.__arpg.hidden(this.world,${ent}))continue;`,
  },
  {
    name: 'door-list',
    // The shared list of doors that may stop someone: only locked doors reach it. A mod may
    // gate more doors onto the list (they then reach the per-walker pass test and, shut, the
    // sight blockers). Identified as the door push in the world's region/entity scan, anchored
    // on its function's head to capture the world.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+),([\w$]+)\)\{([^]{0,450}?)if\(\(([\w$]+)=([\w$]+)\.objectTemplate\)!=null&&\7\.door\)\{([\w$]+)\(\8,"locked"\)&&([\w$]+)\.doors\.push\(\8\);continue\}/g,
    replace: (_m, fn, world, b, c, d, mid, tpl, ent, locked, cache) =>
      `function ${fn}(${world},${b},${c},${d}){${mid}` +
      `if((${tpl}=${ent}.objectTemplate)!=null&&${tpl}.door){` +
      `(${locked}(${ent},"locked")||globalThis.__arpg&&globalThis.__arpg.doorGated(${world},${ent}))&&${cache}.doors.push(${ent});continue}`,
  },
  {
    name: 'door-pass-nav',
    // The per-walker door pass test at the end of the movement grid builder: every door on the
    // shared list whose key the walker doesn't hold becomes a shut door (a blocked edge) for
    // that walker. Mods get the same say per walker; the game's own key test is handed in as a
    // callback. Identified by its scan of the shared door list into this.shutDoors.
    find: /([\w$]+)&&(!?[\w$]+)\)\{const ([\w$]+)=([\w$]+)\(\1\);for\(const ([\w$]+) of ([\w$]+)\.doors\)([\w$]+)\(([\w$]+),\3,\5\)\|\|this\.shutDoors\.push\(\5\)\}/g,
    replace: (_m, walker, notFlag, keys, keysOf, door, cache, keyOpens, world) =>
      `${walker}&&${notFlag}){const ${keys}=${keysOf}(${walker});` +
      `for(const ${door} of ${cache}.doors)` +
      `(globalThis.__arpg?globalThis.__arpg.doorPasses(${world},${door},${walker},()=>${keyOpens}(${world},${keys},${door})):${keyOpens}(${world},${keys},${door}))` +
      `||this.shutDoors.push(${door})}`,
  },
  {
    name: 'door-pass-swing',
    // The door swing test: does person `n` hold door `t` open? A door nobody holds open blocks
    // sight and passage through its doorway. Shares the doorPasses dispatcher with
    // door-pass-nav, so a mod's per-walker answer covers walking and swing alike. Identified by
    // its person guard head and locked-or-key tail.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+)\)\{if\(\4\.dead\|\|\4\.type!=="npc"&&\4\.type!=="player"\)return!1;([^]{0,600}?)return!([\w$]+)\(\3,"locked"\)\|\|([\w$]+)\(\2,([\w$]+)\(\4\),\3\)\}/g,
    replace: (_m, fn, world, door, person, mid, locked, keyOpens, keysOf) =>
      `function ${fn}(${world},${door},${person}){` +
      `if(${person}.dead||${person}.type!=="npc"&&${person}.type!=="player")return!1;${mid}` +
      `return globalThis.__arpg?globalThis.__arpg.doorPasses(${world},${door},${person},()=>${keyOpens}(${world},${keysOf}(${person}),${door}))` +
      `:!${locked}(${door},"locked")||${keyOpens}(${world},${keysOf}(${person}),${door})}`,
  },
  {
    name: 'gm-doorways',
    // The GM's doorway list (each doorway its crossings, room and door entities), behind the
    // GM prompt's door details. Mods may drop a doorway from it. Identified by the build call
    // ahead of the near-doorway distance filter.
    find: /let ([\w$]+)=([\w$]+)\(([\w$]+),([\w$]+),([\w$]+)\);(?=[\w$]+\|\|\(\1=\1\.filter\([\w$]+=>[\w$]+\([\w$]+\.crossings\[0\]\.cell,[\w$]+\)<=)/g,
    replace: (_m, list, build, world, who, rooms) =>
      `let ${list}=${build}(${world},${who},${rooms});` +
      `if(globalThis.__arpg)${list}=${list}.filter(d=>globalThis.__arpg.doorwayShown(${world},d));`,
  },
  {
    name: 'place-size',
    // An open world turns "a farm some 60 m across, over there" into a stub of 1 to 3 tiles on a
    // side. Mods see the ask and may give the place more tiles.
    find: /(\.summary&&\(([\w$]+)\.summary=([\w$]+)\.summary\),\2;const [\w$]+=)([\w$]+\(\3\.sizeM\))/g,
    replace: (_m, head, _known, ask, size) =>
      `${head}(globalThis.__arpg&&globalThis.__arpg.placeSize?globalThis.__arpg.placeSize(${ask},${size}):${size})`,
  },
  {
    name: 'place-layout',
    // The call that lays a place out when the player comes near: prompt, answer, parser. A mod
    // may take the place over: its own prompt goes out, it reads the answer before the game's
    // parser does, and it rewrites the parsed place. The game's floor-plan call is skipped for
    // such a place, whose storeys come drawn.
    find: /const ([\w$]+)=await ([\w$]+)\(([\w$]+),([\w$]+)\),\{text:([\w$]+)\}=await ([\w$]+)\(\)\.complete\(\{task:"site_grid",messages:\[\{role:"user",content:\1\}\]([^{}]*)\}\),([\w$]+)=\[([^;]{0,60})\],\{scenario:([\w$]+),repairs:([\w$]+)\}=([\w$]+)\(([\w$]+)\(\5\),(\{name:\4\.name,playerInst:\4\.summary,site:\{size:\8\}\})\);([^]{0,160}?)\10\.regions\.some\(([\w$]+)=>\16\.pocket\)&&await/g,
    replace: (_m, prompt, ask, world, place, text, client, rest, size, tiles, scn, reps, parse, json, opts, mid, r) =>
      `const ${prompt}=await ${ask}(${world},${place}),` +
      `__arpgP=globalThis.__arpg&&globalThis.__arpg.placeStart?await globalThis.__arpg.placeStart(${world},${place},${prompt}):null,` +
      `{text:${text}}=await ${client}().complete({task:"site_grid",messages:[{role:"user",content:__arpgP?__arpgP.prompt:${prompt}}]${rest}}),` +
      `${size}=[${tiles}],{scenario:${scn},repairs:${reps}}=__arpgP?` +
      `await globalThis.__arpg.placeDone(__arpgP,()=>${json}(${text}),__arpgJ=>${parse}(__arpgJ,${opts})):` +
      `${parse}(${json}(${text}),${opts});${mid}!__arpgP&&${scn}.regions.some(${r}=>${r}.pocket)&&await`,
    // SMAQ sends the call to the text service picked for terrain; that choice is kept.
    foreignFind: /const terrainService=CodexTerrainService\(\),([\w$]+)=await ([\w$]+)\(([\w$]+),([\w$]+)\),\{text:([\w$]+)\}=await\(terrainService\?\?([\w$]+)\(\)\)\.complete\(\{task:"site_grid",messages:\[\{role:"user",content:\1\}\]([^{}]*)\}\),([\w$]+)=\[([^;]{0,60})\],\{scenario:([\w$]+),repairs:([\w$]+)\}=([\w$]+)\(([\w$]+)\(\5\),(\{name:\4\.name,playerInst:\4\.summary,site:\{size:\8\}\})\);([^]{0,160}?)\10\.regions\.some\(([\w$]+)=>\16\.pocket\)&&await/g,
    foreignReplace: (_m, prompt, ask, world, place, text, client, rest, size, tiles, scn, reps, parse, json, opts, mid, r) =>
      `const terrainService=CodexTerrainService(),${prompt}=await ${ask}(${world},${place}),` +
      `__arpgP=globalThis.__arpg&&globalThis.__arpg.placeStart?await globalThis.__arpg.placeStart(${world},${place},${prompt}):null,` +
      `{text:${text}}=await(terrainService??${client}()).complete({task:"site_grid",messages:[{role:"user",content:__arpgP?__arpgP.prompt:${prompt}}]${rest}}),` +
      `${size}=[${tiles}],{scenario:${scn},repairs:${reps}}=__arpgP?` +
      `await globalThis.__arpg.placeDone(__arpgP,()=>${json}(${text}),__arpgJ=>${parse}(__arpgJ,${opts})):` +
      `${parse}(${json}(${text}),${opts});${mid}!__arpgP&&${scn}.regions.some(${r}=>${r}.pocket)&&await`,
  },
  {
    name: 'place-ground',
    // The terrain sampler, caught where the game lists what lies on a place's ground (which it
    // does for every place's prompt, before `placeStart`): 32×32 cells a tile, `media[y*32+x]`
    // non-zero on liquid, `paths` on roads.
    find: /const ([\w$]+)=([\w$]+)\(([\w$]+),\[([\w$]+)\.tile\[0\]\+([\w$]+),\4\.tile\[1\]\+([\w$]+)\]\)(?=;for\(let ([\w$]+)=0;\7<[\w$]+;\7\+\+\)for\(let ([\w$]+)=0;\8<[\w$]+;\8\+\+\)\{const [\w$]+=\1\.media\[\7\*[\w$]+\+\8\];if\(![\w$]+\)continue;const\[)/g,
    replace: (_m, out, fn, land, place, x, y) =>
      `const ${out}=((globalThis.__arpg??={}).game??={},globalThis.__arpg.game.tileGround=${fn})(${land},[${place}.tile[0]+${x},${place}.tile[1]+${y}])`,
  },
  {
    name: 'media-store',
    // The writer of a world's own pictures (sprites, portraits, icons). The image queue draws
    // nothing for an owner whose picture is already there.
    find: /async function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+),([\w$]+)=([\w$]+)\)\{(?=const ([\w$]+)=([\w$]+)\(\5,\2\),([\w$]+)=([\w$]+)\(\2,\3\);for\(const)/g,
    replace: (_m, fn, owner, type, blob, root, def) =>
      `((globalThis.__arpg??={}).game??={}).putMedia=${fn};async function ${fn}(${owner},${type},${blob},${root}=${def}){`,
  },
  {
    name: 'art-lookup',
    // The image queue's "is this picture there already?", asked before anything is drawn (or
    // written up to be drawn). A mod may put a picture there instead. A redraw the player asked
    // for (`force`) never comes here.
    find: /function ([\w$]+)\(([\w$]+)\)\{return \2\.force\?Promise\.resolve\(!1\):/g,
    replace: (_m, fn, job) =>
      `function ${fn}(${job}){return globalThis.__arpg&&globalThis.__arpg.artFor&&!${job}.force?` +
      `${fn}__arpg(${job}).then(h=>h||globalThis.__arpg.artFor(${job})):${fn}__arpg(${job})}` +
      `function ${fn}__arpg(${job}){return ${job}.force?Promise.resolve(!1):`,
  },
  {
    name: 'art-world',
    // The open world the queue draws for, and the call that tells the screen a picture landed.
    find: /function ([\w$]+)\(([\w$]+)\)\{([\w$]+)=\2,([\w$]+)\(\2\)\}(?=function \4\([\w$]+,[\w$]+\)\{for\(const ([\w$]+) of [\w$]+\([\w$]+,!![\w$]+\)\)[\w$]+\(\5,\{world:)/g,
    replace: (m, _fn, _arg, world) => `((globalThis.__arpg??={}).game??={}).artWorld=()=>${world};${m}`,
  },
  {
    name: 'art-landed',
    find: /function ([\w$]+)\(([\w$]+)\)\{for\(const ([\w$]+) of [\w$]+\)\3\(\2\)\}(?=function [\w$]+\(([\w$]+),([\w$]+)\)\{(?:[\w$]+\.delete\([\w$]+\(\4,\5\)\),[\w$]+\(\),)?\1\()/g,
    replace: (m, fn) => `((globalThis.__arpg??={}).game??={}).artLanded=${fn};${m}`,
  },
  {
    name: 'art-job',
    // A generated world's art job knows its folder and image settings; mods also need the world.
    find: /\{root:([\w$]+),settings:([\w$]+)\.imageSettings,/g,
    replace: (_m, root, world) => `{root:${root},arpgWorld:${world},settings:${world}.imageSettings,`,
  },
  {
    name: 'world-map',
    // "AI-Generate World": the call that draws the starting map. A mod may send its own prompt.
    find: /async function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+)\)\{((?:(?!async function)[^]){0,900}?)task:"world_grid",messages:\[\{role:"user",content:([\w$]+)\}\]/g,
    replace: (_m, fn, inputs, count, opts, body, prompt) =>
      `async function ${fn}(${inputs},${count},${opts}){${body}task:"world_grid",messages:[{role:"user",content:` +
      `globalThis.__arpg&&globalThis.__arpg.worldStart?await globalThis.__arpg.worldStart(${inputs},${opts}.job&&${opts}.job.id,${prompt}):${prompt}}]`,
  },
  {
    name: 'world-parse',
    // The same world, answer in hand: parser, then the floor-plan call. A world a mod planned is
    // read and finished by that mod, and its storeys come drawn.
    find: /const ([\w$]+)=([\w$]+)\(([\w$]+)\),\{scenario:([\w$]+),repairs:([\w$]+)\}=([\w$]+)\(\1,(\{name:([\w$]+)\.name\.trim\(\)\|\|"New World"[^{}]*\})\);([^]{0,220}?)(\4\.regions\.some\(([\w$]+)=>\11\.pocket\)&&\([^;]{0,90}phase\.floors"\)\),await [\w$]+\(\4,[\w$]+\)\)),/g,
    replace: (_m, ans, json, text, scn, reps, parse, opts, inputs, mid, floors) =>
      `const ${ans}=${json}(${text}),__arpgW=globalThis.__arpg&&globalThis.__arpg.worldRead?await globalThis.__arpg.worldRead(${inputs},${ans}):null,` +
      `{scenario:${scn},repairs:${reps}}=${parse}(__arpgW?__arpgW.input:${ans},${opts});${mid}` +
      `(__arpgW?await __arpgW.build(${scn}):${floors}),`,
  },
  {
    name: 'world-details',
    // The calls that describe the new world's objects and rooms leave out what came finished.
    find: /([\w$]+)\.objectTemplates\.filter\(([\w$]+)=>!\2\.door\)(\.map\(([\w$]+)=>\(\{name:\4\.name,size:\4\.size\}\)\),\[\],[\w$]+\),[\w$]+\([\w$]+,)\1\.regions\.map\(/g,
    replace: (_m, scn, t, mid) => {
      const open = x => `!(globalThis.__arpg&&globalThis.__arpg.isFinished&&globalThis.__arpg.isFinished(${x}))`;
      return `${scn}.objectTemplates.filter(${t}=>!${t}.door&&${open(t)})${mid}${scn}.regions.filter(__arpgR=>${open('__arpgR')}).map(`;
    },
  },
  {
    name: 'area-prompt',
    // The call that invents the land beyond the map, and at most one place in each area of it.
    find: /task:"area_gen",messages:\[\{role:"user",content:([\w$]+)\(([\w$]+)\)\}\]/g,
    replace: (_m, ask, area) =>
      `task:"area_gen",messages:[{role:"user",content:globalThis.__arpg&&globalThis.__arpg.areaPrompt?globalThis.__arpg.areaPrompt(${ask}(${area}),${area}):${ask}(${area})}]`,
  },
  {
    name: 'image-packs',
    // The config loader lays the enabled mods over each other file by file, so of several image
    // packs only the last one's workflows and prompts are left. Hand over every pack's own files.
    find: /for\(const ([\w$]+) of ([\w$]+)\)if\(([\w$]+)\[\1\]\)\{for\(const\[([\w$]+),([\w$]+)\]of Object\.entries\(\3\[\1\]\.text\)\)/g,
    replace: (m, _id, order, packs) =>
      `globalThis.__arpg&&globalThis.__arpg.imagePacks&&globalThis.__arpg.imagePacks(${order},${packs});${m}`,
  },
  {
    name: 'image-prompt',
    // The prompt a picture is drawn from: `image-queue` passes the file of the pack that draws it.
    find: /function ([\w$]+)\(([\w$]+),([\w$]+),([\w$]+)\)\{return ([\w$]+)\(`prompts\/img_\$\{\2\}\.txt`,/g,
    replace: (_m, fn, kind, desc, settings, fill) =>
      `function ${fn}(${kind},${desc},${settings},__arpgP){return ${fill}(__arpgP||\`prompts/img_\${${kind}}.txt\`,`,
  },
  {
    name: 'image-queue',
    // The image queue: build the prompt, pick the model, draw.
    find: /([\w$]+)=([\w$]+)\(([\w$]+)\.type,([\w$]+),([\w$]+)\),\{imageService:([\w$]+),defaultImageModels:([\w$]+)\}=([\w$]+)\(\),([\w$]+)=await ([\w$]+)\.generate\(\1,\3\.type,\3\.aspect,([\w$]+)\(\5,\7,\6,\3\.type\)\)/g,
    replace: (_m, prompt, build, job, desc, settings, service, models, options, out, gen, pick) =>
      `{imageService:${service},defaultImageModels:${models}}=${options}(),__arpgM=${pick}(${settings},${models},${service},${job}.type),` +
      `${prompt}=${build}(${job}.type,${desc},${settings},globalThis.__arpg&&globalThis.__arpg.imageFile?` +
      `await globalThis.__arpg.imageFile("prompt",${job}.type,__arpgM,${service}):null),` +
      `${out}=await ${gen}.generate(${prompt},${job}.type,${job}.aspect,__arpgM)`,
  },
  {
    name: 'image-workflow',
    // ComfyUI: the workflow file for this kind of picture.
    find: /(async generate\(([\w$]+),([\w$]+),([\w$]+),([\w$]+)\)\{var [^;]*;const ([\w$]+)=([\w$]+)\()(([\w$]+)\(([\w$]+)\(\3\)\)\?\10\(\3\):[\w$]+)\)/g,
    replace: (_m, head, _prompt, kind, _aspect, model, _wf, _read, own) =>
      `${head}globalThis.__arpg&&globalThis.__arpg.imageFile&&await globalThis.__arpg.imageFile("workflow",${kind},${model})||(${own}))`,
  },
  {
    name: 'image-models',
    // The list behind the model menus: what the loader node of one workflow can open.
    find: /async function ([\w$]+)\(\)\{(var ([\w$]+);const ([\w$]+)=([\w$]+)\(([\w$]+)\),([\w$]+)=await ([\w$]+)\(\4\),)/g,
    replace: (_m, fn, body, _v, _wf, read, _path, _list, models) =>
      `((globalThis.__arpg??={}).game??={}).loaderModels=__arpgF=>${models}(${read}(__arpgF));async function ${fn}(){` +
      `const __arpgL=globalThis.__arpg&&globalThis.__arpg.imageModels?await globalThis.__arpg.imageModels():null;if(__arpgL)return __arpgL;${body}`,
  },
  {
    name: 'image-menu',
    // The model menus (portraits, icons, map objects) all show that one list.
    find: /(\{service:([\w$]+),choices:([\w$]+),comfyUnreachable:[\w$]+\}=[\w$]+,)(([\w$]+)=([\w$]+)=>\{var [\w$]+;return[^}]*\};return ([\w$]+)\.jsxs\(\7\.Fragment,\{children:\[[\w$]+\(\2\)\.map\()([\w$]+)=>\{/g,
    replace: (_m, head, service, choices, mid, _o, _g, _jsx, kind) =>
      `${head}__arpgC=__arpgK=>globalThis.__arpg&&globalThis.__arpg.imageMenu?globalThis.__arpg.imageMenu(${service},__arpgK,${choices}):${choices},` +
      `${mid}(${kind},__arpgI,__arpgA,${choices}=__arpgC(${kind}))=>{`,
  },
];

export function parseArgs(argv) {
  const out = { cmd: argv[0] ?? 'status', game: null, names: [] };
  for (let i = 1; i < argv.length; i++) {
    if (argv[i] === '--game') out.game = argv[++i];
    else if (argv[i].startsWith('-')) throw new Error(`unknown argument: ${argv[i]}`);
    else out.names.push(argv[i]);
  }
  return out;
}

// Steam's own folders for this system. Each holds steamapps/libraryfolders.vdf, which lists
// every library (other drives included).
function steamRoots() {
  const home = os.homedir();
  if (process.platform === 'win32') {
    const roots = [];
    try {
      const out = execFileSync('reg', ['query', 'HKCU\\Software\\Valve\\Steam', '/v', 'SteamPath'],
        { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
      const m = out.match(/SteamPath\s+REG_SZ\s+(.+)/);
      if (m) roots.push(m[1].trim());
    } catch { /* no Steam key: fall back to the default folder */ }
    roots.push('C:\\Program Files (x86)\\Steam');
    return roots;
  }
  if (process.platform === 'darwin') return [path.join(home, 'Library', 'Application Support', 'Steam')];
  return [
    path.join(home, '.steam', 'steam'),
    path.join(home, '.local', 'share', 'Steam'),
    path.join(home, '.var', 'app', 'com.valvesoftware.Steam', '.local', 'share', 'Steam'),
  ];
}

// The "path" entries of a libraryfolders.vdf, whose backslashes are doubled.
export function libraryPaths(vdf) {
  return [...vdf.matchAll(/"path"\s+"((?:[^"\\]|\\.)*)"/g)].map(m => m[1].replace(/\\\\/g, '\\'));
}

// The first Steam library that holds a real install of the game.
function findGame() {
  const seen = new Set();
  for (const root of steamRoots()) {
    const libs = [root];
    try {
      libs.push(...libraryPaths(fs.readFileSync(path.join(root, 'steamapps', 'libraryfolders.vdf'), 'utf8')));
    } catch { /* this Steam folder doesn't exist */ }
    for (const lib of libs) {
      const game = path.join(lib, 'steamapps', 'common', 'Anywhere RPG');
      const key = process.platform === 'win32' ? path.resolve(game).toLowerCase() : path.resolve(game);
      if (seen.has(key)) continue;
      seen.add(key);
      if (distOf(game)) return game;
    }
  }
  throw new Error('could not find Anywhere RPG in your Steam libraries; pass --game "<install folder>"');
}

// The renderer's folder: resources/app/dist, or the same inside a macOS .app bundle.
function distOf(game) {
  const dirs = [path.join(game, 'resources', 'app', 'dist')];
  try {
    for (const d of fs.readdirSync(game)) {
      if (d.endsWith('.app')) dirs.push(path.join(game, d, 'Contents', 'Resources', 'app', 'dist'));
    }
  } catch { /* not a folder */ }
  return dirs.find(d => fs.existsSync(path.join(d, 'index.html')));
}

function locate(game) {
  const dist = distOf(game);
  if (!dist) throw new Error(`not an Anywhere RPG install (no resources/app/dist/index.html under ${game})`);
  const html = path.join(dist, 'index.html');
  // The live page, never the backup: the patched page keeps the bundle's tag, and after a game
  // update the backup still names the old build's bundle.
  const m = fs.readFileSync(html, 'utf8').match(/<script type="module" crossorigin src="\.\/assets\/(index-[\w-]+\.js)"><\/script>/);
  if (!m) {
    if (/<title>Anywhere RPG 3D</.test(fs.readFileSync(html, 'utf8'))) {
      throw new Error('this is the 3D game (Steam\'s "experimental" branch), which the code mods aren\'t made for. Choose another branch under ' +
        `Properties -> Betas, or patch the 2D game that comes with it: --game "${path.join(game, 'Classic')}"`);
    }
    throw new Error('could not find the main bundle in index.html');
  }
  return { game, dist, html, bundle: path.join(dist, 'assets', m[1]), modsOut: path.join(dist, 'arpg-mods') };
}

// The game's version, a string constant. 1.0 keeps it among the build flags that follow the
// release/demo table ({release:"release",demo:"demo"},…,tb="1.0",hs="en"); 0.18 kept it just
// before the log levels (KI="0.18",Bg={},KC={error:0,…).
export function gameVersion(src) {
  const m = src.match(/\{release:"release",demo:"demo"\}[^"]{0,400}?[,;][\w$]+="(\d+\.\d+(?:\.\d+)?)"/) ??
    src.match(/[\w$]+="(\d+\.\d+(?:\.\d+)?)",[\w$]+=\{\},[\w$]+=\{error:0,warn:1/);
  return m ? m[1] : null;
}

// The mods that ship in examples/, each a folder with a mod.js.
export function bundledMods() {
  return fs.readdirSync(EXAMPLES, { withFileTypes: true })
    .filter(d => d.isDirectory() && fs.existsSync(path.join(EXAMPLES, d.name, 'mod.js')))
    .map(d => d.name)
    .sort();
}

// Turns the names given to "add" into bundled mod names. No names, or "all", means every
// bundled mod except the samples.
export function resolveMods(names, avail) {
  const out = new Set();
  for (const n of names.length ? names : ['all']) {
    if (n === 'all') for (const m of avail) { if (!SAMPLES.has(m)) out.add(m); }
    else if (avail.includes(n)) out.add(n);
    else throw new Error(`no bundled mod named "${n}" (bundled: ${avail.join(', ')})`);
  }
  return [...out];
}

// The pack layer recorded beside the bundle, when a third-party pack is installed.
function readPackMeta(loc) {
  const metaFile = loc.bundle + PACK + '.json';
  if (!fs.existsSync(metaFile)) return null;
  try {
    return JSON.parse(fs.readFileSync(metaFile, 'utf8'));
  } catch (e) {
    throw new Error(`${path.basename(metaFile)} is unreadable (${e.message}); fix it or remove it`);
  }
}

// Returns the text to patch and the pristine stock it came from. With a pack layer
// recorded, the pack's replacement file is the base and the loader's patches chain on
// top of it; without one, the base is the stock bundle. The stock backup is refreshed
// when the game has replaced an unpatched file (an update or Steam's "Verify
// integrity") — but never silently past a recorded pack.
function baseOf(loc) {
  const cur = fs.readFileSync(loc.bundle, 'utf8');
  const meta = readPackMeta(loc);
  const origFile = loc.bundle + ORIG;
  const packFile = loc.bundle + PACK;

  if (!cur.includes(MARKER)) {
    const curSha = sha256(cur);
    if (!meta) {
      if (cur.includes('CodexWorldVisible')) {
        console.log('warning: the game file looks like a mod pack\'s replacement and no pack layer is recorded here. ' +
          'It was taken as the base anyway, so uninstalling would restore THIS file, not the game\'s own. Prefer restoring ' +
          'the original (Steam -> Properties -> Installed Files -> Verify integrity) and running "pack <folder>".');
      }
      fs.writeFileSync(origFile, cur);
    } else if (curSha === meta.stockSha256) {
      fs.writeFileSync(origFile, cur); // the game put its own file back
    } else if (curSha !== meta.rendererSha256) {
      throw new Error(`the game files changed underneath ${meta.shortName} ${meta.version} (a game update?). Take the old ` +
        'pack layer out first — node patch.mjs pack-remove — then re-run pack with a release for the new build');
    }
  }
  if (!fs.existsSync(origFile)) throw new Error(`${path.basename(loc.bundle)} is patched but its stock backup is missing`);
  const stock = fs.readFileSync(origFile, 'utf8');
  if (!meta) return { stock, base: stock, meta: null };

  if (!fs.existsSync(packFile)) throw new Error(`the pack layer is incomplete (${path.basename(packFile)} is missing); re-run "pack <folder>" or "pack-remove"`);
  const pack = fs.readFileSync(packFile, 'utf8');
  if (sha256(pack) !== meta.rendererSha256) throw new Error(`${path.basename(packFile)} fails its recorded hash; re-run "pack <folder>"`);
  if (sha256(stock) !== meta.stockSha256) throw new Error(`the stock backup fails ${meta.shortName}'s recorded stock hash; restore the game files (Steam -> Verify integrity) and re-run "pack <folder>"`);
  return { stock, base: pack, meta };
}

// A third-party pack's MANIFEST.json (SMAQ is the first): the replacement game file it
// ships, the stock it was built from, and the config mods it adds.
export function parseManifest(obj, from = 'MANIFEST.json') {
  const need = ['title', 'shortName', 'version', 'gameBuild', 'sharedGameFile', 'stockSha256', 'rendererSha256', 'mods'];
  for (const k of need) if (!obj?.[k]) throw new Error(`${from}: no ${k}; not a pack this loader knows`);
  if (!Array.isArray(obj.mods) || !obj.mods.length) throw new Error(`${from}: lists no mods`);
  for (const m of obj.mods) {
    if (!m.id || !Array.isArray(m.files) || !m.files.length) throw new Error(`${from}: mod "${m.id ?? '?'}" needs an id and its files`);
  }
  return obj;
}

// The pack's mod ids to install: the names given, or every mod the manifest ships minus
// the ones its author excluded.
export function resolvePackMods(ids, manifest) {
  const excluded = new Set(manifest.excluded ?? []);
  const avail = manifest.mods.map(m => m.id).filter(id => !excluded.has(id));
  if (!ids.length) return avail;
  for (const id of ids) if (!avail.includes(id)) throw new Error(`no mod named "${id}" in this pack (available: ${avail.join(', ')})`);
  return [...new Set(ids)];
}

// Patches that only work together. On a game build this loader doesn't know, one that no longer
// matches takes its whole group with it: half a feature could crash the game (`perception` calls
// the function `pathfinder` makes) or mislead it (doors gated with nobody able to pass). `uses`
// finds the mods that need the feature. A patch in no group stands alone.
export const FEATURES = [
  { what: 'GM calls and prompt files', patches: ['api-registry', 'config-reader'], uses: /\.(addCall|addApiHeader|onConfig)\b/ },
  { what: 'new-world setup', patches: ['world-create'], uses: /\.onWorldCreate\b/ },
  { what: 'walking and noticing', patches: ['pathfinder', 'perception', 'line-of-sight', 'sight-blockers'], uses: /\.(onPath|onPerceive|lineOfSight|sightBlockers)\b/ },
  { what: 'joined regions', patches: ['region-arrival', 'region-destination', 'region-same-room'], uses: /\.(sameRegion|pieceFor)\s*=[^=]/ },
  { what: 'the simulation tick', patches: ['sim-tick'], uses: /\.onTick\b/ },
  { what: 'GM prompt sections', patches: ['gm-prompt'], uses: /\.onPrompt\b/ },
  { what: 'water and road edges', patches: ['liquid-canvas'], uses: /\.onLiquidCanvas\b/ },
  { what: 'ground edges', patches: ['ground-fade'], uses: /\.onGroundFade\b/ },
  { what: 'hidden doors', patches: ['wall-regions', 'entity-hidden', 'pointer-hits', 'door-list', 'door-pass-nav', 'door-pass-swing', 'gm-doorways'],
    uses: /\.(onWallRegions|onHidden|onDoor|onDoorway)\b/ },
  { what: 'places of an open world', patches: ['place-size', 'place-layout', 'place-ground'], uses: /\.(onPlace|onPlaceSize)\b/ },
  { what: 'ready-made pictures', patches: ['media-store', 'art-lookup', 'art-world', 'art-landed', 'art-job'], uses: /\.(onArt|putMedia)\b/ },
  { what: 'AI-Generate World', patches: ['world-map', 'world-parse', 'world-details'], uses: /\.onWorld\b/ },
  { what: 'the land beyond the map', patches: ['area-prompt'], uses: /\.onAreaPrompt\b/ },
  { what: 'image packs', patches: ['image-packs', 'image-prompt', 'image-queue', 'image-workflow', 'image-models', 'image-menu'], uses: /\.onImages\b/ },
];

// Applies every patch it can. A patch that doesn't match exactly once is left out along with the
// rest of its group. Returns the patched text, the patches applied, the ones that no longer match
// ({name, hits}) and the features left out.
export function patchWhatMatches(src) {
  const missed = new Map(), off = new Set();
  for (;;) {
    let out = src, again = false;
    const applied = [];
    for (const p of PATCHES) {
      if (off.has(p.name)) continue;
      const hits = [...out.matchAll(p.find)].length;
      if (hits === 1) { out = out.replace(p.find, p.replace); applied.push(p.name); continue; }
      // A pack's replacement file already edited this site: try the anchor for the edited shape.
      const foreign = p.foreignFind ? [...out.matchAll(p.foreignFind)].length : 0;
      if (foreign === 1) { out = out.replace(p.foreignFind, p.foreignReplace); applied.push(p.name); continue; }
      missed.set(p.name, foreign || hits);
      again = true;
    }
    if (!again) {
      return {
        text: MARKER + '\n' + out, applied,
        missed: [...missed].map(([name, hits]) => ({ name, hits })),
        features: FEATURES.filter(f => f.patches.some(n => off.has(n))),
      };
    }
    // Start over without the missed patches and their groups.
    for (const name of missed.keys()) {
      for (const n of FEATURES.find(f => f.patches.includes(name))?.patches ?? [name]) off.add(n);
    }
  }
}

// The strict form: every patch or an error. The tests hold each supported build to it.
export function patchBundle(src) {
  const { text, missed } = patchWhatMatches(src);
  if (missed.length) {
    throw new Error(missed.map(m => `patch "${m.name}" matched ${m.hits} times (expected 1)`).join('; ') +
      '; the game build changed, update patch.mjs');
  }
  return text;
}

// Patches a game file for install. A build the loader doesn't fully know is patched as far as it
// goes; it's refused only when that can't work: 0.18, nothing left to patch, or a result that
// isn't valid JavaScript (the game wouldn't start).
export function patchForInstall(src) {
  if (gameVersion(src)?.startsWith('0.')) {
    throw new Error('this loader is for Anywhere RPG 1.0 and later. For 0.18, use the 0.18 branch or the v0.18-final release');
  }
  // Patching a patched file again would run every hook twice.
  if (src.includes('globalThis.__arpg')) {
    throw new Error('this game file already carries a code-mod loader\'s changes (copied in by hand, or shipped inside a mod pack?), so it can\'t be the base. ' +
      'Restore the game\'s own file (Steam -> Properties -> Installed Files -> Verify integrity) and install again');
  }
  const res = patchWhatMatches(src);
  if (!res.applied.length) throw new Error('none of the loader\'s patches fit this game build, so nothing was changed. Look for a newer loader release');
  if (res.missed.length || gameVersion(src) !== TESTED) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'arpg-check-'));
    try {
      fs.writeFileSync(path.join(dir, 'bundle.mjs'), res.text);
      execFileSync(process.execPath, ['--check', path.join(dir, 'bundle.mjs')], { stdio: 'pipe' });
    } catch (e) {
      throw new Error(`the patched game file would not run on this game build, so nothing was changed. Look for a newer loader release (${String(e.stderr ?? e.message).match(/\w*Error: .*/)?.[0] ?? 'syntax check failed'})`);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  }
  return res;
}

// What to tell the player when some patches were left out. `sources` maps each mod to its code.
export function skippedWarnings({ applied, missed, features }, sources = {}) {
  if (!missed.length) return [];
  const out = [`the game has changed since this loader was released: ${missed.length} of ${PATCHES.length} patches no longer fit ` +
    `(${missed.map(m => m.name).join(', ')}). Installed anyway with ${applied.length} patches; look for a newer loader release`];
  if (features.length) out.push(`switched off on this game build: ${features.map(f => f.what).join(', ')}`);
  const hurt = Object.keys(sources).filter(m => features.some(f => f.uses.test(sources[m])));
  if (hurt.length) out.push(`these mods won't work, or only in part: ${hurt.join(', ')}`);
  if (applied.length < PATCHES.length / 2) {
    out.push('most of the loader doesn\'t fit this build, so expect little from the mods');
  }
  return out;
}

function listMods() {
  if (!fs.existsSync(MODS_DIR)) return [];
  return fs.readdirSync(MODS_DIR, { withFileTypes: true })
    .filter(d => d.isDirectory() && fs.existsSync(path.join(MODS_DIR, d.name, 'mod.js')))
    .map(d => d.name)
    .sort();
}

// Splits the mods in the code-mods folder into the ones to load and the retired ones to skip.
export function splitRetired(mods) {
  return { load: mods.filter(m => !RETIRED.has(m)), retired: mods.filter(m => RETIRED.has(m)) };
}

// ---- conflict detection -----------------------------------------------------------------
// Hard failures (a hash check, a patched file that won't run) throw and change nothing.
// These are the softer findings install reports before it writes.

// Which of our patch sites sit beside the pack's own edits: the anchor's flanking text
// differs between the stock and the pack's file. The anchors still matched exactly once
// (the install guard); this only says where to play-test.
export function overlapWarnings(stock, base) {
  const out = [];
  const K = 128;
  const ctx = (src, m) => src.slice(Math.max(0, m.index - K), m.index) + '\0' +
    src.slice(m.index + m[0].length, m.index + m[0].length + K);
  for (const p of PATCHES) {
    const sm = [...stock.matchAll(p.find)][0];
    if (!sm) continue;
    const fm = [...base.matchAll(p.find)][0] ?? (p.foreignFind ? [...base.matchAll(p.foreignFind)][0] : undefined);
    if (!fm) continue;
    if (ctx(stock, sm) !== ctx(base, fm)) out.push(`patch "${p.name}" sits beside the pack's own edits; both are applied — play-test this area`);
  }
  return out;
}

// Static scan of a mod.js for the names it registers. Mod writers pass string literals,
// so a miss only means the scan can't see it.
export function scanModCalls(src) {
  const calls = [], headers = [];
  for (const m of src.matchAll(/addCall\(\s*(['"])([\w.-]+)\1/g)) calls.push(m[2]);
  for (const m of src.matchAll(/addApiHeader\(\s*(['"])([\w.-]+)\1/g)) headers.push(m[2]);
  return { calls, headers };
}

function codeModWarnings() {
  const out = [];
  const seenCalls = new Map(), seenHeaders = new Map();
  for (const mod of listMods()) {
    const { calls, headers } = scanModCalls(fs.readFileSync(path.join(MODS_DIR, mod, 'mod.js'), 'utf8'));
    for (const n of calls) {
      if (seenCalls.has(n)) out.push(`GM call "${n}" is registered by mods ${seenCalls.get(n)} and ${mod}; the later one overwrites the first at runtime`);
      else seenCalls.set(n, mod);
    }
    for (const n of headers) {
      if (seenHeaders.has(n)) out.push(`api header "${n}" is added by mods ${seenHeaders.get(n)} and ${mod}`);
      else seenHeaders.set(n, mod);
    }
  }
  return out;
}

// Every file under dir, as relative paths, to compare an installed pack mod against its
// incoming copy.
export function treeOf(dir, base = dir) {
  const out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...treeOf(p, base));
    else out.push(path.relative(base, p).split(path.sep).join('/'));
  }
  return out.sort();
}

export function sameTree(a, b) {
  const da = fs.existsSync(a) ? treeOf(a) : [];
  const db = fs.existsSync(b) ? treeOf(b) : [];
  if (da.length !== db.length || da.some((f, i) => f !== db[i])) return false;
  return da.every(f => fs.readFileSync(path.join(a, f)).equals(fs.readFileSync(path.join(b, f))));
}

function titleCollisions() {
  const out = [], titles = new Map();
  if (!fs.existsSync(PACKS_DIR)) return out;
  for (const d of fs.readdirSync(PACKS_DIR, { withFileTypes: true })) {
    if (!d.isDirectory()) continue;
    const info = path.join(PACKS_DIR, d.name, 'mod-info.json');
    if (!fs.existsSync(info)) continue;
    let title = null;
    try { title = JSON.parse(fs.readFileSync(info, 'utf8')).title ?? null; } catch { continue; }
    if (!title) continue;
    if (titles.has(title) && titles.get(title) !== d.name) out.push(`two mods share the title "${title}": ${titles.get(title)} and ${d.name}`);
    else titles.set(title, d.name);
  }
  return out;
}

// Config mods with prompts/*.mjs only run through a pack's patched game file; the stock
// game never reads .mjs from a config pack. Without a pack layer they sit inert.
export function inertPackMods(packsDir = PACKS_DIR) {
  if (!fs.existsSync(packsDir)) return [];
  const out = [];
  for (const d of fs.readdirSync(packsDir, { withFileTypes: true })) {
    if (!d.isDirectory()) continue;
    const prompts = path.join(packsDir, d.name, 'prompts');
    if (!fs.existsSync(prompts)) continue;
    if (treeOf(prompts).some(f => f.endsWith('.mjs'))) out.push(d.name);
  }
  return out.sort();
}

// Places where one of our code mods and a pack mod both get a say. The loader's hooks
// run with the pack's answer as their starting point, so both apply; this is a play-test
// hint, not a failure.
export function semanticOverlaps(codeMods, packMods) {
  const out = [];
  const pairs = [
    ['wall-aware-perception', ['exploration-fog'], 'who notices whom'],
  ];
  for (const [ours, theirs, area] of pairs) {
    const hit = theirs.find(m => packMods.includes(m));
    if (codeMods.includes(ours) && hit) out.push(`"${ours}" and "${hit}" both change ${area}: hooks see the pack's answer first — play-test them together`);
  }
  return out;
}

function conflictWarnings({ stock, base, meta, mods }) {
  const out = [];
  if (meta) {
    out.push(...overlapWarnings(stock, base));
    const missing = meta.mods.filter(id => !fs.existsSync(path.join(PACKS_DIR, id, 'mod-info.json')));
    if (missing.length) out.push(`pack mods missing from ${PACKS_DIR}: ${missing.join(', ')} (re-run "pack <folder>" to restore them)`);
    out.push(...semanticOverlaps(mods, meta.mods));
  } else {
    const inert = inertPackMods();
    if (inert.length) out.push(`these config mods carry .mjs code that needs a pack's game file, and no pack layer is installed: ${inert.join(', ')} (they sit inert; run "pack <folder>")`);
  }
  out.push(...codeModWarnings());
  out.push(...titleCollisions());
  return out;
}

// Backups of bundles a game update has since replaced (index-<old hash>.js.arpg-orig,
// and the pack layer beside them).
function dropStaleBackups(loc) {
  const dir = path.dirname(loc.bundle);
  for (const f of fs.readdirSync(dir)) {
    if (f.endsWith('.js' + ORIG) && !fs.existsSync(path.join(dir, f.slice(0, -ORIG.length)))) {
      fs.rmSync(path.join(dir, f));
      console.log(`removed a stale backup from an older game build: ${f}`);
    }
    if (f.endsWith('.js' + PACK) && !fs.existsSync(path.join(dir, f.slice(0, -PACK.length)))) {
      fs.rmSync(path.join(dir, f));
      fs.rmSync(path.join(dir, f + '.json'), { force: true });
      console.log(`removed a stale pack layer from an older game build: ${f} — re-run "pack <folder>" with a release for the new build to restore it`);
    }
    if (f.endsWith('.js' + PACK + '.json') && !fs.existsSync(path.join(dir, f.slice(0, -'.json'.length)))) {
      // the bundle's pack backup is gone; its metadata follows it (force: the
      // branch above may already have removed it, earlier in this same listing)
      fs.rmSync(path.join(dir, f), { force: true });
    }
  }
}

// The game's page is opened from disk, where a page may not read files: only scripts load. So a
// mod's data folder goes in as one small script per file, which `arpg.loadData` runs on demand.
// JSON goes in as it is, anything else as base64. Returns the files' paths, `/` between folders.
export function wrapData(from, mod, to) {
  if (!fs.existsSync(from)) return [];
  const out = [];
  for (const f of fs.readdirSync(from, { recursive: true, withFileTypes: true })) {
    if (!f.isFile()) continue;
    const file = path.join(f.parentPath ?? f.path, f.name);
    const rel = path.relative(from, file).split(path.sep).join('/');
    const raw = fs.readFileSync(file);
    const body = rel.endsWith('.json') ? JSON.stringify(JSON.parse(raw.toString('utf8'))) : JSON.stringify(raw.toString('base64'));
    fs.mkdirSync(path.dirname(path.join(to, rel)), { recursive: true });
    fs.writeFileSync(path.join(to, `${rel}.js`), `__arpg.dataLoaded(${JSON.stringify(mod)},${JSON.stringify(rel)},${body});\n`);
    out.push(rel);
  }
  return out.sort();
}

const modSources = mods => Object.fromEntries(mods.map(m => [m, fs.readFileSync(path.join(MODS_DIR, m, 'mod.js'), 'utf8')]));

function install(loc) {
  dropStaleBackups(loc);
  const { stock, base, meta } = baseOf(loc);
  const result = patchForInstall(base);

  const htmlCur = fs.readFileSync(loc.html, 'utf8');
  if (!htmlCur.includes('arpg-mods/')) fs.writeFileSync(loc.html + ORIG, htmlCur);
  const htmlSrc = fs.readFileSync(loc.html + ORIG, 'utf8');

  fs.rmSync(loc.modsOut, { recursive: true, force: true });
  fs.mkdirSync(loc.modsOut, { recursive: true });
  fs.copyFileSync(path.join(HERE, 'runtime', 'loader.js'), path.join(loc.modsOut, 'loader.js'));
  const { load: mods, retired } = splitRetired(listMods());
  for (const m of mods) fs.copyFileSync(path.join(MODS_DIR, m, 'mod.js'), path.join(loc.modsOut, `${m}.js`));
  const index = {};
  for (const m of mods) {
    const files = wrapData(path.join(MODS_DIR, m, 'data'), m, path.join(loc.modsOut, `${m}.data`));
    if (files.length) index[m] = files;
  }
  fs.appendFileSync(path.join(loc.modsOut, 'loader.js'), `\n__arpg.dataIndex = ${JSON.stringify(index)};\n`);

  // Classic scripts run before the module bundle, so the loader and every mod
  // have registered before the game builds its registry.
  const tags = ['loader', ...mods].map(n => `    <script src="./arpg-mods/${n}.js"></script>`).join('\n');
  const html = htmlSrc.replace(/(\s*)<script type="module"/, `\n${tags}$1<script type="module"`);

  fs.writeFileSync(loc.bundle, result.text);
  fs.writeFileSync(loc.html, html);
  console.log(`installed: ${path.basename(loc.bundle)} patched (${result.applied.join(', ')})`);
  if (meta) console.log(`pack base: ${meta.title} ${meta.version} — the loader's patches are layered over the pack's game file`);
  console.log(`mods (${MODS_DIR}): ${mods.length ? mods.join(', ') : '(none)'}`);
  if (retired.length) {
    console.log(`skipped: ${retired.join(', ')}. Anywhere RPG 1.0 does these natively, so they're retired ` +
      `(they stay on the 0.18 branch). Delete them with: node patch.mjs remove ${retired.join(' ')}`);
  }
  for (const w of [...skippedWarnings(result, modSources(mods)), ...conflictWarnings({ stock, base, meta, mods })]) console.log(`warning: ${w}`);
}

function uninstall(loc) {
  const meta = readPackMeta(loc);
  // A backup goes back only over a file this patcher changed. After a game update the file is
  // already the game's own, and the backup belongs to the older build, so it's just deleted.
  const patched = [[loc.bundle, t => t.includes(MARKER)], [loc.html, t => t.includes('arpg-mods/')]];
  for (const [f, isPatched] of patched) {
    if (!fs.existsSync(f + ORIG)) continue;
    if (isPatched(fs.readFileSync(f, 'utf8'))) fs.copyFileSync(f + ORIG, f);
    fs.rmSync(f + ORIG);
  }
  fs.rmSync(loc.bundle + PACK, { force: true });
  fs.rmSync(loc.bundle + PACK + '.json', { force: true });
  dropStaleBackups(loc);
  fs.rmSync(loc.modsOut, { recursive: true, force: true });
  console.log('uninstalled: original files restored');
  if (meta) {
    const left = (meta.mods ?? []).filter(id => fs.existsSync(path.join(PACKS_DIR, id, 'mod-info.json')));
    if (left.length) console.log(`note: ${meta.shortName}'s mod folders remain in ${PACKS_DIR} (${left.join(', ')}); they sit inert ` +
      `without the pack's game file. Remove them with: node patch.mjs pack-remove ${left.join(' ')}`);
  }
}

function status(loc) {
  const patched = fs.readFileSync(loc.bundle, 'utf8').includes(MARKER);
  console.log(`bundle: ${path.basename(loc.bundle)} — ${patched ? 'patched' : 'original'}`);
  console.log(`mods folder: ${MODS_DIR}`);
  console.log(`mods found: ${listMods().join(', ') || '(none)'}`);
  const { retired } = splitRetired(listMods());
  if (retired.length) console.log(`retired on 1.0, skipped by install: ${retired.join(', ')} (node patch.mjs remove ${retired.join(' ')})`);
  const missing = bundledMods().filter(m => !listMods().includes(m));
  if (missing.length) console.log(`bundled but not installed: ${missing.join(', ')} (node patch.mjs add <name>)`);

  const meta = readPackMeta(loc);
  if (meta) {
    const present = meta.mods.filter(id => fs.existsSync(path.join(PACKS_DIR, id, 'mod-info.json')));
    const gone = meta.mods.filter(id => !present.includes(id));
    console.log(`packs folder: ${PACKS_DIR}`);
    console.log(`pack: ${meta.title} ${meta.version} (build ${meta.gameBuild}) — mods: ${present.join(', ') || '(none)'}`);
    if (gone.length) console.log(`  pack mods missing from the packs folder: ${gone.join(', ')} (re-run "pack <folder>")`);
  } else {
    const inert = inertPackMods();
    if (inert.length) console.log(`inert config mods (${PACKS_DIR}, they need a pack's game file and none is installed): ${inert.join(', ')}`);
  }

  if (patched) {
    try {
      const { stock, base, meta: layer } = baseOf(loc);
      const mods = splitRetired(listMods()).load;
      for (const w of [...skippedWarnings(patchWhatMatches(base), modSources(mods)), ...conflictWarnings({ stock, base, meta: layer, mods })]) {
        console.log(`warning: ${w}`);
      }
    } catch (e) {
      console.log(`error: ${e.message}`);
    }
  } else {
    const src = fs.readFileSync(loc.bundle, 'utf8');
    for (const p of PATCHES) {
      let hits = [...src.matchAll(p.find)].length;
      if (!hits && p.foreignFind) hits = [...src.matchAll(p.foreignFind)].length;
      console.log(`  anchor ${p.name}: ${hits} match(es)`);
    }
  }
}

// Copies bundled mods into the code-mods folder (replacing older copies), then installs.
function add(loc, names) {
  const mods = resolveMods(names, bundledMods());
  fs.mkdirSync(MODS_DIR, { recursive: true });
  for (const m of mods) {
    const dest = path.join(MODS_DIR, m);
    fs.rmSync(dest, { recursive: true, force: true });
    fs.cpSync(path.join(EXAMPLES, m), dest, { recursive: true });
  }
  console.log(`added: ${mods.join(', ')}`);
  install(loc);
}

// Deletes mods from the code-mods folder, then installs what's left.
function remove(loc, names) {
  if (!names.length) throw new Error('name the mods to remove, e.g. "remove lights"');
  for (const m of names) {
    const dir = path.join(MODS_DIR, m);
    if (!fs.existsSync(path.join(dir, 'mod.js'))) throw new Error(`"${m}" is not installed (installed: ${listMods().join(', ') || 'none'})`);
    fs.rmSync(dir, { recursive: true, force: true });
  }
  console.log(`removed: ${names.join(', ')}`);
  install(loc);
}

// Installs a third-party pack (SMAQ is the first): its replacement game file becomes a
// base layer under the loader's patches, and its config mods go into the game's own mods
// folder. Names narrow the mods; no names means every mod the pack ships (minus its
// excluded list). Nothing is written until every check has passed.
function pack(loc, names) {
  const [dir, ...ids] = names;
  if (!dir) throw new Error('pass the pack folder, e.g. "pack <folder> [mod-ids…]"');
  const manifest = parseManifest(JSON.parse(fs.readFileSync(path.join(dir, 'MANIFEST.json'), 'utf8')), path.join(dir, 'MANIFEST.json'));
  const rendererFile = path.join(dir, ...manifest.sharedGameFile.split('/'));
  if (!fs.existsSync(rendererFile)) throw new Error(`${manifest.sharedGameFile} is missing from the pack folder`);
  const renderer = fs.readFileSync(rendererFile, 'utf8');
  if (sha256(renderer) !== manifest.rendererSha256) {
    throw new Error(`the pack's ${manifest.sharedGameFile} fails its MANIFEST hash; the download is incomplete or modified`);
  }
  // Fail before writing anything if the loader can't chain over the pack's file.
  patchForInstall(renderer);

  // The installed game files must be the build this pack was made from.
  const cur = fs.readFileSync(loc.bundle, 'utf8');
  if (cur.includes(MARKER) && !fs.existsSync(loc.bundle + ORIG)) {
    throw new Error(`${path.basename(loc.bundle)} is patched but its stock backup is missing`);
  }
  const stock = cur.includes(MARKER) ? fs.readFileSync(loc.bundle + ORIG, 'utf8') : cur;
  if (sha256(stock) !== manifest.stockSha256) {
    throw new Error(`this ${manifest.shortName} release is for game build ${manifest.gameBuild}, and the game's files don't match ` +
      'the stock it was made from (a game update, or the pack file already copied in by hand?). Restore the game\'s own file ' +
      '(Steam -> Properties -> Installed Files -> Verify integrity) and retry');
  }
  const existing = readPackMeta(loc);
  if (existing && existing.shortName !== manifest.shortName) {
    throw new Error(`another pack's game file is already layered in (${existing.title} ${existing.version}); take it out first: node patch.mjs pack-remove`);
  }
  const chosen = resolvePackMods(ids, manifest);
  for (const id of chosen) {
    if (!fs.existsSync(path.join(dir, 'mods', id, 'mod-info.json'))) throw new Error(`the pack folder has no mods/${id}/mod-info.json`);
  }

  if (!cur.includes(MARKER)) fs.writeFileSync(loc.bundle + ORIG, stock);
  fs.writeFileSync(loc.bundle + PACK, renderer);
  fs.writeFileSync(loc.bundle + PACK + '.json', JSON.stringify({
    title: manifest.title, shortName: manifest.shortName, version: manifest.version,
    gameBuild: manifest.gameBuild, stockSha256: manifest.stockSha256, rendererSha256: manifest.rendererSha256,
    packDir: path.resolve(dir), mods: chosen,
  }, null, 2) + '\n');
  fs.mkdirSync(PACKS_DIR, { recursive: true });
  for (const id of chosen) {
    const src = path.join(dir, 'mods', id), dest = path.join(PACKS_DIR, id);
    if (fs.existsSync(dest) && !sameTree(src, dest)) console.log(`warning: replacing "${id}" in ${PACKS_DIR} (its files differ from the pack's)`);
    fs.rmSync(dest, { recursive: true, force: true });
    fs.cpSync(src, dest, { recursive: true });
  }
  console.log(`pack: ${manifest.title} ${manifest.version} (build ${manifest.gameBuild}) — mods: ${chosen.join(', ')}`);
  console.log('enable the pack\'s mods in the game under Options -> Mods, then restart the game');
  install(loc);
}

// Takes pack mods out of the game's mods folder. With no ids, the whole pack goes: its
// mods and its game-file layer, leaving the loader on the stock bundle.
function packRemove(loc, names) {
  const meta = readPackMeta(loc);
  if (!meta) throw new Error(`no pack layer is installed (no ${path.basename(loc.bundle + PACK + '.json')} beside the bundle)`);
  const ids = names.length ? names : meta.mods;
  for (const id of ids) {
    if (!meta.mods.includes(id)) throw new Error(`"${id}" is not one of this pack's mods (${meta.mods.join(', ')})`);
  }
  for (const id of ids) fs.rmSync(path.join(PACKS_DIR, id), { recursive: true, force: true });
  if (names.length) {
    meta.mods = meta.mods.filter(id => !names.includes(id));
    fs.writeFileSync(loc.bundle + PACK + '.json', JSON.stringify(meta, null, 2) + '\n');
    console.log(`removed from ${PACKS_DIR}: ${names.join(', ')}`);
    install(loc);
    return;
  }
  fs.rmSync(loc.bundle + PACK, { force: true });
  fs.rmSync(loc.bundle + PACK + '.json', { force: true });
  console.log(`removed the ${meta.shortName} layer: the loader is back on the stock game file`);
  install(loc);
}

const USAGE = `usage: node patch.mjs <command> [names…] [--game "<install dir>"]
  status                is the game patched, which mods are installed, do the anchors still match
  add [mods…]           copy bundled mods into the code-mods folder and install (no names: all but ${[...SAMPLES].join(', ')})
  remove <mods…>        delete mods from the code-mods folder and install the rest
  pack <dir> [ids…]     layer a third-party pack's game file under the loader's patches and copy its
                        config mods into the game's mods folder (no ids: every mod the pack ships)
  pack-remove [ids…]    take pack mods out of the game's mods folder (no ids: the whole pack)
  install               patch (or re-patch) and copy in the mods already in the code-mods folder
  uninstall             restore the game's original files`;

function main() {
  const args = parseArgs(process.argv.slice(2));
  const run = { install, uninstall, status, add, remove, pack, 'pack-remove': packRemove }[args.cmd];
  if (!run) throw new Error(`unknown command: ${args.cmd}\n${USAGE}`);
  if (args.names.length && !['add', 'remove', 'pack', 'pack-remove'].includes(args.cmd)) throw new Error(`unknown argument: ${args.names[0]}\n${USAGE}`);
  const loc = locate(args.game ?? findGame());
  const version = gameVersion(fs.readFileSync(loc.bundle, 'utf8'));
  console.log(`code-mod loader ${LOADER_VERSION}`);
  console.log(`game: ${loc.game} (Anywhere RPG ${version ?? 'version unknown'})`);
  if (version !== TESTED) {
    console.log(`warning: this loader and its mods are for Anywhere RPG ${TESTED}, not ${version ?? 'this version'}. ` +
      'Patches that no longer fit are left out; play-test before relying on it.');
  }
  run(loc, args.names);
}

// Run as a script, not when the tests import the helpers.
const self = fs.realpathSync(fileURLToPath(import.meta.url));
const invoked = process.argv[1] && fs.existsSync(process.argv[1]) ? fs.realpathSync(process.argv[1]) : '';
if (process.platform === 'win32' ? self.toLowerCase() === invoked.toLowerCase() : self === invoked) {
  try {
    main();
  } catch (e) {
    console.error(`error: ${e.message}`);
    process.exit(1);
  }
}
