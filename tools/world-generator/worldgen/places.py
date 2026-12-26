"""Place packs: the generator's buildings, cut out of finished builds, as data the
running game can put down when a player walks up to a place it has not laid out yet.

An open world (Anywhere RPG 1.x) lays a place out with one model call that draws
every room and every piece of furniture. The ``place-packs`` code mod answers
that call's drawing half from a pack instead, and keeps the call for the people.

A pack is a folder:

    places.json      {"format": 1, "templates": [...], "places": [...]}
    sprites/*.webp   the shipped art, one file per distinct image

A place is one building or compound in its own frame: ``size`` cells from
[0, 0], its storeys and cellars standing beside it (east of ``size``), every
region with a readable ``name`` and a local ``id``, and every object a row
``[template index, x, y, w, h, rot, link]`` where ``link`` is the index of the
stairs object it leads to (-1 for none). Nothing in it names the world it was
built in, so the mod can put it anywhere.

``crop`` reads any built scenario, so a pack may also hold a building somebody
drew in the Scenario Editor (``worldgen places add``)."""
import hashlib
import json
import os
import re
import zipfile

from .native import opening_sides

FORMAT = 1
# what the game's own places can hold: three tiles of 32 cells on a side
MAX_SIDE = 96
# the free cells kept round a place, so its doors open onto something
MARGIN = 2
# cells between one plane and the next, beside the place itself
PLANE_GAP = 4

REGION_KEYS = ("wall", "ground", "groundTexture", "groundColor", "wallColor",
               "surface", "shape", "door", "ambience")
TEMPLATE_KEYS = ("name", "description", "physicalDescription", "size",
                 "walkability", "forSleep", "craftStation", "maxHp", "light",
                 "heightM", "tags")
# an object with one of these tags holds things. It ships without its
# ``description``: the game fills in whatever lacks one, contents included, so
# the world itself decides what is in the chest.
CONTAINER_TAGS = {"storage", "chest", "wardrobe", "crate", "barrel", "shelf",
                  "larder", "cabinet"}

# The running game draws and sounds these walls and no others: a scenario's
# ``timber`` is mended on import, a live world's stops the picture.
WALLS = {"wood", "brick", "stone", "steel"}
GROUNDS = {"grass", "dirt", "gravel", "wood", "stone"}
WALL_WORDS = {"timber": "wood", "metal": "steel"}
# what a compound is built of, where the recipe alone does not say
RECIPE_WALLS = {"castle.courtyard": "stone", "manor.u": "stone", "merchant.house": "brick",
                "station.research": "steel", "agri.station": "steel", "clinic.spine": "brick"}

# what a wing is called on the player's map
WING_LABELS = {
    "farm.house.industrial": "Farmhouse", "farm.sheds.industrial": "Farm sheds",
    "inn.front": "Front range", "stables.yard": "Stables",
    "stables.loft": "Stables", "sleeping.inn": "Guest wing",
    "brew.house": "Brewhouse range", "merchant.shop": "Shop range",
    "merchant.living": "Living range", "manor.hall": "Great range",
    "manor.family": "Family wing", "manor.service": "Service wing",
    "castle.gatehouse": "Gatehouse", "castle.lodgings": "Servants' lodgings",
    "castle.tower": "Tower", "castle.storetower": "Store tower",
    "castle.hall": "Great range", "castle.keep": "Keep",
    "castle.kitchens": "Kitchen range", "castle.barracks": "Barracks range",
    "farm.house": "Farmhouse", "farm.longhouse": "Longhouse",
    "farm.barn": "Barn range", "clinic.entry": "Entrance block",
    "clinic.care": "Care wing", "clinic.service": "Service wing",
    "ranch.house": "Ranch house", "ranch.sheds": "Ranch sheds",
    "ranch.barn": "Barn block", "station.entry": "Entry module",
    "station.lab": "Laboratory module", "station.quarters": "Quarters module",
    "station.support": "Support module", "agri.dome": "Growing dome",
}


