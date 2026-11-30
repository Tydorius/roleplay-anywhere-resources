#!/usr/bin/env python3
"""Image Gallery for Anywhere RPG: every image in a scenario or save on one page, with a
Regenerate button on each that draws a new one on your ComfyUI.

    python image_gallery.py                  # opens http://127.0.0.1:8765 in your browser
    python image_gallery.py --port 9000 --no-browser
    python image_gallery.py --store PATH     # the game's data folder, if it isn't in the usual place

Standard library only. Pick a model family and model per image type on the page; the choice is
kept in image_gallery.settings.json next to this file. The page only listens on 127.0.0.1.

Each Regenerate is queued on ComfyUI straight away; the page follows it there (waiting, generating,
done) and shows the result to keep or discard.

What it writes: media/<id>/<id>-<kind>.webp in the New Game staging area or a save, the same file
the game writes, plus a copy of the image it replaced in gallery-backups/. Workspaces also get a
media-names.json beside their scenario.json (media folder id -> template name at keep time), so
kept images still match after a regen re-issues the template ids. The game reads images when it
loads, so reload the scenario (or the save) to see new ones.
"""
import argparse, base64, io, json, os, random, re, shutil, sys, threading, time, urllib.error, zipfile
import urllib.parse, urllib.request, uuid, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import setup_image_mod as sim

HERE = Path(__file__).resolve().parent
PAGE = HERE / "image_gallery.html"
SETTINGS = HERE / "image_gallery.settings.json"
BACKUPS = HERE / "gallery-backups"
WORK = HERE / "gallery-scenarios"  # workspaces: scenarios opened from a zip or copied out of the game
STATE = HERE / "image_gallery.state.json"  # ComfyUI results you kept or discarded, so they aren't offered again
CLIENT_PREFIX = "anywhere-rpg-gallery-"

# id prefix -> image kind, for things the game draws an image for
PREFIX_KIND = {"otpl": "sprite", "itpl": "item", "npc": "portrait", "player": "portrait",
               "perk": "perk", "ipk": "perk",
               # 1.0 NPC templates: htpl_ (hostile templates from 0.18, migrated) and ntpl_ (new ones).
               # NPCs spawned from a template (templateId) use the template's portrait.
               "htpl": "portrait", "ntpl": "portrait"}
NPC_TEMPLATE_PREFIXES = ("htpl_", "ntpl_")
IMAGE_RE = re.compile(r"^(?P<id>[A-Za-z0-9_]+)-(?P<kind>sprite|item|portrait|perk)\.(webp|png)$")
ID_RE = re.compile(r"^[A-Za-z0-9_]+$")
NATURAL_FAMILIES = {"flux1", "flux2-klein", "qwen-image"}
# Checkpoints trained on booru tags: they count people as 1girl / 2girls, not "one woman".
ANIME_RE = re.compile(r"illustrious|pony|noob|anima|animagine|wai|hassaku|nova|furry|anything|counterfeit|meina", re.I)

# Portrait subject per prompt style: positive goes in front of the prompt, negative is added to
# the workflow's negative (families with no negative, Flux, use the positive only).
SUBJECTS = {
    "anime": {
        "pos": {"woman": "1girl, solo", "man": "1boy, solo", "girl": "1girl, solo", "boy": "1boy, solo",
                "person": "solo", "creature": "no humans, solo, creature focus"},
        "neg": {"woman": "2girls, multiple girls, 1boy, multiple boys, group",
                "man": "2boys, multiple boys, 1girl, multiple girls, group",
                "girl": "2girls, multiple girls, 1boy, multiple boys, group",
                "boy": "2boys, multiple boys, 1girl, multiple girls, group",
                "person": "2girls, 2boys, multiple girls, multiple boys, group",
                "creature": "1girl, 1boy, humans, multiple animals"},
    },
    "tags": {
        "pos": {"woman": "one woman, solo", "man": "one man, solo", "girl": "one girl, solo", "boy": "one boy, solo",
                "person": "one person, solo", "creature": "one creature, solo, animal focus"},
        "neg": {"woman": "two women, multiple women, man, group, crowd, twins",
                "man": "two men, multiple men, woman, group, crowd, twins",
                "girl": "two girls, multiple girls, boy, group, crowd, twins",
                "boy": "two boys, multiple boys, girl, group, crowd, twins",
                "person": "two people, multiple people, group, crowd, twins",
                "creature": "person, people, human, multiple animals, pack, herd"},
    },
    "natural": {
        "pos": {"woman": "One woman, alone in the frame.", "man": "One man, alone in the frame.",
                "girl": "One girl, alone in the frame.", "boy": "One boy, alone in the frame.",
                "person": "One person, alone in the frame.",
                "creature": "One creature, alone in the frame, no people."},
        "neg": {"woman": "two women, multiple people", "man": "two men, multiple people",
                "girl": "two girls, multiple people", "boy": "two boys, multiple people",
                "person": "two people, multiple people", "creature": "people, multiple animals"},
    },
}
SUBJECT_NOUNS = ("auto", "woman", "man", "girl", "boy", "person", "creature", "spirit", "none", "custom")
# Animals and monsters get their own portrait prompt: the game's asks for a "character portrait, head
# and shoulders", which turns any beast into a person-shaped bust. "Monster or beast" rather than
# "animal" keeps a "drake" from becoming a duck.
CREATURE_PROMPTS = {
    "natural": "Fantasy bestiary portrait of a monster or beast: ${DESC}. The creature's head and the front of "
               "its body in a natural pose, with its real non-human anatomy: no human shoulders, arms, hands or "
               "torso, not anthropomorphic, no clothing. Painted fantasy RPG bestiary art, detailed, soft "
               "painterly lighting, simple muted background, no text.",
    "tags": "feral, no humans, animal focus, solo, wild animal, natural pose, head and upper body, fantasy "
            "bestiary, detailed painting, simple background, ${DESC}",
}
CREATURE_NEG = "anthro, anthropomorphic, humanoid, human body, human torso, shoulders, arms, hands, clothes, "                "bipedal, multiple animals"
# Wisps, lights and other things with no body: the portrait prompt would give them a face and
# shoulders, and the creature prompt a beast. Picked by hand ("A spirit or light"); never automatic,
# since a "ghost" animation is as often a person-shaped wraith.
SPIRIT_PROMPTS = {
    "natural": "Fantasy RPG portrait of a spirit, light or apparition with no body: ${DESC}. It floats alone in "
               "the centre of the frame against a dark, misty background. No person, no face, no human or "
               "animal figure, no armour or clothing. Painted fantasy RPG art, soft glow, atmospheric, no text.",
    "tags": "no humans, solo, glowing, floating, magical light, ${DESC}, dark misty background, atmospheric, "
            "fantasy, detailed painting, simple background",
}
SPIRIT_NEG = "1girl, 1boy, human, person, face, humanoid, body, animal, monster, armor, clothes, multiple"
SPECIAL_SUBJECTS = {"creature": (CREATURE_PROMPTS, CREATURE_NEG), "spirit": (SPIRIT_PROMPTS, SPIRIT_NEG)}
PROFILES = (*sim.KINDS, "creature")  # model settings: one per image type, plus portraits of creatures

_lock = threading.Lock()
_info_cache = {}
# Generation jobs, by ComfyUI prompt id. Kept until the image is kept or discarded, so a reloaded
# page picks them up again; lost when this program stops.
JOBS = {}
_jobs_lock = threading.Lock()
LOST_AFTER = 5  # polls with the job neither queued nor in ComfyUI's history
MAX_VARIATIONS = 8  # images per job (batch_size), to pick the best from


def variations(v):
    try:
        return min(MAX_VARIATIONS, max(1, int(v)))
    except (TypeError, ValueError):
        return 1


# ---------------------------------------------------------------- settings and store
def default_store():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", "")) / "Anywhere RPG"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Anywhere RPG"
    return Path.home() / ".config" / "Anywhere RPG"


def load_settings():
    s = {"comfy": "http://127.0.0.1:8188", "remover": "auto",
         "kinds": {k: {"family": "flux2-klein", "files": {}, "variations": 1} for k in PROFILES}}
    if SETTINGS.exists():
        try:
            saved = json.loads(SETTINGS.read_text("utf-8"))
            s.update({k: v for k, v in saved.items() if k in ("comfy", "remover")})
            for k, v in (saved.get("kinds") or {}).items():
                if k in s["kinds"] and isinstance(v, dict):
                    s["kinds"][k] = {"family": v.get("family", "flux2-klein"), "files": dict(v.get("files") or {}),
                                     "variations": variations(v.get("variations", 1))}
        except (ValueError, OSError):
            pass
    return s


def save_settings(s):
    SETTINGS.write_text(json.dumps(s, indent=2) + "\n", "utf-8")


def sources(store):
    """[{id, label, dir, data}]: workspaces, the New Game staging area and every save that has images."""
    out = []
    if WORK.is_dir():
        seen = {}
        for d in sorted((p for p in WORK.iterdir() if (p / "scenario.json").exists()), key=lambda p: p.stat().st_ctime):
            label = "Workspace: " + scenario_name(d / "scenario.json", "name")
            seen[label] = seen.get(label, 0) + 1
            out.append({"id": "work/" + d.name, "dir": d, "data": d / "scenario.json",
                        "label": label + (f" ({seen[label]})" if seen[label] > 1 else "")})
    st = store / "staging"
    if (st / "scenario.json").exists():
        out.append({"id": "staging", "dir": st, "data": st / "scenario.json",
                    "label": "New Game: " + scenario_name(st / "scenario.json", "name")})
    saves = store / "saves"
    if saves.is_dir():
        for d in sorted(p for p in saves.iterdir() if p.is_dir() and (p / "media").is_dir()):
            data = [f for f in d.glob("*.json") if not f.name.endswith(".meta.json")]
            data = max(data, key=lambda f: f.stat().st_mtime) if data else None
            name = scenario_name(data, "scenarioName") if data else "?"
            out.append({"id": "saves/" + d.name, "dir": d, "data": data, "label": f"Save {d.name}: {name}"})
    return out


def scenario_name(path, key):
    try:
        return str(json.loads(path.read_text("utf-8")).get(key) or path.parent.name)
    except (ValueError, OSError):
        return path.parent.name


def find_source(store, sid):
    return next((s for s in sources(store) if s["id"] == sid), None)


def new_workspace(name):
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:60] or "scenario"
    WORK.mkdir(exist_ok=True)
    d, n = WORK / slug, 2
    while d.exists():
        d, n = WORK / f"{slug}-{n}", n + 1
    return d