class PlaceError(ValueError):
    """A building that cannot become a place, and why."""


def _inside(cell, rect):
    x, y, w, h = rect
    return x <= cell[0] < x + w and y <= cell[1] < y + h


def _rect(region):
    return (*region["position"], *region["size"])


def _holds(outer, inner):
    x, y, w, h = inner
    return _inside((x, y), outer) and _inside((x + w - 1, y + h - 1), outer)


def _label(name, building, wing_label):
    """A region's own words: its name without the building's in front."""
    rest = name[len(building):].strip() if name.startswith(building) else name
    m = re.match(r"^\((upper floor|cellar)(?: (\d+))?\)\s*(.*)$", rest)
    if m:
        plane = "upper floor" if m.group(1) == "upper floor" else "cellar"
        if m.group(2):
            plane += f" {m.group(2)}"
        return m.group(3) or f"{wing_label} {plane}", bool(m.group(3))
    return rest or wing_label, bool(rest)


def crop(scenario, area, labels=None, wall=None):
    """One place out of a built scenario: every region and object standing in
    ``area`` ([x, y, w, h] in the scenario's own cells), and every storey and
    cellar anchored there. ``labels`` maps the scenario's building names to
    what the place calls them; ``wall`` rebuilds it in one material. Returns ``(place, template ids used)``; the
    objects name templates by scenario id until ``Pack.add`` numbers them.

    People stay behind — a place is laid out for whoever the world puts in it
    — and so do keys, locks and doors: the game hangs its own doors."""
    labels = labels or {}
    ax, ay, aw, ah = area
    if aw > MAX_SIDE - 2 * MARGIN or ah > MAX_SIDE - 2 * MARGIN:
        raise PlaceError(f"{aw}x{ah} cells is more than a place can hold")
    regions = scenario["regions"]
    ground = [r for r in regions
              if not r.get("pocket") and _holds(area, _rect(r))]
    ground_ids = {r["id"] for r in ground}
    if not any(r.get("wall") for r in ground):
        raise PlaceError("there is no building in it")
    planes = [r for r in regions if (r.get("pocket") or {}).get("anchor") in ground_ids]

    # (source rect, offset to the place's own frame) for the ground and planes
    frames = [(tuple(area), (-ax, -ay))]
    at = aw + PLANE_GAP
    for p in planes:
        x, y, w, h = _rect(p)
        frames.append(((x, y, w, h), (at - x, -y)))
        at += w + PLANE_GAP

    def shift(rect_or_cell):
        for src, off in frames:
            if (_holds(src, rect_or_cell) if len(rect_or_cell) == 4
                    else _inside(rect_or_cell, src)):
                return off
        return None

    # a building of one room and the room cover the same cells: the building,
    # which comes first, is the one that names it
    buildings = sorted((r["name"] for i, r in enumerate(ground) if r.get("wall") and not any(
        o is not r and o.get("wall") and _holds(_rect(o), _rect(r))
        and (_rect(o) != _rect(r) or j < i) for j, o in enumerate(ground))),
        key=len, reverse=True)
    taken, out_regions, local = set(), [], {}
    chosen = ground + planes + [
        r for r in regions if not r.get("pocket") and r["id"] not in ground_ids
        and any(_holds(_rect(p), _rect(r)) for p in planes)]
    for r in chosen:
        off = shift(_rect(r))
        if off is None:
            continue
        building = next((b for b in buildings if r["name"].startswith(b)), None)
        compound = r["name"].endswith(" Compound") and not r.get("wall")
        if compound:
            label, is_room, wing = "Grounds", False, ""
        elif " Compound " in r["name"]:
            label, is_room, wing = r["name"].split(" Compound ", 1)[1], True, ""
        else:
            wing = labels.get(building, building or "")
            label, is_room = _label(r["name"], building or "", wing)
        label = re.sub(r" \d+$", "", label)
        name = label
        if name.lower() in taken and is_room and wing:
            name = f"{wing} {label[0].lower()}{label[1:]}"
        n, base = 2, name
        while name.lower() in taken:
            name = f"{base} {n}"
            n += 1
        taken.add(name.lower())
        out = {"id": f"r{len(out_regions)}", "name": name}
        local[r["id"]] = out["id"]
        for k in REGION_KEYS:
            if r.get(k) is not None:
                out[k] = r[k]
        if out.get("wall"):
            out["wall"] = wall or WALL_WORDS.get(out["wall"], out["wall"])
        x, y, w, h = _rect(r)
        out["position"], out["size"] = [x + off[0], y + off[1]], [w, h]
        # the running game keeps which side of the cell each opening is on
        out["openings"] = [[o[0] + off[0], o[1] + off[1], side]
                           for o in r.get("openings") or [] for side in opening_sides(r, o)]
        if r.get("pocket"):
            out["pocket"] = {"anchor": r["pocket"]["anchor"],
                             "level": r["pocket"]["level"]}
        out_regions.append(out)
    for out in out_regions:
        if "pocket" in out:
            out["pocket"]["anchor"] = local[out["pocket"]["anchor"]]

    templates = {t["id"]: t for t in scenario["objectTemplates"]}
    objects, index, used = [], {}, []
    for e in scenario["entities"]:
        t = templates.get(e.get("templateId"))
        if e.get("type") != "object" or t is None or t.get("door"):
            continue
        cell = [int(e["pos"][0]), int(e["pos"][1])]
        off = shift(cell)
        if off is None:
            continue
        index[e["id"]] = len(objects)
        if t["id"] not in used:
            used.append(t["id"])
        objects.append([t["id"], cell[0] + off[0], cell[1] + off[1],
                        *e["size"], e.get("rot") or 0,
                        (e.get("portal") or {}).get("to") or -1])
    for o in objects:
        if o[6] != -1:
            if o[6] not in index:
                raise PlaceError("a stair leads out of it")
            o[6] = index[o[6]]
    linked = {i for i, o in enumerate(objects) if o[6] != -1}
    for i in linked:
        if objects[objects[i][6]][6] != i:
            raise PlaceError("a stair leads one way only")
    if planes and not linked:
        raise PlaceError("its other storeys have no stairs")

    plane_regions = {local[p["id"]] for p in planes}
    kinds = []
    for t in scenario.get("npcTemplates") or []:
        if t.get("stance") == "hostile":
            continue
        # an animal lives on the ground: never in a loft or a cellar
        homes = [{"region": local[h["regionId"]], "count": h["count"]}
                 for h in t.get("homes") or []
                 if h["regionId"] in local and local[h["regionId"]] not in plane_regions]
        if homes:
            kinds.append({k: t[k] for k in ("name", "description", "physicalDescription",
                                            "animationId", "gender", "stance", "level")
                          if t.get(k) is not None} | {"homes": homes})
    place = {"size": [aw, ah], "regions": out_regions, "objects": objects}
    if kinds:
        place["animals"] = kinds
    return place, used