def import_zip(data):
    """A scenario zip (scenario.json + media/<id>/<file>) -> a new workspace. Returns its source id."""
    z = zipfile.ZipFile(io.BytesIO(data))
    try:
        scn = json.loads(z.read("scenario.json"))
    except KeyError:
        raise ValueError("no scenario.json at the top of that zip")
    d = new_workspace(str(scn.get("name") or "scenario"))
    (d / "media").mkdir(parents=True)
    (d / "scenario.json").write_bytes(z.read("scenario.json"))
    for n in z.namelist():
        parts = n.split("/")
        if (len(parts) == 3 and parts[0] == "media" and ID_RE.match(parts[1])
                and re.match(r"^[A-Za-z0-9_.-]+\.(webp|png)$", parts[2])):
            (d / "media" / parts[1]).mkdir(exist_ok=True)
            (d / "media" / parts[1] / parts[2]).write_bytes(z.read(n))
    return "work/" + d.name


def copy_to_workspace(src):
    """The scenario and images of a game source -> a new workspace the game won't touch."""
    if src["id"].startswith("work/"):
        raise ValueError("that is already a workspace")
    scn = json.loads(src["data"].read_text("utf-8"))
    if "regions" not in scn:
        raise ValueError("only New Game scenarios can be copied, not saves")
    d = new_workspace(str(scn.get("name") or "scenario"))
    shutil.copytree(src["dir"] / "media", d / "media")
    shutil.copyfile(src["data"], d / "scenario.json")
    return "work/" + d.name


def export_zip(src):
    """A workspace -> zip bytes for New Game -> Import."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(src["data"], "scenario.json")
        for f in sorted((src["dir"] / "media").rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(src["dir"]).as_posix())
    return buf.getvalue()


# ---------------------------------------------------------------- what needs an image
def disk_media(src):
    """media folder id -> (kind, path): the image file each media folder holds."""
    on_disk = {}
    media = src["dir"] / "media"
    if media.is_dir():
        for d in media.iterdir():
            if d.is_dir():
                for f in d.iterdir():
                    m = IMAGE_RE.match(f.name)
                    if m and m["id"] == d.name:
                        on_disk[d.name] = (m["kind"], f)
    return on_disk


def media_names_path(src):
    return src["dir"] / "media-names.json"


def load_media_names(src):
    """The sidecar beside scenario.json: media folder id -> template name at keep time."""
    try:
        d = json.loads(media_names_path(src).read_text("utf-8"))
    except (ValueError, OSError):
        return {}
    return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}


def save_media_names(src, names):
    media_names_path(src).write_text(json.dumps(names, indent=2, sort_keys=True) + "\n", "utf-8")


def snapshot_names(path):
    """id -> template name for one scenario file (a regen snapshot or the current one)."""
    try:
        things = {}
        index_things(json.loads(path.read_text("utf-8")), things)
    except (ValueError, OSError):
        return {}
    return {i: str(o.get("name") or i) for i, o in things.items()}


def backfill_media_names(src, things, on_disk):
    """The sidecar names for the media folders on disk, backfilling the ones it lacks from the
    scenario snapshots in the workspace (scenario.json.bak*, oldest to newest, then the current
    scenario) and writing the resolutions into it. A regen re-issues template ids, but a
    template's name is stable, so the name is what still matches the current scenario. Existing
    sidecar entries are kept as they are, and only workspaces are written, never saves.
    Returns the names and how many folders were resolved."""
    names = load_media_names(src)
    missing = sorted(i for i in on_disk if i not in names)
    if not missing:
        return names, 0
    known = {}
    baks = sorted((p for p in src["dir"].glob("scenario.json.bak*") if p.is_file()),
                  key=lambda p: (p.stat().st_mtime, p.name))
    for p in baks:
        known.update(snapshot_names(p))
    known.update({i: str(o.get("name") or i) for i, o in things.items()})
    add = {i: known[i] for i in missing if i in known}
    if add and str(src.get("id") or "").startswith("work/"):
        names.update(add)
        save_media_names(src, names)
    return names, len(add)


def record_media_name(src, iid):
    """A keep also writes the template's name into the workspace sidecar, so the image still
    matches after a regen re-issues the template ids (see backfill_media_names)."""
    if not str(src.get("id") or "").startswith("work/") or not src.get("data"):
        return
    try:
        things = {}
        index_things(json.loads(src["data"].read_text("utf-8")), things)
    except (ValueError, OSError):
        return
    o = things.get(iid)
    if not o:
        return
    names = load_media_names(src)
    name = str(o.get("name") or iid)
    if names.get(iid) != name:
        names[iid] = name
        save_media_names(src, names)


def index_things(o, out):
    if isinstance(o, dict):
        i = o.get("id")
        if isinstance(i, str) and i.split("_")[0] in PREFIX_KIND and i not in out:
            out[i] = o
        for v in o.values():
            index_things(v, out)
    elif isinstance(o, list):
        for v in o:
            index_things(v, out)


def describe(kind, o):
    """The text the game puts in ${DESC}; for creatures, only what they look like (a name and a
    gender push the model towards a person)."""
    if kind == "portrait" and subject_noun(o) == "creature":
        return o.get("physicalDescription") or o.get("description") or o.get("name") or ""
    if kind == "portrait":
        g = o.get("gender")
        who = f"{o.get('name', '')} ({g})" if g else o.get("name", "")
        return f"{who}: {o.get('physicalDescription') or o.get('description') or ''}".strip()
    return o.get("physicalDescription") or o.get("description") or o.get("name") or ""


def subject_noun(o):
    anim = (o.get("animationId") or "").lower()
    if anim and not re.search(r"(man|woman|boy|girl|child|kid|person|human)$", anim):
        return "creature"
    ages = {a.lower() for a in ((o.get("voiceProfile") or {}).get("age") or [])}
    young = bool(ages) and ages <= {"child", "kid", "teen"}
    g = (o.get("gender") or "").lower()
    if g == "female":
        return "girl" if young else "woman"
    if g == "male":
        return "boy" if young else "man"
    return "person"


def list_items(src):
    data = json.loads(src["data"].read_text("utf-8")) if src["data"] else {}
    things = {}
    index_things(data, things)
    on_disk = disk_media(src)
    # Media is filed under the template id of its keep, and a regen re-issues ids, so folders the
    # sidecar lacks get their template's name backfilled from the snapshots on disk; the current
    # templates then match their media by id first and by that name otherwise.
    names, _ = backfill_media_names(src, things, on_disk)
    files = {i: on_disk[i] for i in things if i in on_disk}
    free = sorted(i for i in things if i not in files)
    loose = {}  # media folders no current template claims: still listed, named by their id
    for fid in sorted(set(on_disk) - set(files)):
        want, disk = names.get(fid), on_disk[fid]
        hit = next((i for i in free if want and things[i].get("name") == want
                    and disk[0] == PREFIX_KIND[i.split("_")[0]]), None)
        if hit is None:
            loose[fid] = disk
        else:
            files[hit] = disk
            free.remove(hit)
    sizes = {t["id"]: t.get("size") for t in data.get("objectTemplates", []) if isinstance(t, dict)}
    fmt = ((data.get("imageSettings") or {}).get("promptFormat") or "").strip()
    for i, o in list(things.items()):
        # Drawn without an image of their own: NPCs spawned from a template (the template's portrait
        # is used) and doors. Listed only if an old image is still on disk.
        if i not in files and (str(o.get("templateId") or "").startswith(NPC_TEMPLATE_PREFIXES)
                               or (i.startswith("otpl_") and o.get("door"))):
            del things[i]
    items = []
    for i in sorted(set(things) | set(loose)):
        o = things.get(i, {})
        disk = files.get(i) or loose.get(i)
        kind = disk[0] if disk else PREFIX_KIND[i.split("_")[0]]
        f = disk[1] if disk else None
        size = sizes.get(i) or o.get("size") or [1, 1]
        items.append({
            "id": i, "kind": kind, "name": o.get("name") or i, "desc": describe(kind, o),
            "aspect": round((size[0] + 0.5) / (size[1] + 0.5), 4) if kind == "sprite" else 1,
            "subject": subject_noun(o) if kind == "portrait" else None,
            "file": f.name if f else None, "mtime": int(f.stat().st_mtime) if f else 0,
            "known": i in things,
            "note": ("Drawn on the map with a built-in vehicle sheet, not this image."
                     if kind == "sprite" and o.get("vehicle") and o.get("sheet") else None),
        })
    return {"items": items, "promptFormat": fmt}


# ---------------------------------------------------------------- ComfyUI
def comfy(url, path, body=None, timeout=60):
    req = urllib.request.Request(url.rstrip("/") + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def object_info(url, refresh=False):
    with _lock:
        if refresh or url not in _info_cache:
            _info_cache[url] = json.loads(comfy(url, "/object_info"))
        return _info_cache[url]


def model_menu(url, refresh=False):
    info = object_info(url, refresh)
    fams = {}
    for key, fam in sim.FAMILIES.items():
        detected, missing = sim.detect(info, fam)
        roles = []
        for role, (std, node, inp, pats) in fam["files"].items():
            names = sim.options(info, node, inp)
            hits = [n for n in names if any(re.search(p, n, re.I) for p in pats)]
            roles.append({"role": role, "folder": fam["folders"][role], "detected": detected[role],
                          "options": hits + [n for n in names if n not in hits], "matches": len(hits)})
        fams[key] = {"title": fam["title"].replace("Better Images: ", ""), "summary": fam["summary"],
                     "kinds": list(fam["kinds"]), "roles": roles, "missing": missing,
                     "loaderInstalled": all(fam["files"][r][1] in info for r in fam["files"])}
    removers = {k: bool(v["node"] and v["node"] in info) for k, v in sim.REMOVERS.items()}
    removers["none"] = True
    return {"families": fams, "removers": removers, "autoRemover": sim.pick_remover(info, None)}


def prompt_style(family, model):
    if family in NATURAL_FAMILIES:
        return "natural"
    return "anime" if ANIME_RE.search(model or "") else "tags"


def snap_size(base, aspect):
    snap = lambda v: max(128, round(v / 64) * 64)
    if aspect == 1:
        return base, base
    return (base, snap(base / aspect)) if aspect > 1 else (snap(base * aspect), base)


def subject_prompt(family, files, kind, noun):
    """(prompt template with ${DESC}, extra negative) for a subject, before the world's prompt format."""
    fam = sim.FAMILIES[family]
    style = prompt_style(family, files[next(iter(fam["files"]))])
    special = SPECIAL_SUBJECTS.get(noun)
    if special:
        return special[0]["natural" if style == "natural" else "tags"], special[1]
    template = fam["prompts"][kind]
    if noun in ("none", "custom") or noun not in SUBJECTS[style]["pos"]:
        return template, ""
    words = SUBJECTS[style]
    return f"{words['pos'][noun]}{' ' if family in NATURAL_FAMILIES else ', '}{template}", words["neg"][noun]