class Pack:
    """A pack in memory: the shared template table, the sprites by content,
    and the places."""

    def __init__(self):
        self.templates, self.places, self.sprites = [], [], {}
        self._keys = {}

    def _template(self, t, sprite):
        out = {k: t[k] for k in TEMPLATE_KEYS if t.get(k) is not None}
        stairs = re.search(r"\b(stairs|ladder|hatch)( up| down)$", out["name"])
        if stairs:
            out["name"] = stairs.group(0).capitalize()
        if CONTAINER_TAGS & set(out.get("tags") or []):
            out.pop("description", None)
        out.pop("tags", None)
        if sprite:
            name = hashlib.sha256(sprite).hexdigest()[:16] + ".webp"
            self.sprites[name] = sprite
            out["sprite"] = name
        key = json.dumps(out, sort_keys=True)
        if key not in self._keys:
            self._keys[key] = len(self.templates)
            self.templates.append(out)
        return self._keys[key]

    def add(self, meta, place, used, scenario, sprites):
        """``meta`` (id, kinds, band, wealth) and one ``crop``."""
        if any(p["id"] == meta["id"] for p in self.places):
            raise PlaceError(f"there is already a place {meta['id']!r}")
        by_id = {t["id"]: t for t in scenario["objectTemplates"]}
        num = {tid: self._template(by_id[tid], sprites.get(tid)) for tid in used}
        place = dict(place, objects=[[num[o[0]], *o[1:]] for o in place["objects"]])
        self.places.append({**meta, **place})

    def write(self, folder):
        os.makedirs(os.path.join(folder, "sprites"), exist_ok=True)
        for name, data in self.sprites.items():
            with open(os.path.join(folder, "sprites", name), "wb") as f:
                f.write(data)
        self.places.sort(key=lambda p: p["id"])
        rows = ",\n".join(json.dumps(p, ensure_ascii=False, separators=(",", ":"))
                          for p in self.places)
        temps = ",\n".join(json.dumps(t, ensure_ascii=False, separators=(",", ":"))
                           for t in self.templates)
        with open(os.path.join(folder, "places.json"), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write(f'{{"format":{FORMAT},\n"templates":[\n{temps}\n],\n"places":[\n{rows}\n]}}\n')

    @classmethod
    def read(cls, folder):
        self = cls()
        with open(os.path.join(folder, "places.json"), encoding="utf-8") as f:
            data = json.load(f)
        if data.get("format") != FORMAT:
            raise PlaceError(f"{folder}: pack format {data.get('format')!r}, not {FORMAT}")
        self.templates, self.places = data["templates"], data["places"]
        self._keys = {json.dumps(t, sort_keys=True): i for i, t in enumerate(self.templates)}
        for t in self.templates:
            if t.get("sprite"):
                with open(os.path.join(folder, "sprites", t["sprite"]), "rb") as f:
                    self.sprites[t["sprite"]] = f.read()
        return self


def read_zip(path):
    """``(scenario, {template id: sprite bytes})`` of a scenario zip."""
    with zipfile.ZipFile(path) as z:
        scenario = json.loads(z.read("scenario.json"))
        sprites = {}
        for name in z.namelist():
            m = re.match(r"^media/([^/]+)/\1-sprite\.webp$", name)
            if m:
                sprites[m.group(1)] = z.read(name)
    return scenario, sprites


def check(pack):
    """What is wrong with a pack, one line each: the mod trusts these."""
    bad = []
    for p in pack.places:
        w, h = p["size"]
        ids = {r["id"] for r in p["regions"]}
        names = [r["name"].lower() for r in p["regions"]]
        if len(set(names)) != len(names):
            bad.append(f"{p['id']}: two regions share a name")
        if not p.get("kinds"):
            bad.append(f"{p['id']}: no kinds")
        planes = [_rect(r) for r in p["regions"] if "pocket" in r]
        for r in p["regions"]:
            if r.get("wall") and r["wall"] not in WALLS:
                bad.append(f"{p['id']}: {r['name']} has a wall of {r['wall']!r}")
            if r.get("ground") and r["ground"] not in GROUNDS:
                bad.append(f"{p['id']}: {r['name']} has a ground of {r['ground']!r}")
            if "pocket" in r and r["pocket"]["anchor"] not in ids:
                bad.append(f"{p['id']}: {r['name']} hangs from no region")
            if not (_holds((0, 0, w, h), _rect(r))
                    or any(_holds(q, _rect(r)) for q in planes)):
                bad.append(f"{p['id']}: {r['name']} stands outside the place")
        for i, o in enumerate(p["objects"]):
            t = pack.templates[o[0]] if 0 <= o[0] < len(pack.templates) else None
            if t is None:
                bad.append(f"{p['id']}: object {i} has no template")
            elif not ((0 <= o[1] < w and 0 <= o[2] < h)
                      or any(_inside(o[1:3], q) for q in planes)):
                bad.append(f"{p['id']}: {t['name']} stands outside the place")
            if o[6] != -1 and p["objects"][o[6]][6] != i:
                bad.append(f"{p['id']}: stair {i} leads one way only")
    for t in pack.templates:
        if t.get("sprite") and t["sprite"] not in pack.sprites:
            bad.append(f"template {t['name']}: no sprite file")
    return bad


# ------------------------------------------------------------ what to build

# The buildings a one-tile place (32x32 cells) can hold, by band: what the
# place may be called, then its rooms as (name, share, use). The inns, farms,
# manors and castles come from the building library's own recipes.
SMALL = {
    "medieval": [
        ("cottage", ["cottage", "hut", "cabin", "croft", "house", "home", "dwelling", "hovel"],
         [("Hearth room", "medium", "living_room"), ("Bedchamber", "small", "bedroom")]),
        ("smithy", ["smithy", "forge", "blacksmith", "smith", "armourer", "armorer", "farrier"],
         [("Forge", "medium", "forge"), ("Store", "small", "storage"),
          ("Smith's chamber", "small", "bedroom")]),
        ("workshop", ["workshop", "carpenter", "joiner", "wheelwright", "cooper", "woodworker",
                      "craftsman", "sawmill"],
         [("Work floor", "medium", "carpentry"), ("Store", "small", "storage"),
          ("Bedchamber", "small", "bedroom")]),
        ("tavern", ["tavern", "alehouse", "taproom", "pub", "public house", "beer hall"],
         [("Taproom", "large", "taproom"), ("Kitchen", "small", "kitchen"),
          ("Keeper's chamber", "small", "bedroom")]),
        ("chapel", ["chapel", "church", "temple", "hermitage"],
         [("Nave", "large", "chapel"), ("Vestry", "small", "vestry"),
          ("Priest's cell", "small", "bedroom")]),
        ("shop", ["shop", "store", "general store", "trading post", "merchant", "market stall"],
         [("Shop floor", "medium", "general_store"), ("Storeroom", "small", "storage"),
          ("Bedchamber", "small", "bedroom")]),
        ("apothecary", ["apothecary", "herbalist", "healer", "alchemist", "witch", "potion"],
         [("Dispensary", "medium", "apothecary"), ("Still room", "small", "alchemy_lab"),
          ("Bedchamber", "small", "bedroom")]),
        ("guardhouse", ["guardhouse", "guard post", "watch post", "outpost", "gatehouse",
                        "barracks", "toll house", "garrison", "watchtower"],
         [("Guardroom", "medium", "guardroom"), ("Bunk room", "medium", "barracks"),
          ("Armoury", "small", "armoury")]),
        ("bakery", ["bakery", "baker", "mill", "miller"],
         [("Bakehouse", "medium", "bakery"), ("Flour store", "small", "storage"),
          ("Bedchamber", "small", "bedroom")]),
    ],
    "industrial": [
        ("cottage", ["cottage", "cabin", "house", "home", "shack", "dwelling", "homestead"],
         [("Parlour", "medium", "living_room"), ("Kitchen", "small", "kitchen"),
          ("Bedroom", "small", "bedroom")]),
        ("store", ["store", "shop", "general store", "trading post", "merchant"],
         [("Shop floor", "medium", "general_store"), ("Stockroom", "small", "storage"),
          ("Bedroom", "small", "bedroom")]),
        ("saloon", ["saloon", "tavern", "pub", "public house", "bar"],
         [("Bar room", "large", "taproom"), ("Kitchen", "small", "kitchen"),
          ("Bedroom", "small", "bedroom")]),
        ("workshop", ["workshop", "smithy", "blacksmith", "forge", "repair shop", "mill"],
         [("Work floor", "medium", "workshop"), ("Store", "small", "storage"),
          ("Office", "small", "office")]),
    ],
    "modern": [
        ("house", ["house", "home", "cabin", "cottage", "bungalow", "trailer", "dwelling"],
         [("Living room", "medium", "living_room"), ("Kitchen", "small", "kitchen"),
          ("Bedroom", "small", "bedroom")]),
        ("store", ["store", "shop", "convenience store", "gas station", "general store", "market"],
         [("Shop floor", "medium", "general_store"), ("Stockroom", "small", "storage"),
          ("Office", "small", "office")]),
        ("garage", ["garage", "workshop", "mechanic", "repair shop", "auto shop"],
         [("Repair bay", "medium", "garage"), ("Parts store", "small", "storage"),
          ("Office", "small", "office")]),
        ("bar", ["bar", "pub", "diner", "tavern", "roadhouse"],
         [("Bar room", "large", "taproom"), ("Kitchen", "small", "kitchen"),
          ("Office", "small", "office")]),
    ],
    "scifi": [
        ("habitat", ["habitat", "habitation module", "shelter", "hab", "dwelling", "home", "house"],
         [("Common room", "medium", "living_room"), ("Galley", "small", "galley"),
          ("Bunk room", "medium", "crew_quarters")]),
        ("workshop", ["workshop", "fabricator", "repair bay", "machine shop", "garage"],
         [("Fabrication bay", "medium", "fabricator"), ("Parts store", "small", "storage"),
          ("Bunk room", "medium", "crew_quarters")]),
        ("outpost", ["outpost", "guard post", "relay", "checkpoint", "listening post",
                     "comms station"],
         [("Control room", "medium", "control_room"), ("Security office", "small", "security_office"),
          ("Bunk room", "medium", "crew_quarters")]),
    ],
}


def small_plan(band, wealth):
    """One settlement holding every small building of a band."""
    from worldgen.freeze import freeze_plan
    from worldgen import library as library_mod
    lib = library_mod.load()
    recipe = next(r for r in lib.buildings.values() if band in r["bands"])
    plan = freeze_plan(recipe, band, wealth, lib=lib)
    cottage = plan["buildings"][1]          # the player's own bed
    zone = plan["zones"][0]
    zone["buildings"] = [zone["buildings"][1]]
    plan["compounds"], plan["buildings"] = [], [cottage]
    wall = "steel" if band == "scifi" else "wood"
    for key, _kinds, rooms in SMALL[band]:
        name = f"Small {key}"
        zone["buildings"].append({"name": name, "kind": key, "sizeClass": "medium",
                                  "purpose": f"the {key} itself", "storeys": 1,
                                  "yard": None, "wealth": wealth})
        plan["buildings"].append({
            "name": name, "wall": wall, "ground": "wood",
            "rooms": [{"name": n, "share": s, "purpose": "p", "use": u} for n, s, u in rooms],
            "connections": [[rooms[0][0], r[0]] for r in rooms[1:]],
            "entrance": {"room": rooms[0][0], "side": "south"}, "furniture": []})
    return plan


def build_small(pack, band, wealth, seed, out_dir):
    """The band's small buildings, laid out and furnished together, each cut
    out as its own place. Returns one line per building left out."""
    from worldgen import api
    summary = api._layout_and_build(small_plan(band, wealth), seed=seed, out_dir=out_dir,
                                    emit=lambda _line: None)
    if not summary["ok"]:
        return [f"small {band} {wealth} {seed}: the build failed"]
    scenario, sprites = read_zip(os.path.join(out_dir, os.path.basename(summary["zip"])))
    left = []
    for key, kinds, _rooms in SMALL[band]:
        name = f"Small {key}"
        region = next((r for r in scenario["regions"] if r["name"] == name), None)
        pid = f"small.{key}.{band}.{wealth}.{seed}"
        try:
            if region is None:
                raise PlaceError("the layout has no such building")
            place, used = crop(scenario, _rect(region), {name: key.capitalize()})
            if len(place["objects"]) < 3:
                raise PlaceError(f"only {len(place['objects'])} objects in it")
            pack.add({"id": pid, "kinds": kinds, "band": band, "wealth": wealth},
                     place, used, scenario, sprites)
        except PlaceError as exc:
            left.append(f"{pid}: {exc}")
    return left


def build_recipe(pack, recipe, band, wealth, seed, zip_path):
    """One library compound, cut out of its freeze build's zip."""
    scenario, sprites = read_zip(zip_path)
    region = next((r for r in scenario["regions"]
                   if r["name"] == f"{recipe['id']} gate Compound"), None)
    pid = f"{recipe['id']}.{band}.{wealth}.{seed}"
    if region is None:
        return [f"{pid}: the layout has no compound"]
    labels = dict(WING_LABELS)
    # a wing used more than once is numbered in the build ("castle.tower 2")
    for e in recipe["wings"]:
        for n in range(2, len(recipe["wings"]) + 1):
            if e["wing"] in labels:
                labels[f"{e['wing']} {n}"] = labels[e["wing"]]
    labels[recipe["id"] + " gate"] = WING_LABELS.get(recipe["entrance"]["wing"], "Main range")
    try:
        place, used = crop(scenario, _rect(region), labels, RECIPE_WALLS.get(recipe["id"]))
        pack.add({"id": pid, "kinds": recipe["kinds"], "band": band, "wealth": wealth},
                 place, used, scenario, sprites)
    except PlaceError as exc:
        return [f"{pid}: {exc}"]
    return []


def cli(action, out, builds=None, bands=None, wealth=None, seeds=None, scenario=None,
        region=None, kinds=None, band=None, tier=None):
    """``worldgen places build|add|check``."""
    import tempfile
    from worldgen import library as library_mod
    if action == "check":
        pack = Pack.read(out)
    elif action == "add":
        if not (scenario and region and kinds and band):
            print("places add needs --scenario, --region, --kind and --band")
            return 2
        pack = Pack.read(out) if os.path.exists(os.path.join(out, "places.json")) else Pack()
        scn, sprites = read_zip(scenario)
        found = next((r for r in scn["regions"] if r["name"].lower() == region.lower()), None)
        if found is None:
            print(f"places add: no region {region!r} in {scenario}")
            return 2
        try:
            place, used = crop(scn, _rect(found))
            slug = re.sub(r"[^a-z0-9]+", "-", region.lower()).strip("-")
            pack.add({"id": f"own.{slug}.{band}", "kinds": kinds, "band": band,
                      "wealth": tier or "modest"}, place, used, scn, sprites)
        except PlaceError as exc:
            print(f"places add: {region}: {exc}")
            return 1
    else:
        pack, left = Pack(), []
        lib = library_mod.load()
        for b in bands or list(SMALL):
            for w in wealth or ["poor", "modest", "wealthy"]:
                for s in seeds or [1]:
                    with tempfile.TemporaryDirectory(prefix="worldgen-places-") as tmp:
                        left += build_small(pack, b, w, s, tmp)
                    print(f"small buildings, {b} {w} seed {s}: {len(pack.places)} places so far",
                          flush=True)
        # the compounds come from ``library freeze --out DIR``'s finished builds
        for name in sorted(os.listdir(builds)) if builds else []:
            m = re.match(r"^(.+)\.([a-z]+)\.([a-z]+)\.([a-z]+)\.(\d+)$", name)
            rd = lib.buildings.get(m.group(1)) if m else None
            zips = [f for f in os.listdir(os.path.join(builds, name)) if f.endswith(".zip")]
            if rd is None or not zips or (bands and m.group(2) not in bands):
                continue
            left += build_recipe(pack, rd, m.group(2), m.group(3), int(m.group(5)),
                                 os.path.join(builds, name, zips[0]))
        for line in left:
            print("left out — " + line)
    bad = check(pack)
    for line in bad:
        print("ERROR " + line)
    if not bad and action != "check":
        pack.write(out)
    print(f"places: {len(pack.places)} places, {len(pack.templates)} object kinds, "
          f"{len(pack.sprites)} sprites, {len(bad)} errors")
    return 1 if bad else 0