def format_desc(desc, fmt):
    """The world's image prompt format, applied as Anywhere RPG 1.0 does: to the description that
    fills ${DESC}, for every image type (0.18 skipped map objects)."""
    fmt = (fmt or "").strip()
    if not fmt:
        return desc
    return desc.join(fmt.split("${prompt}")) if "${prompt}" in fmt else f"{fmt} {desc}"


def resolve_files(info, family, wanted):
    fam = sim.FAMILIES[family]
    detected, _ = sim.detect(info, fam)
    return {r: (wanted or {}).get(r) or detected[r] for r in fam["files"]}


def build(req, settings, url):
    kind, family = req["kind"], req["family"]
    fam = sim.FAMILIES[family]
    if kind not in fam["kinds"]:
        raise ValueError(f"{family} has no {kind} workflow")
    info = object_info(url)
    files = resolve_files(info, family, req.get("files"))
    remover = settings.get("remover") or "auto"
    remover = sim.pick_remover(info, None) if remover == "auto" else remover
    wf = sim.workflow(fam, files, kind, remover)

    noun = (req.get("subject") or "auto") if kind == "portrait" else "none"
    if noun == "auto":
        noun = req.get("autoSubject") or "person"
    if noun == "custom":  # the card's own prompt; ${DESC} still stands for the description
        template, negative_extra = str(req.get("customPrompt") or ""), str(req.get("customNegative") or "")
        if not template.strip():
            raise ValueError("the custom prompt is empty")
    else:
        template, negative_extra = subject_prompt(family, files, kind, noun)
    prompt = template.replace("${DESC}", format_desc(req["desc"], req.get("promptFormat")))

    base = max(v for n in wf.values() for k, v in n["inputs"].items() if k in ("width", "height"))
    w, h = snap_size(base, float(req.get("aspect") or 1))
    seed = random.randrange(10 ** 12)
    n = variations(req.get("variations"))
    vals = {"PROMPT": prompt, "WIDTH": w, "HEIGHT": h, "SEED": seed}
    negative, batched = "", 0
    for node in wf.values():  # fill <input>=TOKEN slots from node titles, as the game does
        title = node.get("_meta", {}).get("title", "")
        for inp, tok in re.findall(r"(\w+)=(\w+)", title):
            if tok in vals:
                node["inputs"][inp] = vals[tok]
        if "width=WIDTH" in title and "batch_size" in node["inputs"]:  # the empty latent
            node["inputs"]["batch_size"] = n
            batched += 1
        if title == "Negative":
            parts = [p for p in (node["inputs"]["text"], negative_extra) if p]
            node["inputs"]["text"] = negative = ", ".join(parts)
    if n > 1 and not batched:
        raise ValueError("this workflow has no batch size to set")
    # ComfyUI draws a whole batch from one seed: variation k is the k-th noise of that seed (the same
    # seed with "Latent From Batch" at index k redraws it; index 0 is what a batch of one gives).
    return wf, {"prompt": prompt, "negative": negative, "seed": seed, "width": w, "height": h,
                "files": files, "remover": remover,
                "variations": [{"seed": seed, "batch_index": k} for k in range(n)]}


def submit(req, settings, replace=False):
    """Queues one image on ComfyUI and returns the job; poll_jobs() follows it from there.
    One job per image: refuses while the same image is already generating, and a finished result
    is replaced only when the caller says so (Retry), so a second prompt is never drawn."""
    with _jobs_lock:
        prior = [j for j in JOBS.values() if j["source"] == req["source"] and j["id"] == req["id"]]
    if any(j["state"] in ("pending", "running") for j in prior):
        raise ValueError("already generating — wait or Generate first")
    if any(j["state"] == "done" for j in prior) and not replace:
        raise ValueError("a finished result is waiting for review — Retry replaces it")
    url = settings["comfy"]
    wf, meta = build(req, settings, url)
    try:
        # extra_data is kept in ComfyUI's history, so a restarted gallery can find this result again
        tag = {"source": req["source"], "id": req["id"], "kind": req["kind"], "meta": meta}
        r = json.loads(comfy(url, "/prompt", {"prompt": wf, "client_id": CLIENT_PREFIX + uuid.uuid4().hex[:8],
                                              "extra_data": {"anywhere_rpg_gallery": tag}}))
    except urllib.error.HTTPError as e:
        raise RuntimeError("ComfyUI refused the workflow: " + e.read().decode("utf-8", "replace")[:1500])
    job = {"pid": r["prompt_id"], "url": url, "source": req["source"], "id": req["id"], "kind": req["kind"],
           "state": "pending", "position": None, "submitted": time.time(), "started": None, "finished": None,
           "error": None, "meta": meta, "imgs": [], "pngs": {}, "misses": 0}
    with _jobs_lock:
        replaced = [j["pid"] for j in JOBS.values() if j["source"] == job["source"] and j["id"] == job["id"]]
        for pid in replaced:
            JOBS.pop(pid, None)  # one job per image; a newer one replaces an unreviewed result
        JOBS[job["pid"]] = job
    for pid in replaced:  # a replaced result counts as discarded, so adopt() never brings it back
        mark_reviewed(pid)
    return public(job)


def public(job):
    now = time.time()
    end = job["finished"] or now
    return {**{k: job[k] for k in ("pid", "source", "id", "kind", "state", "position", "error", "meta")},
            "count": len(job.get("imgs") or []),
            "waited": round((job["started"] or end) - job["submitted"]),
            "elapsed": round(end - job["started"]) if job["started"] else 0}


def poll_jobs():
    """Updates every unfinished job from ComfyUI's queue and history. Returns ComfyUI queue totals."""
    with _jobs_lock:
        active = [j for j in JOBS.values() if j["state"] in ("pending", "running")]
    totals = {}
    for url in {j["url"] for j in active}:
        q = json.loads(comfy(url, "/queue"))
        running = {e[1] for e in q.get("queue_running", [])}
        pending = sorted(q.get("queue_pending", []), key=lambda e: e[0])
        position = {e[1]: n + 1 for n, e in enumerate(pending)}
        totals = {"running": len(running), "pending": len(pending)}
        for j in (j for j in active if j["url"] == url):
            if j["pid"] in running:
                if j["state"] != "running":
                    j["state"], j["started"], j["position"] = "running", time.time(), None
            elif j["pid"] in position:
                j["state"], j["position"] = "pending", position[j["pid"]]
            else:
                finish(j)
    return totals


def finish(j):
    try:
        hist = json.loads(comfy(j["url"], f"/history/{j['pid']}")).get(j["pid"])
    except urllib.error.URLError:
        return
    j["started"] = j["started"] or time.time()
    if not hist:
        j["misses"] += 1
        if j["misses"] >= LOST_AFTER:
            j["state"], j["error"], j["finished"] = "error", "ComfyUI dropped this job (restarted or cleared?)", time.time()
        return
    status = hist.get("status", {})
    imgs = output_images(hist)
    if status.get("status_str") == "error" or not imgs:
        msgs = [m[1].get("exception_message", "") for m in status.get("messages", []) if m[0] == "execution_error"]
        interrupted = any(m[0] == "execution_interrupted" for m in status.get("messages", []))
        j["error"] = ("Cancelled" if interrupted else "ComfyUI error: " + ("; ".join(msgs) or "no image produced"))
        j["state"], j["finished"] = "error", time.time()
        return
    j["imgs"] = imgs  # every variation; fetched from ComfyUI when first shown (result_png)
    j["state"], j["finished"] = "done", time.time()


def output_images(hist):
    """The saved images of a history entry, in batch order (temp previews left out)."""
    return [i for o in hist.get("outputs", {}).values() for i in o.get("images", []) if i.get("type") == "output"]


def load_state():
    try:
        return set(json.loads(STATE.read_text("utf-8")).get("reviewed", []))
    except (ValueError, OSError):
        return set()


def mark_reviewed(pid):
    with _lock:
        try:
            done = json.loads(STATE.read_text("utf-8")).get("reviewed", [])
        except (ValueError, OSError):
            done = []
        if pid not in done:
            done.append(pid)
        STATE.write_text(json.dumps({"reviewed": done[-5000:]}, indent=0) + "\n", "utf-8")


def legacy_tag(wf, items):
    """For results queued before jobs were tagged: the item whose description is in the prompt."""
    kind = next((n["inputs"].get("filename_prefix", "").replace("anywhere-rpg-", "") for n in wf.values()
                 if n.get("class_type") == "SaveImage"), "")
    text = next((n["inputs"].get("text", "") for n in wf.values() if "text=PROMPT" in n.get("_meta", {}).get("title", "")), "")
    hits = [i for i in items if i["kind"] == kind and i["desc"] and i["desc"] in text]
    if not hits:
        return None
    it = max(hits, key=lambda i: len(i["desc"]))
    size = next((n["inputs"] for n in wf.values() if "width=WIDTH" in n.get("_meta", {}).get("title", "")), {})
    model = next((v for n in wf.values() for k, v in n["inputs"].items()
                  if f"{k}=MODEL" in n.get("_meta", {}).get("title", "")), "")
    return {"id": it["id"], "kind": kind, "meta": {"prompt": text, "negative": "", "seed": 0, "remover": "",
                                                   "width": size.get("width", 0), "height": size.get("height", 0),
                                                   "files": {"model": model}}}


def adopt(src, url):
    """Picks up finished results from ComfyUI's history that this run doesn't know about (the
    gallery or the page was restarted, or a New Game reset wiped what the game had saved): the
    newest per image, if newer than the image on disk and not already kept or discarded. Returns
    how many were added."""
    hist = json.loads(comfy(url, "/history?max_items=2000", timeout=120))
    items = {i["id"]: i for i in list_items(src)["items"]}
    reviewed = load_state()
    with _jobs_lock:
        known = set(JOBS) | {(j["source"], j["id"]) for j in JOBS.values()}
    best = {}
    for pid, h in hist.items():
        p = h.get("prompt") or []
        if pid in known or pid in reviewed or len(p) < 4 or not isinstance(p[3], dict):
            continue
        extra = p[3]
        mine = str(extra.get("client_id", "")).startswith(CLIENT_PREFIX)
        status = h.get("status", {})
        imgs = output_images(h)
        if status.get("status_str") != "success" or not imgs:
            continue
        # the game's own results are matched by the description in their prompt; they come back
        # only when the image on disk is older (lost to a New Game reset, say)
        tag = (extra.get("anywhere_rpg_gallery") if mine else None) or legacy_tag(p[2], items.values())
        if not tag or tag["id"] not in items:
            continue
        it = items[tag["id"]]
        created = (extra.get("create_time") or 0) / 1000
        if (src["id"], it["id"]) in known or (it["file"] and created <= it["mtime"]):
            continue
        times = [m[1].get("timestamp", 0) / 1000 for m in status.get("messages", []) if isinstance(m[1], dict)]
        if created > best.get(it["id"], {}).get("submitted", -1):
            best[it["id"]] = {"pid": pid, "url": url, "source": src["id"], "id": it["id"], "kind": tag["kind"],
                              "state": "done", "position": None, "submitted": created,
                              "started": min(times) if times else created, "finished": max(times) if times else created,
                              "error": None, "meta": tag["meta"], "imgs": imgs, "pngs": {}, "misses": 0}
    with _jobs_lock:
        for j in best.values():
            JOBS[j["pid"]] = j
    return len(best)


def result_png(j, index=0):
    """Variation <index> of a finished job, fetched from ComfyUI's /view on first use."""
    imgs = j.get("imgs") or []
    if not 0 <= index < len(imgs):
        raise LookupError("no such variation")
    if index not in j["pngs"]:
        q = urllib.parse.urlencode({k: imgs[index][k] for k in ("filename", "subfolder", "type")})
        j["pngs"][index] = comfy(j["url"], "/view?" + q, timeout=120)
    return j["pngs"][index]


def cancel(pid):
    with _jobs_lock:
        j = JOBS.get(pid)
    if not j:
        return
    if j["state"] == "pending":
        comfy(j["url"], "/queue", {"delete": [pid]})
    elif j["state"] == "running":
        comfy(j["url"], "/interrupt", {"prompt_id": pid})  # only stops this job, not someone else's
    with _jobs_lock:
        JOBS.pop(pid, None)


def prioritize(pid):
    """Moves a waiting job to just behind whatever is running (Generate first). ComfyUI cannot
    reorder its queue, so the pending queue is drained and re-posted with that job first. Every
    re-post comes back with a new prompt id, so each tracked job's pid is remapped in JOBS (state
    and position tracking kept); the tag in extra_data is re-posted unchanged, so the result is
    still harvested by tag. If a re-post fails, the rest are still put back in order and the
    failure is reported — a job is never lost silently."""
    with _jobs_lock:
        j = JOBS.get(pid)
    if not j:
        raise LookupError("no such job")
    q = json.loads(comfy(j["url"], "/queue"))
    running = {e[1] for e in q.get("queue_running", [])}
    pending = sorted(q.get("queue_pending", []), key=lambda e: e[0])
    waiting = {e[1] for e in pending}
    if pid in running or pid not in waiting:
        raise ValueError("that job is running or finished already")
    order = [next(e for e in pending if e[1] == pid)] + [e for e in pending if e[1] != pid]
    comfy(j["url"], "/queue", {"delete": sorted(waiting)})  # drain, then re-post in the new order
    remap, why = {}, None
    for e in order:
        try:
            r = json.loads(comfy(j["url"], "/prompt", {"prompt": e[2], "extra_data": e[3]}))
            remap[e[1]] = r["prompt_id"]
        except (urllib.error.URLError, OSError, ValueError) as ex:
            why = why or str(ex)
    with _jobs_lock:
        for old, new in remap.items():
            job = JOBS.pop(old, None)
            if job is not None:
                job["pid"] = new
                JOBS[new] = job
    if why:
        raise RuntimeError(f"ComfyUI refused while re-queuing ({why}); "
                           f"{len(remap)} of {len(order)} jobs were put back")
    return {"ok": True, "pid": remap.get(pid)}


# ---------------------------------------------------------------- writing images
def image_path(src, iid, kind):
    if not ID_RE.match(iid) or kind not in sim.KINDS:
        raise ValueError("bad id or kind")
    return src["dir"] / "media" / iid / f"{iid}-{kind}.webp"


def backup_and_clear(src, iid, kind):
    """Moves the current image to gallery-backups/ and deletes files the game derived from it
    (sprite normal map and outlines), so they are rebuilt from the new image."""
    folder = image_path(src, iid, kind).parent
    if not folder.is_dir():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = BACKUPS / src["id"].replace("/", "_") / stamp
    moved = None
    for f in folder.iterdir():
        if f.is_file() and (f.name.startswith(f"{iid}-{kind}.") or f.name.startswith(f"{iid}-{kind}-")):
            if IMAGE_RE.match(f.name):
                dest.mkdir(parents=True, exist_ok=True)
                moved = shutil.move(str(f), dest / f.name)
            else:
                f.unlink()
    return moved


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    store = None

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json"):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def source(self, q):
        src = find_source(self.store, (q.get("source") or [""])[0])
        if not src:
            raise LookupError("unknown source")
        return src

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/":
                return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                return self.send(200, {
                    "settings": load_settings(), "store": str(self.store),
                    "sources": [{"id": s["id"], "label": s["label"]} for s in sources(self.store)],
                    "kinds": list(sim.KINDS), "profiles": list(PROFILES), "subjects": list(SUBJECT_NOUNS)})
            if u.path == "/api/models":
                return self.send(200, model_menu(load_settings()["comfy"], refresh="refresh" in q))
            if u.path == "/api/items":
                return self.send(200, list_items(self.source(q)))
            if u.path == "/api/jobs":
                try:
                    totals, err = poll_jobs(), None
                except urllib.error.URLError as e:
                    totals, err = {}, f"can't reach ComfyUI: {e.reason}"
                with _jobs_lock:
                    jobs = [public(j) for j in JOBS.values()]
                return self.send(200, {"jobs": jobs, "comfyQueue": totals, "error": err})
            if u.path == "/api/export":
                src = self.source(q)
                if not src["id"].startswith("work/"):
                    raise ValueError("only workspaces can be downloaded")
                name = re.sub(r"[^A-Za-z0-9]+", "-", scenario_name(src["data"], "name")).strip("-") + ".scenario.zip"
                body = export_zip(src)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if u.path == "/api/result":
                j = JOBS.get(q["pid"][0])
                if not j or j["state"] != "done":
                    raise LookupError("no image for that job")
                return self.send(200, result_png(j, int((q.get("i") or ["0"])[0])), "image/png")
            if u.path == "/media":
                src = self.source(q)
                iid, name = q["id"][0], q["file"][0]
                m = IMAGE_RE.match(name)
                if not (ID_RE.match(iid) and m and m["id"] == iid):
                    raise ValueError("bad file")
                f = src["dir"] / "media" / iid / name
                return self.send(200, f.read_bytes(), "image/webp" if name.endswith(".webp") else "image/png")
            return self.send(404, {"error": "not found"})
        except (LookupError, ValueError, KeyError, OSError) as e:
            return self.send(400, {"error": str(e)})
        except urllib.error.URLError as e:
            return self.send(502, {"error": f"can't reach ComfyUI: {e.reason}"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/api/settings":
                s = load_settings()
                new = json.loads(self.body())
                if "comfy" in new:
                    s["comfy"] = str(new["comfy"]).strip().rstrip("/")
                if new.get("remover") in ("auto", *sim.REMOVERS):
                    s["remover"] = new["remover"]
                for k, v in (new.get("kinds") or {}).items():
                    if k in s["kinds"] and v.get("family") in sim.FAMILIES:
                        s["kinds"][k] = {"family": v["family"], "files": {r: n for r, n in (v.get("files") or {}).items()
                                                                          if r in sim.FAMILIES[v["family"]]["files"] and n},
                                         "variations": variations(v.get("variations", s["kinds"][k]["variations"]))}
                save_settings(s)
                return self.send(200, s)
            if u.path == "/api/submit":
                req = json.loads(self.body())
                if req.get("family") not in sim.FAMILIES or req.get("kind") not in sim.KINDS:
                    raise ValueError("bad family or kind")
                if not find_source(self.store, req.get("source", "")) or not ID_RE.match(req.get("id", "")):
                    raise ValueError("bad source or id")
                return self.send(200, submit(req, load_settings(), replace=bool(req.get("replace"))))
            if u.path == "/api/forget":  # kept or discarded
                with _jobs_lock:
                    JOBS.pop(q["pid"][0], None)
                mark_reviewed(q["pid"][0])
                return self.send(200, {"ok": True})
            if u.path == "/api/import":
                return self.send(200, {"source": import_zip(self.body())})
            if u.path == "/api/workspace":
                return self.send(200, {"source": copy_to_workspace(self.source(q))})
            if u.path == "/api/template":  # to start a custom prompt from another subject's
                req = json.loads(self.body())
                if req.get("family") not in sim.FAMILIES or req.get("subject") not in SUBJECT_NOUNS:
                    raise ValueError("bad family or subject")
                files = resolve_files(object_info(load_settings()["comfy"]), req["family"], req.get("files"))
                prompt, negative = subject_prompt(req["family"], files, "portrait", req["subject"])
                return self.send(200, {"prompt": prompt, "negative": negative})
            if u.path == "/api/adopt":
                return self.send(200, {"added": adopt(self.source(q), load_settings()["comfy"])})
            if u.path == "/api/cancel":
                cancel(q["pid"][0])
                return self.send(200, {"ok": True})
            if u.path == "/api/priority":  # Generate first: move a waiting job just behind what's running
                req = json.loads(self.body() or b"{}")
                return self.send(200, prioritize(req.get("pid") or ""))
            if u.path in ("/api/save", "/api/delete"):
                src = self.source(q)
                iid, kind = q["id"][0], q["kind"][0]
                path = image_path(src, iid, kind)
                data = self.body() if u.path == "/api/save" else None
                if data is not None and not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
                    raise ValueError("expected a WebP image")
                with _lock:
                    backup = backup_and_clear(src, iid, kind)
                    if data is not None:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                        record_media_name(src, iid)
                    elif path.parent.is_dir() and not any(path.parent.iterdir()):
                        path.parent.rmdir()
                return self.send(200, {"ok": True, "backup": str(backup) if backup else None})
            return self.send(404, {"error": "not found"})
        except (LookupError, ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
            return self.send(400, {"error": str(e)})
        except urllib.error.URLError as e:
            return self.send(502, {"error": f"can't reach ComfyUI: {e.reason}"})
        except RuntimeError as e:
            return self.send(502, {"error": str(e)})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--store", type=Path, default=default_store(), help="the game's data folder")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if not a.store.is_dir():
        sys.exit(f"No Anywhere RPG data folder at {a.store} (use --store)")
    Handler.store = a.store
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Image Gallery on {url}  (data: {a.store})  Ctrl+C to stop")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
