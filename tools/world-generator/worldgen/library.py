"""The room library: load it, check it, fill object text.

The library is plain JSON under ``library/``; ``library/library.json`` holds the
fixed vocabulary every other file is checked against, and ``library/AUTHORING.md``
the format. Nothing here changes how a world is built yet: the generator's plain
route doesn't read the library. This module is what the later build steps
(layout compiling, P3 with the library) load it through.

  load(path)          -> Library
  check(lib)          -> (errors, warnings, infos), lists of strings
  coverage(lib)       -> gaps: rooms whose slots no object can fill
  fill_text(...)      -> an object's description and physical text for a setting
"""
import json
import os
import re
from collections import Counter, defaultdict, deque

LIB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "library")
SOURCES_PATH = os.path.join(os.path.dirname(LIB_DIR), "library-seed", "sources.json")
SIDES = ("north", "east", "south", "west")
REL_SIDES = ("far", "side", "near")
SHARES = ("small", "medium", "large")
SIZE_CLASSES = ("hut", "small", "medium", "large", "hall")   # P1 building sizeClass
SLEEP_FAMILIES = ("bedroom", "bedroom.master", "dormitory", "hut")
MAX_SLOT_SHARE = 0.4          # slots may cover at most this much of the interior
FLAT_M = 0.15                 # the game draws lower objects flat on the floor
ID_RE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")
TOKEN_RE = re.compile(r"\{([^{}]+)\}")
OBJECT_FIELDS = ("id", "category", "size", "heightM", "walkability", "forSleep", "light",
                 "back",
                 "wealth", "bands", "names", "parts", "text", "container", "sources")


class Library:
    """Everything loaded from one library folder."""

    def __init__(self, path):
        self.path = path
        self.vocab = {}
        self.objects = {}        # id -> object
        self.object_files = {}   # id -> file
        self.materials = {}
        self.conditions = {}
        self.layouts = {}        # id -> layout
        self.layout_files = {}
        self.purposes = {}
        self.suites = {}
        self.suite_files = {}
        self.wings = {}         # id -> wing recipe (design 8.1)
        self.wing_files = {}
        self.buildings = {}     # id -> building recipe (design 8.2)
        self.building_files = {}
        self.built = {}         # id -> built entry (design 14)
        self.built_files = {}
        self.load_errors = []

    # ---- vocabulary shortcuts
    @property
    def bands(self):
        return self.vocab.get("bands", [])

    @property
    def tiers(self):
        return self.vocab.get("wealth", [])

    def family_of(self, purpose):
        if not isinstance(purpose, str):
            return None
        return self.vocab.get("purposes", {}).get(purpose)

    def outdoor_families(self):
        """Families flagged ``outdoor`` in their familySizeBands spec: their
        rooms stand in the open, so walls and wall-side furniture rules do not
        apply to them."""
        return {f for f, spec in self.vocab.get("familySizeBands", {}).items()
                if isinstance(spec, dict) and spec.get("outdoor")}

    def layouts_for(self, family):
        return [l for l in self.layouts.values() if l.get("family") == family]


def _shown(path):
    """A path as a person reads it: relative to the working folder when it is
    on the same drive, absolute when it is not (``relpath`` cannot cross
    drives on Windows)."""
    try:
        return os.path.relpath(path)
    except ValueError:
        return os.path.abspath(path)


def _read(path, errors):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        errors.append(f"{_shown(path)}: cannot read: {e}")
        return None


def _json_files(folder):
    if not os.path.isdir(folder):
        return []
    return sorted(os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".json"))


def _dupe(kind, did, f, first):
    """The line a duplicate id reports: the two files it stands in, or the
    one file twice when both copies stand in the same file."""
    here, there = os.path.basename(f), os.path.basename(first)
    if os.path.normcase(os.path.abspath(f)) == os.path.normcase(os.path.abspath(first)):
        return f"{kind} id {did!r} twice in {here}"
    return f"{kind} id {did!r} in {here} and {there}"


def load(path=LIB_DIR):
    """Load a library folder. Unreadable files land in ``lib.load_errors``;
    duplicate ids are kept first-wins and reported by ``check``."""
    lib = Library(path)
    e = lib.load_errors
    lib.vocab = _read(os.path.join(path, "library.json"), e) or {}
    lib.dupes = []
    for f in _json_files(os.path.join(path, "objects")):
        for o in ((_read(f, e) or {}).get("objects") or []):
            if not isinstance(o, dict):
                e.append(f"{os.path.basename(f)}: an object is not a JSON object")
                continue
            oid = o.get("id")
            if oid in lib.objects:
                lib.dupes.append(_dupe("object", oid, f, lib.object_files[oid]))
                continue
            lib.objects[oid] = o
            lib.object_files[oid] = f
    for name in ("materials", "conditions", "purposes"):
        p = os.path.join(path, name + ".json")
        if os.path.exists(p):
            setattr(lib, name, _read(p, e) or {})
    for f in _json_files(os.path.join(path, "layouts")):
        for l in ((_read(f, e) or {}).get("layouts") or []):
            lid = l.get("id") if isinstance(l, dict) else None
            if lid in lib.layouts:
                lib.dupes.append(_dupe("layout", lid, f, lib.layout_files[lid]))
                continue
            lib.layouts[lid] = l
            lib.layout_files[lid] = f
    for f in _json_files(os.path.join(path, "suites")):
        for s in ((_read(f, e) or {}).get("suites") or []):
            sid = s.get("id") if isinstance(s, dict) else None
            if sid in lib.suites:
                lib.dupes.append(_dupe("suite", sid, f, lib.suite_files[sid]))
                continue
            lib.suites[sid] = s
            lib.suite_files[sid] = f
    for f in _json_files(os.path.join(path, "wings")):
        for w in ((_read(f, e) or {}).get("wings") or []):
            wid = w.get("id") if isinstance(w, dict) else None
            if wid in lib.wings:
                lib.dupes.append(_dupe("wing", wid, f, lib.wing_files[wid]))
                continue
            lib.wings[wid] = w
            lib.wing_files[wid] = f
    for f in _json_files(os.path.join(path, "buildings")):
        for b in ((_read(f, e) or {}).get("buildings") or []):
            bid = b.get("id") if isinstance(b, dict) else None
            if bid in lib.buildings:
                lib.dupes.append(_dupe("building", bid, f, lib.building_files[bid]))
                continue
            lib.buildings[bid] = b
            lib.building_files[bid] = f
    for f in _json_files(os.path.join(path, "built")):
        for b in ((_read(f, e) or {}).get("built") or []):
            if not isinstance(b, dict):
                e.append(f"{os.path.basename(f)}: a built entry is not a JSON object")
                continue
            bid = b.get("id")
            if isinstance(bid, str) and bid.startswith("_"):
                continue
            if bid in lib.built:
                lib.dupes.append(_dupe("built", bid, f, lib.built_files[bid]))
                continue
            lib.built[bid] = b
            lib.built_files[bid] = f
    return lib


# ------------------------------------------------------------------ checks

def _size_ok(v, lo=1, hi=40):
    return (isinstance(v, list) and len(v) == 2
            and all(isinstance(x, int) and not isinstance(x, bool)
                    and lo <= x <= hi for x in v))


def _fits(piece, space):
    """True when a [w, h] piece fits a [w, h] space in either orientation."""
    (pw, ph), (sw, sh) = piece, space
    return (pw <= sw and ph <= sh) or (ph <= sw and pw <= sh)


def _height_ok(h):
    return isinstance(h, (int, float)) and not isinstance(h, bool) and 0.01 <= h <= 20


def _object_parts(o, band):
    parts = dict(o.get("parts") or {})
    parts.update((o.get("partsByBand") or {}).get(band) or {})
    return parts


def _check_object(lib, o, sources, err, warn):
    oid = o.get("id")
    where = f"object {oid}"
    for k in OBJECT_FIELDS:
        if k not in o:
            err(f"{where}: missing {k}")
    if not isinstance(oid, str) or not ID_RE.match(oid):
        err(f"{where}: id must be <category>.<name>, lower case")
    cats = lib.vocab.get("categories", {})
    cat = o.get("category")
    if cat not in cats:
        err(f"{where}: unknown category {cat!r}")
    elif isinstance(oid, str) and not oid.startswith(cat + "."):
        warn(f"{where}: id doesn't start with its category {cat!r}")
    if not _size_ok(o.get("size"), hi=8):
        err(f"{where}: size must be [w, h], 1-8 cells")
    tall = o.get("heightM")
    if not _height_ok(tall):
        err(f"{where}: heightM must be the real height in metres, 0.01-20")
    elif cat == "rug" and tall >= FLAT_M:
        err(f"{where}: a rug is under {FLAT_M} m, or the game draws it standing")
    elif o.get("walkability") == 0 and tall < FLAT_M:
        err(f"{where}: under {FLAT_M} m the game draws it flat on the floor, "
            f"but nobody can walk over it")
    w = o.get("walkability")
    if not isinstance(w, (int, float)) or not 0 <= w <= 1:
        err(f"{where}: walkability must be 0-1")
    if o.get("forSleep") is True and isinstance(w, (int, float)) and not 0.2 <= w <= 0.4:
        err(f"{where}: a sleep object has walkability 0.3, not {w}")
    if o.get("forSleep") not in (True, False):
        err(f"{where}: forSleep must be true or false")
    light = o.get("light")
    if not isinstance(light, (int, float)) or not 0 <= light <= 1:
        err(f"{where}: light must be 0-1")
    if o.get("back") not in SIDES + (None,):
        err(f"{where}: back must be a side or null")
    tiers = o.get("wealth")
    if not isinstance(tiers, list) or not tiers or any(t not in lib.tiers for t in tiers):
        err(f"{where}: wealth must be a non-empty list of {lib.tiers}")
    bands = o.get("bands")
    if bands != ["*"] and (not isinstance(bands, list) or not bands
                           or any(b not in lib.bands for b in bands)):
        err(f"{where}: bands must be [\"*\"] or a list of {lib.bands}")
    names = o.get("names")
    if not isinstance(names, dict) or "*" not in names:
        err(f"{where}: names needs a \"*\" noun")
    elif any(k != "*" and k not in lib.bands for k in names):
        err(f"{where}: names has an unknown band")
    classes = lib.vocab.get("materialClasses", [])
    for part, cls in (o.get("parts") or {}).items():
        if cls not in classes:
            err(f"{where}: part {part} has unknown material class {cls!r}")
    for band, over in (o.get("partsByBand") or {}).items():
        if band not in lib.bands:
            err(f"{where}: partsByBand has unknown band {band!r}")
        for part, cls in (over or {}).items():
            if cls not in classes:
                err(f"{where}: partsByBand.{band}.{part} has unknown class {cls!r}")
    text = o.get("text") or {}
    for key in ("description", "physical"):
        t = text.get(key)
        if not isinstance(t, str) or not t.strip():
            err(f"{where}: text.{key} missing")
            continue
        for band in (lib.bands if bands == ["*"] else (bands or [])):
            parts = _object_parts(o, band)
            for tok in TOKEN_RE.findall(t):
                base = tok.split(":", 1)[1] if tok.startswith("A:") else tok
                base = base.split(".", 1)[0] if base.endswith(".color") else base
                if base not in ("noun", "condition") and base not in parts:
                    err(f"{where}: text.{key} token {{{tok}}} has no part in band {band}")
                    break
    if not isinstance(o.get("container"), bool):
        err(f"{where}: container must be true or false")
    if o.get("lootPool") not in (None,):
        warn(f"{where}: lootPool should be null (pools are written per run)")
    srcs = o.get("sources")
    if not isinstance(srcs, list) or not srcs:
        err(f"{where}: sources must list at least one source id")
    elif sources is not None and any(s not in sources for s in srcs):
        err(f"{where}: unknown source in {srcs}")


def _check_materials(lib, err, warn):
    classes = lib.vocab.get("materialClasses", [])
    for cls, by_band in lib.materials.items():
        if cls.startswith("_"):
            continue
        if cls not in classes:
            err(f"materials: unknown class {cls!r}")
            continue
        for band, by_tier in (by_band or {}).items():
            if band != "*" and band not in lib.bands:
                err(f"materials.{cls}: unknown band {band!r}")
                continue
            for tier, entries in (by_tier or {}).items():
                if tier not in lib.tiers:
                    err(f"materials.{cls}.{band}: unknown tier {tier!r}")
                    continue
                if not isinstance(entries, list) or not entries:
                    err(f"materials.{cls}.{band}.{tier}: needs at least one material")
                    continue
                for m in entries:
                    c = m.get("colors") if isinstance(m, dict) else None
                    if not isinstance(m, dict) or not isinstance(m.get("name"), str) \
                            or not isinstance(c, list) or not c or not all(isinstance(x, str) for x in c):
                        err(f"materials.{cls}.{band}.{tier}: each entry is {{name, colors}}")
    for cls in classes:
        for band in lib.bands:
            for tier in lib.tiers:
                if not ((lib.materials.get(cls) or {}).get(band) or {}).get(tier):
                    warn(f"materials: no {cls} for {band} {tier} (falls back)")


def _check_conditions(lib, err):
    conds = lib.vocab.get("conditions", [])
    classes = lib.vocab.get("materialClasses", [])
    if lib.conditions and "*" not in lib.conditions:
        err("conditions: needs a \"*\" fallback")
    for cls, words in lib.conditions.items():
        if cls.startswith("_"):
            continue
        if cls != "*" and cls not in classes:
            err(f"conditions: unknown class {cls!r}")
        for c in conds:
            if not isinstance((words or {}).get(c), str):
                err(f"conditions.{cls}: missing {c}")
        if (words or {}).get("kept", "") != "":
            err(f"conditions.{cls}: kept must be \"\"")


def _anchor_errors(anchor, slot_ids, lib):
    """The anchor's problems (empty when it's in the vocabulary)."""
    bad = []
    for tok in (anchor or "").split("+"):
        tok = tok.strip()
        key, _, val = tok.partition(":")
        if key == "wall" and val in SIDES + REL_SIDES + ("any",):
            continue
        if key == "row" and val in SIDES + REL_SIDES:
            continue
        if key in ("beside", "around"):
            if val not in slot_ids:
                bad.append(f"{tok} names no slot")
            continue
        if tok in ("corner", "center", "near_door", "away_from_door", "symmetric"):
            continue
        bad.append(f"unknown anchor {tok!r}")
    return bad


def _count_max(count):
    if isinstance(count, int):
        return count
    if isinstance(count, list):
        return count[1]
    if count in ("singles", "couples"):
        return 2
    return 1


def _check_layout(lib, l, err, warn):
    lid = l.get("id")
    where = f"layout {lid}"
    if not isinstance(lid, str) or not ID_RE.match(lid):
        err(f"{where}: id must be <family>.<size band>.<letter>")
    fam = l.get("family")
    if fam not in lib.vocab.get("families", {}):
        err(f"{where}: unknown family {fam!r}")
    bands = lib.vocab.get("sizeBands", {})
    sbs = l.get("sizeBands")
    if not isinstance(sbs, list) or not sbs or any(b not in bands or b.startswith("_") for b in sbs):
        err(f"{where}: sizeBands must list size bands")
        sbs = []
    mn, mx = l.get("minInterior"), l.get("maxInterior")
    if not _size_ok(mn) or not _size_ok(mx):
        err(f"{where}: minInterior and maxInterior must be [w, h]")
        return
    if mn[0] > mx[0] or mn[1] > mx[1]:
        err(f"{where}: minInterior is bigger than maxInterior")
    area = mn[0] * mn[1]
    if sbs and not any(bands[b][0] <= area <= bands[b][1] or
                       bands[b][0] <= mx[0] * mx[1] <= bands[b][1] for b in sbs):
        warn(f"{where}: interior {mn}-{mx} is outside its size bands {sbs}")
    roles = lib.vocab.get("roles", {})
    slots = l.get("slots") or []
    if not slots:
        err(f"{where}: no slots")
    ids = [s.get("id") for s in slots]
    for d, n in Counter(ids).items():
        if n > 1:
            err(f"{where}: slot id {d!r} repeats")
    used = 0
    for s in slots:
        sw = f"{where} slot {s.get('id')}"
        role = s.get("role")
        if role not in roles:
            err(f"{sw}: unknown role {role!r}")
        if not _size_ok(s.get("size"), hi=12):
            err(f"{sw}: size must be [w, h]")
            continue
        if not _fits(s["size"], mn):
            err(f"{sw}: size {s['size']} doesn't fit minInterior {mn}")
        for b in _anchor_errors(s.get("anchor"), set(ids) - {s.get("id")}, lib):
            err(f"{sw}: {b}")
        count = s.get("count", 1)
        if count == "singles" and role != "sleep":
            err(f"{sw}: count \"singles\" is for role sleep")
        elif count == "couples" and role != "sleep.couple":
            err(f"{sw}: count \"couples\" is for role sleep.couple")
        elif not (isinstance(count, int) and count >= 1) and not (
                isinstance(count, list) and len(count) == 2 and all(isinstance(x, int) for x in count)
                and 0 <= count[0] <= count[1] and count[1] >= 1) and count not in ("singles", "couples"):
            err(f"{sw}: bad count {count!r}")
        n = _count_max(count)
        if (s.get("anchor") or "").startswith("row:") and n * min(s["size"]) > min(mn):
            err(f"{sw}: a row of {n} x {min(s['size'])} doesn't fit the interior's "
                f"shorter side {min(mn)}")
        if s.get("minWealth") is not None and s["minWealth"] not in lib.tiers:
            err(f"{sw}: unknown minWealth {s['minWealth']!r}")
        if s.get("back") not in (None, "wall"):
            err(f"{sw}: back must be \"wall\" or left out")
        if not s.get("optional") and s.get("minWealth") in (None, "poor"):
            used += n * s["size"][0] * s["size"][1]
    if used > MAX_SLOT_SHARE * area:
        err(f"{where}: required slots cover {used} of {area} interior cells at minInterior "
            f"(at most {int(MAX_SLOT_SHARE * area)})")
    for g in l.get("grow") or []:
        if g.get("role") not in roles:
            err(f"{where} grow: unknown role {g.get('role')!r}")
        for b in _anchor_errors(g.get("anchor"), set(ids), lib):
            err(f"{where} grow: {b}")
        if g.get("size") is not None and not _size_ok(g.get("size"), hi=12):
            err(f"{where} grow: size must be [w, h]")
    fam_sleep = fam in SLEEP_FAMILIES
    has_sleep = any(s.get("role") in ("sleep", "sleep.couple") for s in slots)
    if fam_sleep and not has_sleep:
        err(f"{where}: a {fam} layout needs a sleep slot")
    if fam in ("kitchen", "dining", "common_room") and has_sleep:
        err(f"{where}: no sleep slots in a {fam}")


def _layout_roles(l):
    return {s.get("role") for s in (l.get("slots") or []) + (l.get("grow") or [])}


def _check_purposes(lib, err, warn):
    cats = lib.vocab.get("categories", {})
    roles = lib.vocab.get("roles", {})
    vocab_purposes = lib.vocab.get("purposes", {})
    for p, entry in lib.purposes.items():
        if p.startswith("_"):
            continue
        if p != "*" and p not in vocab_purposes:
            err(f"purposes: unknown purpose {p!r}")
        if "furnishOwn" in (entry or {}) and not isinstance(entry["furnishOwn"], bool):
            err(f"purposes.{p}: furnishOwn must be true or false")
        for role, cs in ((entry or {}).get("roles") or {}).items():
            if role not in roles:
                err(f"purposes.{p}: unknown role {role!r}")
            if not isinstance(cs, list) or not cs:
                err(f"purposes.{p}.{role}: needs a list of categories")
                continue
            if all(isinstance(c, str) and c.startswith("!") for c in cs):
                err(f"purposes.{p}.{role}: needs a category, not only exclusions")
            for c in cs:
                if c.startswith("!"):
                    c = c[1:]
                if "." in c:
                    if not any(binding_matches(c, o) for o in lib.objects.values()):
                        err(f"purposes.{p}.{role}: no object id matches {c!r}")
                elif c not in cats:
                    err(f"purposes.{p}.{role}: unknown category {c!r}")
    if not lib.purposes:
        return
    defaults = ((lib.purposes.get("*") or {}).get("roles") or {})
    for p, fam in vocab_purposes.items():
        if p not in lib.purposes:
            err(f"purposes: {p} has no entry")
            continue
        bound = set(defaults) | set(((lib.purposes.get(p) or {}).get("roles") or {}))
        for l in lib.layouts_for(fam):
            for role in sorted(_layout_roles(l) - bound - {None}):
                err(f"purposes.{p}: role {role} (layout {l.get('id')}) is not bound")


def _check_purposefit(lib, err):
    vocab_purposes = lib.vocab.get("purposes", {})
    roles = lib.vocab.get("roles", {})
    for p, entry in (lib.vocab.get("purposeFit") or {}).items():
        if p.startswith("_"):
            continue
        if p not in vocab_purposes:
            err(f"purposeFit: unknown purpose {p!r}")
            continue
        if not isinstance(entry, dict):
            err(f"purposeFit.{p}: needs an object of requires/forbids")
            continue
        for key in entry:
            if key not in ("requires", "forbids"):
                err(f"purposeFit.{p}.{key}: not a known key")
        for key in ("requires", "forbids"):
            listed = entry.get(key) or []
            if not isinstance(listed, list):
                err(f"purposeFit.{p}.{key}: needs a list of roles")
                continue
            for role in listed:
                if role not in roles:
                    err(f"purposeFit.{p}.{key}: unknown role {role!r}")


def _check_suite(lib, s, err, warn):
    sid = s.get("id")
    where = f"suite {sid}"
    if not isinstance(sid, str) or not ID_RE.match(sid):
        err(f"{where}: id must be <kind>.<variant>")
    kinds = s.get("kinds")
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) and k == k.lower()
                                                           for k in kinds):
        err(f"{where}: kinds must be lower-case building kinds")
    bands = s.get("bands")
    if not isinstance(bands, list) or not bands or any(b not in lib.bands for b in bands):
        err(f"{where}: bands must list bands")
    scs = s.get("sizeClasses")
    if not isinstance(scs, list) or not scs or any(c not in SIZE_CLASSES for c in scs):
        err(f"{where}: sizeClasses must list {SIZE_CLASSES}")
    r = s.get("residents")
    if not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, int) for x in r)
            and 0 <= r[0] <= r[1]):
        err(f"{where}: residents must be [min, max]")
        r = [0, 0]
    if s.get("wealth") is not None and (not isinstance(s["wealth"], list) or
                                        any(t not in lib.tiers for t in s["wealth"])):
        err(f"{where}: wealth must list tiers")
    rooms = s.get("rooms") or []
    if not 1 <= len(rooms) <= 8:
        err(f"{where}: one to eight rooms")
    names = [x.get("name") for x in rooms]
    for d, n in Counter(names).items():
        if n > 1:
            err(f"{where}: room name {d!r} repeats")
    for x in rooms:
        p = x.get("purpose")
        if p != "custom" and p not in lib.vocab.get("purposes", {}):
            err(f"{where}: room {x.get('name')} has unknown purpose {p!r}")
        if x.get("share") not in SHARES:
            err(f"{where}: room {x.get('name')} share must be one of {SHARES}")
    adj = defaultdict(set)
    for c in s.get("connections") or []:
        if not (isinstance(c, list) and len(c) == 2 and c[0] in names and c[1] in names):
            err(f"{where}: connection {c} names a missing room")
            continue
        adj[c[0]].add(c[1])
        adj[c[1]].add(c[0])
    start = (s.get("entrance") or {}).get("room")
    if start not in names:
        err(f"{where}: entrance room {start!r} is not a room")
    else:
        seen, q = {start}, deque([start])
        while q:
            for nb in adj[q.popleft()] - seen:
                seen.add(nb)
                q.append(nb)
        for n in names:
            if n not in seen:
                err(f"{where}: room {n} can't be reached from the entrance")
    base = s.get("basement")
    if base is not None:
        bwhere = f"{where} basement"
        brooms = base.get("rooms") if isinstance(base, dict) else None
        if not isinstance(brooms, list) or not 1 <= len(brooms) <= 4:
            err(f"{bwhere}: must hold one to four rooms")
        else:
            bnames = [x.get("name") for x in brooms]
            for d, n in Counter(bnames).items():
                if n > 1:
                    err(f"{bwhere}: room name {d!r} repeats")
            for x in brooms:
                p = x.get("purpose")
                if p != "custom" and p not in lib.vocab.get("purposes", {}):
                    err(f"{bwhere}: room {x.get('name')} has unknown purpose {p!r}")
                if x.get("share") not in SHARES:
                    err(f"{bwhere}: room {x.get('name')} share must be one of {SHARES}")
            for c in base.get("connections") or []:
                if not (isinstance(c, list) and len(c) == 2
                        and c[0] in bnames and c[1] in bnames):
                    err(f"{bwhere}: connection {c} names a missing room")
            if base.get("stairRoom") and base.get("stairRoom") not in names:
                err(f"{bwhere}: stairRoom {base.get('stairRoom')!r} names no ground room")
            if base.get("entry") not in (None, "stair", "bulkhead"):
                err(f"{bwhere}: entry must be \"stair\" or \"bulkhead\"")
            if base.get("bulkhead") not in (None, True, False):
                err(f"{bwhere}: bulkhead must be true or false")
            if (base.get("entry") == "bulkhead" or base.get("bulkhead")) \
                    and not isinstance(s.get("yard"), dict):
                warn(f"{bwhere}: an entry through a bulkhead needs the suite's "
                     f"yard; without one the cellar keeps an inside stair")
    y = s.get("yard")
    if y is not None and (not isinstance(y, dict)
                          or y.get("side") not in (None, "front", "back", "left", "right")):
        err(f"{where}: yard must be null or {{\"kind\", \"side\"}} "
            f"(side front, back, left or right)")
    sleeps = [x for x in rooms if lib.family_of(x.get("purpose")) in SLEEP_FAMILIES]
    if r[1] > 0 and not sleeps:
        err(f"{where}: {r[1]} residents but no room to sleep in")
    if r[1] == 0 and sleeps:
        warn(f"{where}: nobody lives here but it has bedrooms")


ACCESS_RULES = ("both-long", "one-long", "front", "any", "none")
ACCESS_CLEARANCES = ("tight", "roomy", "grand")


def check_role_access(vocab):
    """[error, ...] for library.json's ``roleAccess`` table: every role in
    ``roles`` must carry one of ACCESS_RULES, nothing else may sit in the
    table, and a relax entry names known wealth tiers, clearances and a known
    rule to relax to. Shared by ``library check`` and the group checker."""
    if not isinstance(vocab, dict):
        return []
    errors = []
    table = vocab.get("roleAccess")
    roles = vocab.get("roles") or {}
    if not isinstance(table, dict):
        return [f"library.json: missing roleAccess"]
    for role in sorted(roles):
        if role not in table:
            errors.append(f"library.json: roleAccess has no entry for role {role!r}")
    wealth = vocab.get("wealth") or []
    for role, entry in sorted(table.items()):
        if role not in roles:
            errors.append(f"library.json: roleAccess entry {role!r} names no role")
            continue
        relax = None
        if isinstance(entry, dict):
            relax = entry.get("relax")
            entry = entry.get("rule")
        if entry not in ACCESS_RULES:
            errors.append(f"library.json: roleAccess[{role!r}] must be one of "
                          f"{ACCESS_RULES}, not {entry!r}")
            continue
        if relax is None:
            continue
        if not isinstance(relax, dict):
            errors.append(f"library.json: roleAccess[{role!r}] relax must be an object")
            continue
        if relax.get("to") not in ACCESS_RULES:
            errors.append(f"library.json: roleAccess[{role!r}] relax names unknown "
                          f"rule {relax.get('to')!r}")
        for key, known in (("wealth", wealth), ("clearance", ACCESS_CLEARANCES)):
            tiers = relax.get(key)
            if not isinstance(tiers, list) or not tiers or \
                    any(t not in known for t in tiers):
                errors.append(f"library.json: roleAccess[{role!r}] relax {key} must "
                              f"be a non-empty list from {known}")
    return errors


# ------------------------------------------------------- wings and buildings

WING_PURPOSES = ("entry", "common_rooms", "sleeping", "servants", "kitchen_storage",
                 "stables", "barracks", "ward", "chapel", "shop", "workshop")
WING_SLEEPS = ("guests", "residents", "staff", "none")
# design 8.3: wing purposes the assembler steps down when a recipe keeps quiet
WING_WEALTH_OFFSETS = {"servants": -2, "barracks": -1, "kitchen_storage": -1, "stables": -2}
BUILDING_SHAPES = ("block", "l", "u", "courtyard", "row", "spine")
SHAPE_SIDE_RULES = {
    "block": "shape block is one wing",
    "row": "a row's wings share one side (the front)",
    "l": "shape l wants two wings on perpendicular sides",
    "u": "shape u wants three wings on three sides",
    "courtyard": "a courtyard wants wings on three or four sides",
    "spine": "spine wings flank one axis (north/south or east/west)",
}
# design 14: built buildings — who wrote an entry, how big a stamp may stand,
# and past which side a footprint is no longer one building
# where a wing of an enclosure may stand, past the middle of its side
SLOT_RE = re.compile(r"^(corner:(nw|ne|sw|se)|edge:(north|south|east|west):(start|center|end)"
                     r"|inside:(center|north|south|east|west))$")
BUILT_SOURCES = ("freeze", "hand")
BUILT_MAX_SIDE = 100
BUILT_WARN_SIDE = 64
BUILT_TAG_RE = re.compile(r"^[a-z0-9_]+$")
# the sizes of settlement an entry may be built in — the height rules' own
# (model.SETTLEMENT_SIZES), which cap a wing by the settlement it stands in
BUILT_SETTLEMENTS = ("city", "town", "village", "hamlet")


def wing_wealth(wing):
    """A wing's wealth spec (design 8.3): its own ``wealth`` when set, else the
    default offset its purpose carries, else "building"."""
    if wing.get("wealth") is not None:
        return wing["wealth"]
    return WING_WEALTH_OFFSETS.get(wing.get("purpose"), "building")


WING_ROOM_GATES = ("minWealth", "maxWealth")


def wing_room_fits(room, tier, tiers):
    """Does a wing room stand in a building of wealth ``tier`` (report 015)?
    A room with ``minWealth`` is dropped below that tier, one with
    ``maxWealth`` above it; a room with neither always stands. A tier the
    ladder does not know counts as modest."""
    if tier not in tiers:
        tier = "modest" if "modest" in tiers else (tiers[0] if tiers else tier)
    i = tiers.index(tier) if tier in tiers else 0
    lo, hi = room.get("minWealth"), room.get("maxWealth")
    if lo in tiers and i < tiers.index(lo):
        return False
    if hi in tiers and i > tiers.index(hi):
        return False
    return True


def wing_at_tier(wing, tier, tiers):
    """The wing as it stands in a building of wealth ``tier``: a copy with
    the rooms the tier drops taken out, and every connection that names one
    of them. A wing with no gated room comes back as it is."""
    rooms = wing.get("rooms") or []
    if not any(isinstance(r, dict) and any(k in r for k in WING_ROOM_GATES)
               for r in rooms):
        return wing
    keep = [r for r in rooms if wing_room_fits(r, tier, tiers)]
    names = {r.get("name") for r in keep}
    out = dict(wing)
    out["rooms"] = keep
    out["connections"] = [c for c in wing.get("connections") or []
                          if isinstance(c, list) and len(c) == 2
                          and c[0] in names and c[1] in names]
    return out


def _sides_fit(shape, sides):
    """Do a building's wing sides draw the shape it names?"""
    if shape in ("l", "u", "courtyard"):
        sides = sorted(set(sides))   # two wings may share a side by their slots
    n, uniq = len(sides), set(sides)
    if shape == "block":
        return n == 1
    if shape == "row":
        return n >= 2 and len(uniq) == 1
    if shape == "l":
        return n == 2 and bool(uniq & {"north", "south"}) and bool(uniq & {"east", "west"})
    if shape == "u":
        return n == 3 and len(uniq) == 3
    if shape == "courtyard":
        return 3 <= n <= 4 and len(uniq) == n
    if shape == "spine":
        return n >= 2 and uniq in ({"north", "south"}, {"east", "west"})
    return False


def _check_wing(lib, w, err, warn, info):
    wid = w.get("id")
    where = f"wing {wid}"
    if not isinstance(wid, str) or not ID_RE.match(wid):
        err(f"{where}: id must be <kind>.<variant>")
    kinds = w.get("kinds")
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) and k == k.lower()
                                                           for k in kinds):
        err(f"{where}: kinds must be lower-case building kinds")
    bands = w.get("bands")
    if not isinstance(bands, list) or not bands or any(b not in lib.bands for b in bands):
        err(f"{where}: bands must list bands")
    if w.get("purpose") not in WING_PURPOSES:
        err(f"{where}: purpose must be one of {WING_PURPOSES}")
    st = w.get("storeys")
    if isinstance(st, bool) or not isinstance(st, int) or not 1 <= st <= 6:
        err(f"{where}: storeys must be 1-6")
    if w.get("entry") not in SIDES:
        err(f"{where}: entry must be one of {SIDES}")
    rooms = w.get("rooms") or []
    names = [x.get("name") for x in rooms]
    for d, n in Counter(names).items():
        if n > 1:
            err(f"{where}: room name {d!r} repeats")
    tiers = list(lib.tiers)
    gated = False
    for x in rooms:
        p = x.get("purpose")
        if p != "custom" and p not in lib.vocab.get("purposes", {}):
            err(f"{where}: room {x.get('name')} has unknown purpose {p!r}")
        if x.get("share") not in SHARES:
            err(f"{where}: room {x.get('name')} share must be one of {SHARES}")
        for key in WING_ROOM_GATES:
            if key in x:
                gated = True
                if x[key] not in tiers:
                    err(f"{where}: room {x.get('name')} {key} must be one of "
                        f"{tiers}, not {x[key]!r}")
        lo, hi = x.get("minWealth"), x.get("maxWealth")
        if lo in tiers and hi in tiers and tiers.index(lo) > tiers.index(hi):
            err(f"{where}: room {x.get('name')} minWealth {lo!r} is above "
                f"its maxWealth {hi!r}")
    for c in w.get("connections") or []:
        if not (isinstance(c, list) and len(c) == 2 and c[0] in names and c[1] in names):
            err(f"{where}: connection {c} names a missing room")
    start = (w.get("entrance") or {}).get("room")
    if start not in names:
        err(f"{where}: entrance room {start!r} is not a room")
    elif any(k in next(x for x in rooms if x.get("name") == start)
             for k in WING_ROOM_GATES):
        err(f"{where}: entrance room {start!r} can't carry minWealth or "
            f"maxWealth: every tier needs its door")
    sleeps = w.get("sleeps")
    if sleeps not in WING_SLEEPS:
        err(f"{where}: sleeps must be one of {WING_SLEEPS}")
    # the programme at every tier the wing's rooms are gated by (report 015):
    # each must hold one to eight rooms, reach them all from the entrance,
    # and keep a bed when the wing sleeps anyone; a wing with no gated room
    # is checked once, and its messages name no tier
    said = set()
    for tier in (tiers if gated and tiers else [None]):
        tw = wing_at_tier(w, tier, tiers) if tier is not None else w
        trooms = tw.get("rooms") or []
        tnames = [x.get("name") for x in trooms]
        at = f" at {tier}" if tier is not None else ""

        def once(msg):
            if msg not in said:
                said.add(msg)
                err(msg)
        if not 1 <= len(trooms) <= 8:
            once(f"{where}: one to eight rooms{at}")
        adj = defaultdict(set)
        for c in tw.get("connections") or []:
            if isinstance(c, list) and len(c) == 2 and c[0] in tnames and c[1] in tnames:
                adj[c[0]].add(c[1])
                adj[c[1]].add(c[0])
        if start in tnames:
            seen, q = {start}, deque([start])
            while q:
                for nb in adj[q.popleft()] - seen:
                    seen.add(nb)
                    q.append(nb)
            for n in tnames:
                if n not in seen:
                    once(f"{where}: room {n} can't be reached from the entrance{at}")
        if sleeps in WING_SLEEPS and sleeps != "none" and not any(
                lib.family_of(x.get("purpose")) in SLEEP_FAMILIES for x in trooms):
            once(f"{where}: sleeps {sleeps!r} but no room to sleep in{at}")
    if w.get("purpose") == "sleeping" and sleeps == "none":
        warn(f"{where}: a sleeping wing that sleeps nobody")
    wealth = w.get("wealth")
    if wealth is not None and wealth != "building" and wealth not in lib.tiers and (
            isinstance(wealth, bool) or not isinstance(wealth, int) or not -3 <= wealth <= 1):
        err(f"{where}: wealth must be an offset -3..1, a tier or \"building\", not {wealth!r}")
    if wealth is None and w.get("purpose") in WING_WEALTH_OFFSETS:
        info(f"{where}: wealth defaults to {WING_WEALTH_OFFSETS[w['purpose']]} "
             f"({w['purpose']}, design 8.3)")


def check_wings(lib, err, warn, info):
    """Every wing recipe, one by one."""
    for w in lib.wings.values():
        _check_wing(lib, w, err, warn, info)


def _check_building(lib, b, err, warn):
    bid = b.get("id")
    where = f"building {bid}"
    if not isinstance(bid, str) or not ID_RE.match(bid):
        err(f"{where}: id must be <kind>.<variant>")
    kinds = b.get("kinds")
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) and k == k.lower()
                                                           for k in kinds):
        err(f"{where}: kinds must be lower-case building kinds")
    bands = b.get("bands")
    if not isinstance(bands, list) or not bands or any(x not in lib.bands for x in bands):
        err(f"{where}: bands must list bands")
        bands = []
    shape = b.get("shape")
    if shape not in BUILDING_SHAPES:
        err(f"{where}: shape must be one of {BUILDING_SHAPES}")
        shape = None
    wings = b.get("wings") or []
    if not wings:
        err(f"{where}: no wings")
    sides, slots = [], []
    if b.get("walls", "none") not in ("none", "walkable", "shared"):
        err(f"{where}: walls must be none, walkable or shared, not {b['walls']!r}")
    if b.get("yard", "medium") not in ("small", "medium", "large"):
        err(f"{where}: yard must be small, medium or large, not {b['yard']!r}")
    for e in wings:
        ref = e.get("wing") if isinstance(e, dict) else None
        w = lib.wings.get(ref) if isinstance(ref, str) else None
        if w is None:
            err(f"{where}: wing {ref!r} is not in the wing library")
            continue
        if any(x not in (w.get("bands") or []) for x in bands):
            err(f"{where}: wing {ref!r} does not cover bands {bands}")
        side = e.get("side", "south")
        if side not in SIDES:
            err(f"{where}: wing {ref!r} has unknown side {side!r}")
            side = "south"
        slot = e.get("slot")
        if slot is None:
            sides.append(side)
        elif shape not in ("l", "u", "courtyard"):
            err(f"{where}: wing {ref!r} has a slot, which only the l, u and "
                "courtyard shapes take")
        elif not isinstance(slot, str) or not SLOT_RE.match(slot):
            err(f"{where}: wing {ref!r} has unknown slot {slot!r}")
        elif slot in slots:
            err(f"{where}: slot {slot!r} is used twice")
        else:
            slots.append(slot)
            if slot.startswith("edge:"):
                sides.append(slot.split(":")[1])
        main = e.get("main")
        if main is not None and main not in [r.get("name") for r in w.get("rooms") or []]:
            err(f"{where}: main room {main!r} is not a room of wing {ref!r}")
    if shape and wings and not _sides_fit(shape, sides):
        err(f"{where}: {SHAPE_SIDE_RULES[shape]}, not sides {sides}")
    if b.get("walls") == "shared" and (
            shape not in ("l", "u") or slots
            or sum(1 for s in sides if s in ("north", "south")) != 1):
        err(f"{where}: only an l or a u with one wing on its north or south side "
            "can have shared walls")
    if b.get("walls") == "walkable" and shape != "courtyard":
        err(f"{where}: only a courtyard can have walkable walls")
    outdoor = b.get("outdoor") or []
    onames = []
    for o in outdoor:
        onames.append(o.get("name"))
        # one source of truth: a purpose serves an outdoor room when it maps
        # to a family flagged outdoor in its familySizeBands spec
        outdoor_fams = lib.outdoor_families()
        if lib.family_of(o.get("purpose")) not in outdoor_fams:
            err(f"{where}: outdoor room {o.get('name')} has purpose {o.get('purpose')!r}, "
                f"not a purpose of an outdoor family ({', '.join(sorted(outdoor_fams))})")
        if o.get("between", "all") not in ("all", "wings"):
            err(f"{where}: outdoor room {o.get('name')} between must be \"all\" or \"wings\"")
    for d, n in Counter(onames).items():
        if n > 1:
            err(f"{where}: outdoor room name {d!r} repeats")
    if shape == "courtyard" and not outdoor:
        err(f"{where}: a courtyard has an outdoor room")
    start = (b.get("entrance") or {}).get("wing")
    if start not in [e.get("wing") for e in wings if isinstance(e, dict)]:
        err(f"{where}: entrance wing {start!r} is not a wing of this building")
    base = b.get("basement")
    if base is not None:
        bwhere = f"{where} basement"
        brooms = base.get("rooms") if isinstance(base, dict) else None
        if not isinstance(brooms, list) or not 1 <= len(brooms) <= 4:
            err(f"{bwhere}: must hold one to four rooms")
        else:
            wrooms = [r.get("name") for e in wings if isinstance(e, dict)
                      for r in (lib.wings.get(e.get("wing")) or {}).get("rooms") or []]
            for x in brooms:
                p = x.get("purpose")
                if p != "custom" and p not in lib.vocab.get("purposes", {}):
                    err(f"{bwhere}: room {x.get('name')} has unknown purpose {p!r}")
                if x.get("share") not in SHARES:
                    err(f"{bwhere}: room {x.get('name')} share must be one of {SHARES}")
            if base.get("stairRoom") and base["stairRoom"] not in wrooms:
                # a stair room no wing names resolves by family at build time
                warn(f"{bwhere}: stairRoom {base['stairRoom']!r} is not a wing "
                     f"room; the kitchen or great room it hangs off is picked")
            if base.get("entry") not in (None, "stair", "bulkhead"):
                err(f"{bwhere}: entry must be \"stair\" or \"bulkhead\"")
            if base.get("bulkhead") not in (None, True, False):
                err(f"{bwhere}: bulkhead must be true or false")
            if (base.get("entry") == "bulkhead" or base.get("bulkhead")) \
                    and not outdoor:
                warn(f"{bwhere}: an entry through a bulkhead needs the recipe's "
                     f"courtyard; without one the cellar keeps its inside stair")


def check_buildings(lib, err, warn):
    """Every building recipe, plus the one-winner rule on kind words: a kind
    string belongs to one recipe per band, so ``building_by_kind`` never has
    two recipes claiming the same words."""
    claims = defaultdict(list)
    for b in lib.buildings.values():
        for band in b.get("bands") or []:
            for k in b.get("kinds") or []:
                claims[(band, str(k))].append(b.get("id"))
    for (band, k), ids in sorted(claims.items()):
        if len(ids) > 1:
            err(f"building kind {k!r} is claimed by {ids} in band {band}")
    for b in lib.buildings.values():
        _check_building(lib, b, err, warn)


# ------------------------------------------------------ built (design 14)

def _int_cell(v):
    """True when ``v`` is an [x, y] pair of plain ints."""
    return (isinstance(v, list) and len(v) == 2
            and all(isinstance(x, int) and not isinstance(x, bool) for x in v))


def _inside(cell, fp):
    """True when ``cell`` is an [x, y] pair inside the [w, h] footprint."""
    return _int_cell(cell) and 0 <= cell[0] < fp[0] and 0 <= cell[1] < fp[1]


def _overlap(a, b):
    """True when the rects (x, y, w, h) share a cell."""
    return (a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
            and a[1] < b[1] + b[3] and b[1] < a[1] + a[3])


def _report_overlaps(placed, where, err):
    """Any two of ``placed`` ([(name, (x, y, w, h)), ...]) sharing a cell."""
    for i, (na, ra) in enumerate(placed):
        for nb, rb in placed[i + 1:]:
            if _overlap(ra, rb):
                err(f"{where}: {na!r} and {nb!r} overlap")


def _on_ring(rect, cell):
    """True when ``cell`` lies on the wall ring around the floor rect
    (x, y, w, h): inside the rect the ring encloses, outside the floor
    itself. A ring's corner may be a door — rooms tile a building, so a
    room's corner is often the middle of a wall."""
    x, y, w, h = rect
    if not (x - 1 <= cell[0] <= x + w and y - 1 <= cell[1] <= y + h):
        return False
    return not (x <= cell[0] < x + w and y <= cell[1] < y + h)


def _in_rect(rect, cell):
    """True when ``cell`` lies inside the rect (x, y, w, h)."""
    x, y, w, h = rect
    return x <= cell[0] < x + w and y <= cell[1] < y + h


def _on_edge(rect, cell):
    """True when ``cell`` lies on the border of the rect (x, y, w, h) itself.
    A corridor's walls stand inside its rect, unlike a room's, so its door
    cells are on its own edge: its first or last row, or column."""
    x, y, w, h = rect
    return (x <= cell[0] < x + w and y <= cell[1] < y + h
            and (cell[0] in (x, x + w - 1) or cell[1] in (y, y + h - 1)))


def _check_inline_room(rec, gtable, vocab, where, err, synthetic=False):
    """An inline room record: the room as this build composed, stretched or
    filled it, checked for structure alone — the shape of the record, not
    the authoring rules every stored room must pass (size bands, aspect
    caps, stretch lines, no dead cells); the build gate stays the proof a
    placed room works. ``vocab`` is the library's vocabulary: the record's
    family and each piece's role are names of it. Returns the [w, h] floor
    size, or None when there is no usable size."""
    families = (vocab or {}).get("families") or {}
    roles = (vocab or {}).get("roles") or {}
    if not isinstance(rec.get("family"), str) \
            or rec.get("family") not in families:
        err(f"{where}: inline family {rec.get('family')!r} is not one of the "
            f"vocabulary's families")
    size = rec.get("size")
    if not _size_ok(size, 1, 40):
        err(f"{where}: inline size must be [w, h], 1-40 cells, not {size!r}")
        size = None
    pieces = rec.get("pieces")
    if pieces is not None and not isinstance(pieces, list):
        err(f"{where}: pieces must be a list, not {pieces!r}")
        pieces = None
    for p in pieces or []:
        if not isinstance(p, dict):
            err(f"{where}: a piece is not a JSON object")
            continue
        pw = f"{where} piece {p.get('role')!r}"
        if not isinstance(p.get("role"), str):
            err(f"{pw}: role must be a string, not {p.get('role')!r}")
        elif p["role"] not in roles:
            err(f"{pw}: role {p['role']!r} names no role of the vocabulary")
        psize = p.get("size")
        if not _size_ok(psize):
            err(f"{pw}: size must be [w, h] with each side at least 1, "
                f"not {psize!r}")
            psize = None
        at = p.get("at")
        if not _int_cell(at):
            err(f"{pw}: at must be [x, y], not {at!r}")
            at = None
        if not isinstance(p.get("group"), str) \
                or p.get("group") not in gtable:
            err(f"{pw}: group {p.get('group')!r} names no group of the "
                f"groups table")
        if size is not None and psize is not None and at is not None and not (
                at[0] >= 0 and at[1] >= 0
                and at[0] + psize[0] <= size[0]
                and at[1] + psize[1] <= size[1]):
            err(f"{pw}: at {at} size {psize} stands outside the floor {size}")
        if "optional" in p and not isinstance(p.get("optional"), bool):
            err(f"{pw}: optional must be true or false, not "
                f"{p.get('optional')!r}")
    if "pieces" not in rec and not synthetic:
        err(f"{where}: pieces is required on a room that is not synthetic")
    elif pieces is not None and not pieces and not synthetic:
        err(f"{where}: pieces may be empty only on a synthetic room")
    doors = rec.get("doors")
    if doors is not None:
        if not isinstance(doors, dict):
            err(f"{where}: doors must be an object keyed by side, "
                f"not {doors!r}")
        else:
            for side, offs in doors.items():
                if side not in SIDES:
                    err(f"{where}: doors {side!r} is not one of the sides")
                    continue
                if not isinstance(offs, list) or any(
                        isinstance(k, bool) or not isinstance(k, int)
                        for k in offs):
                    err(f"{where}: doors {side} must list int offsets, "
                        f"not {offs!r}")
                elif size is not None:
                    n = size[0] if side in ("north", "south") else size[1]
                    if len(set(offs)) != len(offs) or any(not 0 <= k < n
                                                          for k in offs):
                        err(f"{where}: doors {side} offsets {offs} must lie "
                            f"on the {side} wall of {size} without repeats")
    sl = rec.get("sleeps")
    if sl is not None and not isinstance(sl, dict):
        err(f"{where}: sleeps must be an object, not {sl!r}")
    elif sl is not None:
        for key in ("singles", "couples"):
            v = sl.get(key, 0)
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                err(f"{where}: sleeps.{key} must be an int >= 0, not {v!r}")
    return size


def _check_built_room(lib, x, by_id, retired_ids, gtable, bound, bound_name,
                      where, err, full=True):
    """One placed room of a built entry: either a reference to an active
    fixed room, turned and mirrored as the assembler placed it, or an inline
    record — the room as this build composed it; ``at`` is the oriented
    floor's top-left cell, placed inside ``bound``; and, when ``full``, a
    ``use`` (every room but a synthetic one needs one) whose family is the
    record's, with a ``wealth`` tier the record itself serves. Returns
    ((x, y, w, h), record) — the floor rect and the record the room stands
    on — or (None, record) when the placement is unusable (already
    reported)."""
    from . import fixed_rooms
    synthetic = x.get("synthetic", False)
    if "synthetic" in x and not isinstance(synthetic, bool):
        err(f"{where}: synthetic must be true or false, not {synthetic!r}")
        synthetic = False
    ref, inline = x.get("room"), x.get("inline")
    if ref is not None and inline is not None:
        err(f"{where}: carries both a room reference and an inline record")
        return None, None
    if ref is None and inline is None:
        err(f"{where}: carries neither a room reference nor an inline record")
        return None, None
    record, size = None, None
    if inline is not None:
        if not isinstance(inline, dict):
            err(f"{where}: the inline record must be a JSON object")
        else:
            for stray in ("turn", "mirror"):
                if stray in x:
                    err(f"{where}: an inline room is placed as it stands: "
                        f"it carries no {stray}")
            record = inline
            size = _check_inline_room(inline, gtable, lib.vocab, where, err,
                                      synthetic)
    else:
        if not isinstance(ref, str):
            err(f"{where}: a room reference must name a fixed room, "
                f"not {ref!r}")
            return None, None
        room = by_id.get(ref)
        if room is None:
            if ref in retired_ids:
                err(f"{where}: room {ref!r} is retired; a built entry points "
                    f"at active rooms only")
            else:
                err(f"{where}: room {ref!r} is not in the room library")
        else:
            record = room
            turn, mirror = x.get("turn", 0), x.get("mirror", False)
            ok = True
            if isinstance(turn, bool) or not isinstance(turn, int) \
                    or not 0 <= turn <= 3:
                err(f"{where}: turn must be 0-3, not {turn!r}")
                ok = False
            if not isinstance(mirror, bool):
                err(f"{where}: mirror must be true or false, not {mirror!r}")
                ok = False
            if ok:
                size = fixed_rooms.rotate(room, turn, mirror)["size"]
    if full and record is not None:
        use = x.get("use")
        fam = lib.family_of(use)
        if use is None:
            if not synthetic:
                err(f"{where}: needs a use (only a synthetic room may go "
                    f"without)")
        elif fam is None:
            err(f"{where}: use {use!r} names no purpose")
        elif fam != record.get("family"):
            err(f"{where}: use {use!r} serves family {fam!r}, but the room "
                f"is a {record.get('family')!r} room")
        rw = x.get("wealth")
        if rw is not None and rw not in (record.get("wealth") or []):
            err(f"{where}: wealth {rw!r} is not one of the room's "
                f"tiers {record.get('wealth')}")
    at = x.get("at")
    if not _int_cell(at):
        err(f"{where}: at must be [x, y], not {at!r}")
        return None, record
    if size is None or bound is None:
        return None, record
    if at[0] < 0 or at[1] < 0 or at[0] + size[0] > bound[0] \
            or at[1] + size[1] > bound[1]:
        err(f"{where}: at {at} with the placed size {size} runs outside "
            f"the {bound_name} {bound}")
        return None, record
    return (at[0], at[1], size[0], size[1]), record


def _check_storey_rooms(lib, st, bound, bound_name, where, err, by_id,
                        retired_ids, gtable):
    """Every room of one storey (or of the basement): a name unique on the
    storey, one reference or inline record each, the floor inside ``bound``.
    Returns {name: (floor rect or None, record or None)} in placement
    order."""
    by_name = {}
    rooms = st.get("rooms")
    if rooms is None:
        rooms = []
    if not isinstance(rooms, list):
        err(f"{where}: rooms must be a list, not {rooms!r}")
        rooms = []
    for x in rooms:
        if not isinstance(x, dict):
            err(f"{where}: a room is not a JSON object")
            continue
        name = x.get("name")
        if not isinstance(name, str) or not name:
            err(f"{where}: a room needs a name: a string, not {name!r}")
            continue
        if name in by_name:
            err(f"{where}: room name {name!r} repeats on this storey")
            continue
        rect, record = _check_built_room(lib, x, by_id, retired_ids, gtable,
                                         bound, bound_name,
                                         f"{where} room {name!r}", err)
        by_name[name] = (rect, record)
    return by_name


def _ring_offset(rect, cell):
    """(side, offset) of a cell on the wall ring around the floor rect
    (x, y, w, h) in a record's own compass — north the low y, as a room
    record's ``doors`` name its sides — or (None, None) for one of the
    ring's corners or a cell off the ring."""
    x, y, w, h = rect
    cx, cy = cell
    if x <= cx < x + w:
        if cy == y - 1:
            return "north", cx - x
        if cy == y + h:
            return "south", cx - x
    if y <= cy < y + h:
        if cx == x - 1:
            return "west", cy - y
        if cx == x + w:
            return "east", cy - y
    return None, None


def _check_inline_doors(st, by_name, entrance, where, err):
    """bl-04: every door cell the storey (or the basement) opens on an inline
    room's ring — a pair's cell on its own room, an outward door's, the
    entrance's when ``entrance`` ((room, cell)) stands here — is one the
    record's ``doors`` offsets list on that wall: the build opened it on a
    door candidate of the record, so a record that does not list it is not
    the room that was built. A ring corner has no offset on either wall and
    is left alone (rooms tile a building, so a corner may be a door). Doors
    whose shape the storey's own door check refuses are skipped here."""
    rooms = st.get("rooms") if isinstance(st.get("rooms"), list) else []
    inline = {x.get("name") for x in rooms
              if isinstance(x, dict) and isinstance(x.get("inline"), dict)
              and isinstance(x.get("name"), str)}
    if not inline:
        return
    placed = []
    doors = st.get("doors") if isinstance(st.get("doors"), list) else []
    for d in doors:
        if not isinstance(d, dict):
            continue
        a, bb, cells = d.get("a"), d.get("b"), d.get("cells")
        if not isinstance(cells, list) or any(not _int_cell(c) for c in cells):
            continue
        names = (a,) if bb is None else (a, bb)
        if bb is not None and bb == a:
            continue          # a room joined to itself: already refused
        if len(cells) != len(names):
            continue
        placed += [(n, c) for n, c in zip(names, cells)]
    if entrance is not None and _int_cell(entrance[1]):
        placed.append(entrance)
    for name, cell in placed:
        if not isinstance(name, str) or name not in inline or name not in by_name:
            continue
        rect, rec = by_name[name]
        if rect is None or not isinstance(rec, dict):
            continue
        side, k = _ring_offset(rect, cell)
        if side is None:
            continue
        offs = rec.get("doors")
        offs = offs.get(side) if isinstance(offs, dict) else None
        n = rect[2] if side in ("north", "south") else rect[3]
        if isinstance(offs, list) and (
                any(isinstance(o, bool) or not isinstance(o, int) for o in offs)
                or len(set(offs)) != len(offs)
                or any(not 0 <= o < n for o in offs)):
            continue          # offsets the record check already refused
        if not isinstance(offs, list) or k not in offs:
            err(f"{where} room {name!r}: door cell {cell} is offset {k} of "
                f"its {side} wall, which the inline record's doors.{side} "
                f"{offs if isinstance(offs, list) else []} do not list")


def _check_storey_doors(doors, by_name, bound, bound_name, where, err):
    """One storey's (or the basement's) doors, in this frame: ``a`` names a
    room of the storey, ``b`` another or is null (the door opens outward);
    a pair opens two cells — the first on ``a``'s wall ring, the second on
    ``b``'s, one step apart — an outward door one cell on ``a``'s ring; no
    pair of rooms repeats. Returns every cell the doors opened."""
    if doors is None:
        doors = []
    if not isinstance(doors, list):
        err(f"{where}: doors must be a list, not {doors!r}")
        doors = []
    opened, seen_pairs = [], set()
    for d in doors:
        if not isinstance(d, dict):
            err(f"{where}: a door is not a JSON object")
            continue
        a, bb = d.get("a"), d.get("b")
        dw = f"{where} door {a!r}" + (f"-{bb!r}" if bb is not None else "")
        if not isinstance(a, str) or a not in by_name:
            err(f"{dw}: {a!r} names no room of this storey")
            continue
        if bb is not None and (not isinstance(bb, str) or bb not in by_name):
            err(f"{dw}: {bb!r} names no room of this storey")
            continue
        if bb is not None and bb == a:
            err(f"{dw}: a door cannot join a room to itself")
            continue
        cells = d.get("cells")
        if bb is not None and (not isinstance(cells, list)
                               or len(cells) != 2):
            err(f"{dw}: a door between two rooms opens two cells, one on "
                f"each ring, not {cells!r}")
            continue
        if bb is None and (not isinstance(cells, list) or len(cells) != 1):
            err(f"{dw}: an outward door opens one cell, not {cells!r}")
            continue
        if any(not _int_cell(c) for c in cells):
            err(f"{dw}: a cell of {cells!r} is not an [x, y] pair")
            continue
        pairs = ((a, cells[0]),) if bb is None else ((a, cells[0]),
                                                     (bb, cells[1]))
        for name, cell in pairs:
            if bound is not None and not _inside(cell, bound):
                err(f"{dw}: cell {cell} is not a cell inside the {bound_name}")
        for name, cell in pairs:
            rect = by_name[name][0]
            if rect is None or (bound is not None and not _inside(cell, bound)):
                continue
            if not _on_ring(rect, cell):
                err(f"{dw}: cell {cell} is not on room {name!r}'s ring")
        if bb is not None:
            ra, rb = by_name[a][0], by_name[bb][0]
            if ra is not None and rb is not None and \
                    abs(cells[0][0] - cells[1][0]) + \
                    abs(cells[0][1] - cells[1][1]) != 1:
                err(f"{dw}: cells {cells} are not neighbours (one step apart)")
            key = tuple(sorted((a, bb)))
            if key in seen_pairs:
                err(f"{dw}: repeats an earlier pair")
            seen_pairs.add(key)
        for cell in cells:
            if tuple(cell) in opened:
                err(f"{dw}: cell {cell} is opened twice")
        opened += [tuple(c) for c in cells]
    return opened


def _check_built(lib, b, by_id, retired_ids, groups, err, warn):
    bid = b.get("id")
    where = f"built {bid}"
    if not isinstance(bid, str) or not ID_RE.match(bid):
        err(f"{where}: id must be <recipe>.<band>.<wealth>.<settlement>.<tag>")
    recipe = lib.buildings.get(b.get("recipe")) if isinstance(b.get("recipe"), str) else None
    if recipe is None:
        err(f"{where}: recipe {b.get('recipe')!r} is not in the building library")
    band, wealth = b.get("band"), b.get("wealth")
    if band not in lib.bands:
        err(f"{where}: band must be one of {lib.bands}")
    elif recipe is not None and band not in (recipe.get("bands") or []):
        err(f"{where}: band {band!r} is not one of recipe {b.get('recipe')!r}'s "
            f"bands {recipe.get('bands')}")
    if wealth not in lib.tiers:
        err(f"{where}: wealth must be one of {lib.tiers}")
    # bl-04: an entry stands in its own band's file, built/<band>.json — a
    # hand-copied entry in another band's file is never read for that band
    home = (getattr(lib, "built_files", None) or {}).get(bid) \
        if isinstance(bid, str) else None
    if home is not None and isinstance(band, str):
        fname = os.path.basename(home)
        if fname != f"{band}.json":
            err(f"{where}: band {band!r} stands in {fname}; an entry belongs "
                f"in built/{band}.json")
    settlement = b.get("settlement")
    if settlement not in BUILT_SETTLEMENTS:
        err(f"{where}: settlement must be one of {BUILT_SETTLEMENTS}, not "
            f"{settlement!r}")
    if recipe is not None and b.get("shape") != recipe.get("shape"):
        err(f"{where}: shape must be the recipe's ({recipe.get('shape')!r}), "
            f"not {b.get('shape')!r}")
    if "retired" in b and not isinstance(b["retired"], bool):
        err(f"{where}: retired must be true or false, not {b['retired']!r}")
    if isinstance(bid, str) and ID_RE.match(bid):
        bits = bid.split(".")
        if (len(bits) < 5 or ".".join(bits[:-4]) != b.get("recipe")
                or bits[-4] != band or bits[-3] != wealth
                or bits[-2] != settlement
                or not BUILT_TAG_RE.match(bits[-1])):
            shown = (repr(settlement) if settlement in BUILT_SETTLEMENTS
                     else "<settlement>")
            err(f"{where}: id must be <recipe>.<band>.<wealth>.<settlement>.<tag>, "
                f"like {b.get('recipe')!r}.{band!r}.{wealth!r}.{shown}.<tag>")
    seed = b.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 1:
        err(f"{where}: seed must be an int >= 1, not {seed!r}")
    if b.get("source", "freeze") not in BUILT_SOURCES:
        err(f"{where}: source must be one of {BUILT_SOURCES}, not {b.get('source')!r}")
    fp = b.get("footprint")
    if not _size_ok(fp, lo=1, hi=BUILT_MAX_SIDE):
        err(f"{where}: footprint must be [w, h], 1-{BUILT_MAX_SIDE} cells")
        fp = None
    elif max(fp) > BUILT_WARN_SIDE:
        warn(f"{where}: footprint side {max(fp)} is past {BUILT_WARN_SIDE} cells")
    if b.get("doors") is not None:
        err(f"{where}: doors belong inside their storey")
    gtable = (groups or {}).get("groups") or {}

    # wings: exactly the recipe's, each under its own part name and its own
    # rect on the plan, with no more storeys than the wing recipe's (the
    # height rules may cap a wing below it). A recipe wing that stands twice
    # repeats its id verbatim (agri.dome twice); the parts tell the two apart
    raw_wings = b.get("wings")
    if raw_wings is None:
        raw_wings = []
    if not isinstance(raw_wings, list):
        err(f"{where}: wings must be a list, not {raw_wings!r}")
        raw_wings = []
    built_wings = [w for w in raw_wings if isinstance(w, dict)]
    if len(built_wings) != len(raw_wings):
        err(f"{where}: a wing entry is not a JSON object")

    built_ids = [w.get("wing") for w in built_wings]
    if any(not isinstance(wid, str) for wid in built_ids):
        err(f"{where}: a wing's id must be a string: {built_ids!r}")
    elif recipe is not None:
        recipe_ids = [e.get("wing") for e in recipe.get("wings") or []
                      if isinstance(e, dict)]
        if Counter(built_ids) != Counter(recipe_ids):
            err(f"{where}: wings {built_ids} do not cover the recipe's wings {recipe_ids}")
    parts = []
    for w in built_wings:
        p = w.get("part")
        if not isinstance(p, str) or not p:
            err(f"{where} wing {w.get('wing')}: part must be the wing's own "
                f"name, not {p!r}")
            p = None
        parts.append(p)
    part_seen = {}
    for w, p in zip(built_wings, parts):
        if p is not None and p in part_seen:
            err(f"{where} wing {w.get('wing')} part {p!r}: two wings stand "
                f"on one part (with {part_seen[p]})")
        elif p is not None:
            part_seen[p] = f"wing {w.get('wing')}"
    wing_rects = []
    for w, p in zip(built_wings, parts):
        ww = f"{where} wing {w.get('wing')}" + (f" part {p}" if p else "")
        r = w.get("rect")
        if not (isinstance(r, list) and len(r) == 4
                and all(isinstance(v, int) and not isinstance(v, bool)
                        for v in r)):
            err(f"{ww}: rect must be [x, y, w, h], not {r!r}")
            r = None
        elif r[2] < 1 or r[3] < 1 or fp is None or r[0] < 0 or r[1] < 0 \
                or r[0] + r[2] > fp[0] or r[1] + r[3] > fp[1]:
            err(f"{ww}: rect {r} is not inside the footprint {fp}")
            r = None
        wing_rects.append(tuple(r) if r else None)
    for i, ra in enumerate(wing_rects):
        for j in range(i + 1, len(wing_rects)):
            if ra is not None and wing_rects[j] is not None \
                    and _overlap(ra, wing_rects[j]):
                err(f"{where}: the rects of parts {parts[i]!r} and "
                    f"{parts[j]!r} overlap")

    storey_rects = defaultdict(list)   # building storey -> [(label, floor rect)]
    wing_room_rects = []               # every wing room's floor rect
    ground_outers = []                 # ground-storey wing rooms' outer rects
    ground_rooms = {}                  # wing index -> {name: (rect, record)}
    door_cells = []                    # every wing door cell, footprint frame
    records = []                       # every record a placed room stands on
    for wi, w in enumerate(built_wings):
        wid = w.get("wing")
        ww = f"{where} wing {wid}" + (f" part {parts[wi]}" if parts[wi] else "")
        wr = lib.wings.get(wid) if isinstance(wid, str) else None
        if wr is None:
            err(f"{ww}: is not in the wing library")
            continue
        if band in lib.bands and band not in (wr.get("bands") or []):
            err(f"{ww}: does not cover band {band!r}")
        storeys = w.get("storeys")
        wst = wr.get("storeys")
        # at least one storey and no more than the wing recipe's: the height
        # rules cap a wing where it stands (a merchant house's living wing is
        # one storey in a village), and the entry carries what was built
        if not (isinstance(storeys, list) and isinstance(wst, int)
                and not isinstance(wst, bool) and 1 <= len(storeys) <= wst):
            got = len(storeys) if isinstance(storeys, list) else storeys
            err(f"{ww}: storeys must be a list of 1 to {wst} storey(s), "
                f"not {got}")
            continue
        for i, st in enumerate(storeys):
            if not isinstance(st, dict):
                err(f"{ww} storey {i}: is not a JSON object")
                continue
            sw = f"{ww} storey {i}"
            if not (isinstance(st.get("rooms"), list) and st["rooms"]):
                err(f"{sw}: a storey holds at least one room")
                continue
            by_name = _check_storey_rooms(lib, st, fp, "footprint", sw, err,
                                          by_id, retired_ids, gtable)
            for name, (rect, rec) in by_name.items():
                if rec is not None:
                    records.append(rec)
                if rect is None:
                    continue
                outer = (rect[0] - 1, rect[1] - 1, rect[2] + 2, rect[3] + 2)
                if wing_rects[wi] is not None and not (
                        wing_rects[wi][0] <= outer[0]
                        and wing_rects[wi][1] <= outer[1]
                        and outer[0] + outer[2] <= wing_rects[wi][0] + wing_rects[wi][2]
                        and outer[1] + outer[3] <= wing_rects[wi][1] + wing_rects[wi][3]):
                    err(f"{sw} room {name!r}: its outer rect {list(outer)} "
                        f"is not inside the wing's rect {list(wing_rects[wi])}")
                storey_rects[i].append((f"{wid} {name}", rect))
                wing_room_rects.append((f"{wid} {name}", rect))
                if i == 0:
                    ground_outers.append((f"{wid} {name}", outer))
            opened = _check_storey_doors(st.get("doors"), by_name, fp,
                                         "footprint", sw, err)
            door_cells += opened
            if i == 0:
                ground_rooms[wi] = by_name
            stairs = st.get("stairs")
            if stairs is not None and not isinstance(stairs, dict):
                err(f"{sw}: stairs must be an object holding stair cells, "
                    f"not {stairs!r}")
            stairs = stairs if isinstance(stairs, dict) else {}
            for key, wants in (("up", i < len(storeys) - 1), ("down", i > 0)):
                cell = stairs.get(key)
                if wants and cell is None:
                    why = ("the stair to the storey above" if key == "up"
                           else "the landing from below")
                    err(f"{ww} storey {i}: needs stairs.{key} ({why})")
                elif not wants and cell is not None:
                    if len(storeys) == 1:
                        why = "a one-storey wing carries neither"
                    else:
                        why = (f"storey {i} is the "
                               f"{'top' if key == 'up' else 'ground'} storey")
                    err(f"{ww} storey {i}: carries stairs.{key}, but {why}")
                elif cell is not None and not _int_cell(cell):
                    err(f"{ww} storey {i}: stairs.{key} must be an [x, y] "
                        f"cell, not {cell!r}")
                elif cell is not None and fp is not None and not _inside(cell, fp):
                    err(f"{ww} storey {i}: stairs.{key} {cell} is outside "
                        f"the footprint {fp}")
                elif cell is not None:
                    # a stair stands on a floor of its own storey, inside its
                    # own wing, on no cell a door opens. A door's cell is asked
                    # of first: it lies in a wall, so it is on no floor too,
                    # and "a door opens it" is the line that helps
                    if wing_rects[wi] is not None \
                            and not _in_rect(wing_rects[wi], cell):
                        err(f"{ww} storey {i}: stairs.{key} {cell} is outside "
                            f"the wing's rect {list(wing_rects[wi])}")
                    elif tuple(cell) in opened:
                        err(f"{ww} storey {i}: stairs.{key} {cell} is a cell "
                            f"a door opens")
                    elif not any(rect is not None and _in_rect(rect, cell)
                                 for _n, (rect, _rec) in by_name.items()):
                        err(f"{ww} storey {i}: stairs.{key} {cell} is on no "
                            f"room's floor")
            entrance_here = None
            en0 = b.get("entrance")
            if i == 0 and isinstance(en0, dict) and en0.get("part") == parts[wi]:
                entrance_here = (en0.get("room"), en0.get("cell"))
            _check_inline_doors(st, by_name, entrance_here, sw, err)
        # bl-04: a stair's two ends stand on one cell — the landing on storey
        # n+1 over the stair up on storey n (design 14, decision 4)
        for i in range(1, len(storeys)):
            lo, hi = storeys[i - 1], storeys[i]
            if not (isinstance(lo, dict) and isinstance(hi, dict)):
                continue
            up = lo.get("stairs").get("up") \
                if isinstance(lo.get("stairs"), dict) else None
            down = hi.get("stairs").get("down") \
                if isinstance(hi.get("stairs"), dict) else None
            if _int_cell(up) and _int_cell(down) and up != down:
                err(f"{ww} storey {i}: stairs.down {down} is not over storey "
                    f"{i - 1}'s stairs.up {up}: a stair's two ends stand on "
                    f"one cell")
    for i, rects in sorted(storey_rects.items()):
        _report_overlaps(rects, f"{where} storey {i}", err)

    # the entrance: the outside door, on the footprint's edge
    en = b.get("entrance")
    if not isinstance(en, dict):
        err(f"{where}: entrance must be an object")
    else:
        ep, ern = en.get("part"), en.get("room")
        ew = (next((k for k, p in enumerate(parts) if p == ep), None)
              if isinstance(ep, str) else None)
        room = None
        if ew is None:
            err(f"{where}: entrance part {ep!r} names no wing of the entry")
        else:
            if recipe is not None:
                rw = (recipe.get("entrance") or {}).get("wing")
                if rw is not None and built_wings[ew].get("wing") != rw:
                    err(f"{where}: the entrance part's wing "
                        f"{built_wings[ew].get('wing')!r} is not the "
                        f"recipe's entrance wing {rw!r}")
            room = (ground_rooms.get(ew, {}).get(ern)
                    if isinstance(ern, str) else None)
            if room is None:
                err(f"{where}: entrance room {ern!r} is not a placed "
                    f"ground-storey room of part {ep!r}")
        cell = en.get("cell")
        if not _int_cell(cell) or (fp is not None and not _inside(cell, fp)):
            err(f"{where}: entrance cell {cell!r} is not a cell inside "
                f"the footprint")
        else:
            if fp is not None and cell[0] not in (0, fp[0] - 1) \
                    and cell[1] not in (0, fp[1] - 1):
                err(f"{where}: entrance cell {cell} is not on the footprint's edge")
            if room is not None and room[0] is not None \
                    and not _on_ring(room[0], cell):
                err(f"{where}: entrance cell {cell} is not on room "
                    f"{ern!r}'s ring")
            if tuple(cell) in door_cells:
                err(f"{where}: entrance cell {cell} is also a door cell")

    # corridors: a spine's walled corridor, the only thing that joins its
    # parts — its rect, its wall and the cells the layout opened on it
    corridor_rects = []
    raw_corridors = b.get("corridors")
    if raw_corridors is None:
        raw_corridors = []
    if not isinstance(raw_corridors, list):
        err(f"{where}: corridors must be a list, not {raw_corridors!r}")
        raw_corridors = None
    for i, c in enumerate(raw_corridors or []):
        cw = f"{where} corridor {i}"
        if not isinstance(c, dict):
            err(f"{cw}: is not a JSON object")
            continue
        r = c.get("rect")
        if not (isinstance(r, list) and len(r) == 4
                and all(isinstance(v, int) and not isinstance(v, bool)
                        for v in r)):
            err(f"{cw}: rect must be [x, y, w, h], not {r!r}")
            r = None
        elif r[2] < 1 or r[3] < 1 or fp is None or r[0] < 0 or r[1] < 0 \
                or r[0] + r[2] > fp[0] or r[1] + r[3] > fp[1]:
            err(f"{cw}: rect {r} is not inside the footprint {fp}")
            r = None
        wall = c.get("wall")
        if not isinstance(wall, str) or not wall.strip():
            err(f"{cw}: wall must be the corridor's wall material, "
                f"not {wall!r}")
        cells = c.get("doors")
        if cells is None:
            cells = []
        if not isinstance(cells, list):
            err(f"{cw}: doors must be a list of cells, not {cells!r}")
            cells = []
        seen = set()
        for cell in cells:
            if not _int_cell(cell):
                err(f"{cw}: door {cell!r} is not an [x, y] pair")
                continue
            if fp is not None and not _inside(cell, fp):
                err(f"{cw}: door {cell} is not a cell inside the footprint")
            elif r is not None and not _on_edge(r, cell):
                err(f"{cw}: door {cell} is not on the corridor's own edge")
            if tuple(cell) in seen:
                err(f"{cw}: door {cell} is opened twice")
            seen.add(tuple(cell))
        if r is not None:
            corridor_rects.append((i, tuple(r)))
    for i, cr in corridor_rects:
        for j, wr in enumerate(wing_rects):
            if wr is not None and _overlap(cr, wr):
                err(f"{where}: corridor {i} {list(cr)} overlaps the rect of "
                    f"part {parts[j]!r}")
    for a, (i, cr) in enumerate(corridor_rects):
        for j, dr in corridor_rects[a + 1:]:
            if _overlap(cr, dr):
                err(f"{where}: the rects of corridors {i} and {j} overlap")
    if recipe is not None and recipe.get("shape") == "spine" \
            and isinstance(raw_corridors, list) and not corridor_rects:
        err(f"{where}: a spine recipe's entry needs its corridor — without "
            "it the parts do not touch")

    # outdoor rooms: unwalled, in the open space the wings leave
    outdoor_fams = lib.outdoor_families()
    onames = set()
    orects = []
    outdoor = b.get("outdoor")
    if outdoor is None:
        outdoor = []
    if not isinstance(outdoor, list):
        err(f"{where}: outdoor must be a list, not {outdoor!r}")
        outdoor = []
    for o in outdoor:
        if not isinstance(o, dict):
            err(f"{where} outdoor: an entry is not a JSON object")
            continue
        name = o.get("name")
        ow = f"{where} outdoor {name!r}"
        if not isinstance(name, str) or not name:
            err(f"{ow}: an outdoor room needs a name: a string, not {name!r}")
        elif name in onames:
            err(f"{ow}: name repeats")
        if isinstance(name, str):
            onames.add(name)
        rect, record = _check_built_room(lib, o, by_id, retired_ids, gtable,
                                         fp, "footprint", ow, err, full=False)
        if record is not None:
            fam = record.get("family")
            if fam not in outdoor_fams:
                err(f"{ow}: family {fam!r} is not one of the outdoor "
                    f"families {sorted(outdoor_fams)}")
            else:
                records.append(record)
        if rect is not None:
            orects.append((name, rect))
    _report_overlaps(orects, f"{where} outdoor", err)
    for on, orct in orects:
        on_rooms = [wn for wn, wrct in wing_room_rects if _overlap(orct, wrct)]
        for wn in on_rooms:
            err(f"{where}: outdoor {on!r} overlaps {wn!r}")
        if not on_rooms:
            # the walls between and around a wing's rooms are the wing's own:
            # an outdoor room stands on none of them
            for i, wr in enumerate(wing_rects):
                if wr is not None and _overlap(orct, wr):
                    err(f"{where}: outdoor {on!r} overlaps the rect of part "
                        f"{parts[i]!r}")
        for i, cr in corridor_rects:
            if _overlap(orct, cr):
                err(f"{where}: outdoor {on!r} overlaps corridor {i}")

    # the basement: its own frame under its building, stair cells in both
    base = b.get("basement")
    if base is not None:
        bw = f"{where} basement"
        if not isinstance(base, dict):
            err(f"{bw}: must be an object")
            base = None
    if base is not None:
        if base.get("entry") not in ("stair", "bulkhead"):
            err(f'{bw}: entry must be "stair" or "bulkhead"')
        bfp = base.get("footprint")
        if not _size_ok(bfp, lo=1, hi=BUILT_MAX_SIDE):
            err(f"{bw}: footprint must be [w, h], 1-{BUILT_MAX_SIDE} cells")
            bfp = None
        elif fp is not None and bfp[0] * bfp[1] > fp[0] * fp[1] \
                + sum(r[2] * r[3] for _, r in orects):
            warn(f"{bw}: footprint {bfp} exceeds the building footprint plus "
                 f"the outdoor rooms (rl-27's cap)")
        at = base.get("at")
        if not _int_cell(at):
            err(f"{bw}: at must be [x, y], not {at!r}")
        elif bfp is not None and fp is not None and not (
                0 <= at[0] and 0 <= at[1]
                and at[0] + bfp[0] <= fp[0] and at[1] + bfp[1] <= fp[1]):
            err(f"{bw}: at {at} puts the basement's footprint {bfp} outside "
                f"the building's {fp}")
        by_name = _check_storey_rooms(lib, base, bfp, "basement footprint",
                                      bw, err, by_id, retired_ids, gtable)
        _report_overlaps([(n, r) for n, (r, _rec) in by_name.items()
                          if r is not None], bw, err)
        records += [rec for _r, rec in by_name.values() if rec is not None]
        _check_storey_doors(base.get("doors"), by_name, bfp,
                            "basement footprint", bw, err)
        _check_inline_doors(base, by_name, None, bw, err)
        # bl-04: the foundation rule (design 8.4) — the basement stands under
        # the building: every cell of its footprint, placed by at, lies under
        # a wing's rect, a corridor or one of the building's own outdoor
        # rooms; never under open ground. It may be smaller than the building
        # and need not fill its shape
        # judged only on a basement placed inside the footprint and wings
        # that all have a usable rect: anything else is already reported
        if _int_cell(at) and bfp is not None and fp is not None \
                and 0 <= at[0] and 0 <= at[1] \
                and at[0] + bfp[0] <= fp[0] and at[1] + bfp[1] <= fp[1] \
                and all(r is not None for r in wing_rects):
            under = [r for r in wing_rects if r is not None] \
                + [r for _i, r in corridor_rects] + [r for _n, r in orects]
            void = [(x, y) for x in range(at[0], at[0] + bfp[0])
                    for y in range(at[1], at[1] + bfp[1])
                    if not any(_in_rect(r, (x, y)) for r in under)]
            if void:
                err(f"{bw}: footprint {bfp} at {at} reaches past the building "
                    f"above it — {len(void)} cell(s) under open ground, the "
                    f"first {list(min(void, key=lambda c: (c[1], c[0])))} "
                    f"(the foundation rule)")
        stairs = base.get("stairs") if isinstance(base.get("stairs"), dict) else {}
        for key, bound, label in (("ground", fp, "footprint"),
                                  ("cellar", bfp, "basement footprint")):
            cell = stairs.get(key)
            if not _int_cell(cell) or (bound is not None and not _inside(cell, bound)):
                err(f"{bw}: stairs.{key} {cell!r} is not a cell inside the {label}")
        bh = base.get("bulkhead")
        if base.get("entry") == "bulkhead" and not isinstance(bh, dict):
            err(f"{bw}: a bulkhead entry needs its cell")
        elif bh is not None and not isinstance(bh, dict):
            err(f"{bw}: bulkhead must be an object holding a cell and a "
                f"cellar cell, not {bh!r}")
        if isinstance(bh, dict):
            cell, cellar = bh.get("cell"), bh.get("cellar")
            if not _int_cell(cell) or (fp is not None and not _inside(cell, fp)):
                err(f"{bw}: bulkhead cell {cell!r} is not a cell inside "
                    f"the footprint")
            else:
                for name, outer in ground_outers:
                    if outer[0] <= cell[0] < outer[0] + outer[2] \
                            and outer[1] <= cell[1] < outer[1] + outer[3]:
                        err(f"{bw}: bulkhead cell {cell} lies in wing room "
                            f"{name!r}'s rect")
                        break
            if not _int_cell(cellar) or (bfp is not None and not _inside(cellar, bfp)):
                err(f"{bw}: bulkhead cellar {cellar!r} is not a cell inside "
                    f"the basement")
        # the stairs against the ground: judged only on a basement placed
        # inside the footprint — anything else is already reported
        placed = _int_cell(at) and bfp is not None and fp is not None \
            and 0 <= at[0] and 0 <= at[1] \
            and at[0] + bfp[0] <= fp[0] and at[1] + bfp[1] <= fp[1]
        _check_cellar_stairs(base, bfp, at if placed else None, parts,
                             wing_rects, by_name, bw, err)

    # sleeps: what the stamp advertises to cover residents — every placed
    # room whose record is a sleep family, inline records and the basement's
    # included
    total = {"singles": 0, "couples": 0}
    for rec in records:
        if rec.get("family") in SLEEP_FAMILIES:
            # a record's sleeps were checked where its room stands; a wrong
            # one was reported there, and is counted as none here
            rsl = rec.get("sleeps")
            rsl = rsl if isinstance(rsl, dict) else {}
            for key in ("singles", "couples"):
                n = rsl.get(key)
                if isinstance(n, int) and not isinstance(n, bool):
                    total[key] += n
    if b.get("sleeps") is None:
        err(f"{where}: sleeps is required — the number a stamp advertises "
            f"to cover residents")
    elif b.get("sleeps") != total:
        err(f"{where}: sleeps {b.get('sleeps')} is not the placed bedrooms' {total}")


def _check_cellar_stairs(base, bfp, at, parts, wing_rects, by_name, bw, err):
    """The basement's place under its part and its stairs' two ends: ``part``
    names the wing the cellar lies under, a cellar stair stands on a cellar
    room's floor, right under its ground stair (the ground cell less ``at``),
    and a bulkhead lands inside the cellar — right under its hatch when the
    hatch stands over the basement's footprint, on a cellar floor beside
    it when the hatch stands past it (the stair runs in under the wall)."""
    part = base.get("part")
    rect = None
    if part is None:
        err(f"{bw}: part is required — the wing the cellar lies under")
    elif part not in parts:
        err(f"{bw}: part {part!r} names none of the entry's wings")
    else:
        rect = wing_rects[parts.index(part)]
    stairs = base.get("stairs") if isinstance(base.get("stairs"), dict) else {}
    ground, cell = stairs.get("ground"), stairs.get("cellar")
    bh = base.get("bulkhead") if isinstance(base.get("bulkhead"), dict) else {}
    floors = [r for r, _rec in by_name.values() if r is not None]
    ends = [("stairs.cellar", cell)]
    if bh:
        ends.append(("bulkhead cellar", bh.get("cellar")))
    for label, c in ends:
        if _int_cell(c) and bfp is not None and _inside(c, bfp) and floors \
                and not any(_in_rect(r, c) for r in floors):
            err(f"{bw}: {label} {c} is on no cellar room's floor")
    if bh and _int_cell(cell) and cell == bh.get("cellar"):
        err(f"{bw}: the bulkhead lands on stairs.cellar {cell}: each stair "
            f"has a cell of its own")
    if not _int_cell(at):
        return
    if base.get("entry") == "stair" and _int_cell(ground):
        if rect is not None and not _in_rect(rect, ground):
            err(f"{bw}: stairs.ground {ground} is outside part {part!r}'s "
                f"rect {list(rect)}")
        if _int_cell(cell) and [ground[0] - at[0], ground[1] - at[1]] != list(cell):
            err(f"{bw}: stairs.cellar {cell} is not under stairs.ground "
                f"{ground} (at {at} puts "
                f"{[ground[0] - at[0], ground[1] - at[1]]} under it): a "
                f"stair's two ends stand on one cell")
    landings = []
    if base.get("entry") == "bulkhead":
        landings.append(("stairs", ground, cell))
    if bh:
        landings.append(("bulkhead", bh.get("cell"), bh.get("cellar")))
    for label, hatch, land in landings:
        if not (_int_cell(hatch) and _int_cell(land)) or bfp is None:
            continue
        under = [hatch[0] - at[0], hatch[1] - at[1]]
        if _inside(under, bfp) and list(land) != under:
            err(f"{bw}: the {label} cell {hatch} stands over cellar cell "
                f"{under}, but its stair lands at {land}: a bulkhead lands "
                f"right under its hatch")


def check_built(lib, err, warn, rooms=None, groups=None):
    """Every built entry (design 14): a whole building frozen as data — room
    references with their placements, inline records for the rooms the build
    itself composed, doors inside the storey they open (outward doors
    included), stairs, the basement and the outdoor rooms, all in the
    building's own frame — and bl-04's geometry: a stair's two ends stand on
    one cell, storey over storey; a door on an inline room stands on one of
    its record's own ``doors`` offsets; the basement stands under the
    building (the foundation rule); the entry stands in its own band's file;
    and the cellar's stairs: the basement names the ``part`` it lies under,
    each cellar stair stands right under its ground stair, and a bulkhead
    lands inside the cellar (right under its hatch when the hatch stands
    over it). Reachability is still left to the build gate. A retired entry still checks — its id
    is never reused, but the data must stay valid. ``rooms`` is the fixed
    rooms list and ``groups`` the groups table (``fixed_rooms.load()`` and
    ``room_groups.load()`` when left out); with no built entries there is
    nothing to check and neither is read."""
    if not lib.built:
        return
    from . import fixed_rooms, room_groups
    rooms = fixed_rooms.load() if rooms is None else rooms
    by_id = {r.get("id"): r for r in fixed_rooms.active(rooms)}
    retired_ids = {r.get("id") for r in (rooms or [])} - set(by_id)
    groups = room_groups.load() if groups is None else groups
    for b in lib.built.values():
        _check_built(lib, b, by_id, retired_ids, groups, err, warn)


def check_recipes(lib, err, warn, info=None):
    """Wing and building recipes (design 8.1-8.3), called from ``check``."""
    check_wings(lib, err, warn, info or (lambda _n: None))
    check_buildings(lib, err, warn)


def check(lib, sources_path=SOURCES_PATH):
    """(errors, warnings, infos) for the whole library. The infos are the
    informational notes — defaults applied as the design says, families with
    no layouts by design — reported as a count, not item by item."""
    errors, warnings, infos = list(lib.load_errors), [], []
    errors += getattr(lib, "dupes", [])
    err, warn, info = errors.append, warnings.append, infos.append
    for key in ("bands", "wealth", "conditions", "materialClasses", "categories", "roles",
                "families", "purposes", "anchors", "sizeBands"):
        if key not in lib.vocab:
            err(f"library.json: missing {key}")
    errors += check_role_access(lib.vocab)
    for p, fam in lib.vocab.get("purposes", {}).items():
        if fam not in lib.vocab.get("families", {}):
            err(f"library.json: purpose {p} names unknown family {fam!r}")
    sources = None
    if sources_path and os.path.exists(sources_path):
        with open(sources_path, "r", encoding="utf-8") as f:
            sources = {s["id"] for s in json.load(f)}
    for o in lib.objects.values():
        _check_object(lib, o, sources, err, warn)
    _check_materials(lib, err, warn)
    _check_conditions(lib, err)
    for l in lib.layouts.values():
        _check_layout(lib, l, err, warn)
        if lib.layout_files.get(l.get("id")) and \
                os.path.basename(lib.layout_files[l["id"]])[:-5] != l.get("family"):
            warn(f"layout {l.get('id')}: family {l.get('family')} in "
                 f"{os.path.basename(lib.layout_files[l['id']])}")
    _check_purposes(lib, err, warn)
    _check_purposefit(lib, err)
    for s in lib.suites.values():
        _check_suite(lib, s, err, warn)
    check_recipes(lib, err, warn, info)
    check_built(lib, err, warn)
    for fam in lib.vocab.get("families", {}):
        if lib.layouts and not lib.layouts_for(fam):
            info(f"family {fam} has no layouts")
    return errors, warnings, infos


# ------------------------------------------------------------------ coverage

def binding_matches(entry, obj):
    """A purpose binding entry names a category ("rack") or an object id or
    id prefix ("rack.weapon"), which picks out pieces a category lumps together.
    An entry starting with "!" excludes instead and matches nothing here (see
    ``binding_excluded``)."""
    if entry.startswith("!"):
        return False
    if "." in entry:
        oid = obj.get("id") or ""
        return oid == entry or oid.startswith(entry + ".")
    return obj.get("category") == entry


def binding_excluded(entries, obj):
    """Whether a binding list keeps ``obj`` out: an entry "!<category or id>"
    removes what it names from every other entry of the list, so a threshing
    barn's ["feed", "!feed.stall"] takes troughs and hay but never a stall."""
    return any(e.startswith("!") and binding_matches(e[1:], obj) for e in entries)


def candidates(lib, purpose, role, size, band, tier):
    """Objects that can fill a slot of ``role`` and ``size`` in a ``purpose``
    room of ``band`` at ``tier``, in the role's category order."""
    entry = ((lib.purposes.get(purpose) or {}).get("roles") or {}).get(role)
    if entry is None:
        entry = ((lib.purposes.get("*") or {}).get("roles") or {}).get(role) or []
    out = []
    for cat in entry:
        for o in lib.objects.values():
            if not binding_matches(cat, o) or binding_excluded(entry, o):
                continue
            if o.get("bands") != ["*"] and band not in (o.get("bands") or []):
                continue
            if tier not in (o.get("wealth") or []):
                continue
            if size is not None and _size_ok(o.get("size"), hi=8) and not _fits(o["size"], size):
                continue
            if _size_ok(o.get("size"), hi=8):
                small = min(o["size"]) < 2
                if role == "sleep.couple" and small:
                    continue      # a couple's bed sleeps two
                if role in ("sleep", "sleep.child", "cell.bed", "med.bed") and not small:
                    continue      # a single's bed sleeps one
            out.append(o)
    return out


def coverage(lib):
    """Gaps in required slots (optional ones are simply left out of a room):
    [(purpose, band, tier, layout id, slot id, role, size, widened)].
    ``widened`` is True when another wealth tier would fill it (a soft gap)."""
    gaps = []
    for purpose, fam in sorted(lib.vocab.get("purposes", {}).items()):
        for l in sorted(lib.layouts_for(fam), key=lambda l: l.get("id")):
            for s in l.get("slots") or []:
                if s.get("optional"):
                    continue
                for band in lib.bands:
                    for tier in lib.tiers:
                        if s.get("minWealth") and lib.tiers.index(tier) < lib.tiers.index(s["minWealth"]):
                            continue
                        if candidates(lib, purpose, s.get("role"), s.get("size"), band, tier):
                            continue
                        widened = any(candidates(lib, purpose, s.get("role"), s.get("size"), band, t)
                                      for t in lib.tiers if t != tier)
                        gaps.append((purpose, band, tier, l.get("id"), s.get("id"),
                                     s.get("role"), s.get("size"), widened))
    return gaps


# ------------------------------------------------------------------ text fill

def _material(lib, cls, band, tier, rng):
    """(name, colour) for a material class: the tier, then tiers toward modest,
    then any tier of the band, then the band's \"*\" entry."""
    by_band = (lib.materials.get(cls) or {})
    order = [tier] + sorted((t for t in lib.tiers if t != tier),
                            key=lambda t: abs(lib.tiers.index(t) - lib.tiers.index("modest")))
    for b in (band, "*"):
        for t in order:
            entries = ((by_band.get(b) or {}).get(t)) or []
            if entries:
                m = rng.choice(entries)
                return m["name"], rng.choice(m.get("colors") or [""])
    return cls, ""


def _condition_word(lib, cls, condition):
    words = lib.conditions.get(cls) or lib.conditions.get("*") or {}
    return words.get(condition, "") if condition != "kept" else ""


def _article(word):
    w = word.lower()
    if w.startswith(("hour", "honest", "heir")):
        return "an"
    if w.startswith(("uni", "use", "eu", "one", "ewe")):
        return "a"
    return "an" if w[:1] in "aeiou" else "a"


def fill_text(lib, obj, band, tier, condition, rng, fixed=None):
    """{"description", "physical", "materials"} for an object in a setting.
    ``rng`` is a random.Random seeded by the caller, so a re-roll repeats it.
    ``fixed`` ({part: material name}) pins the materials, as a shipped sprite's
    metadata does, so the words match the art."""
    parts = _object_parts(obj, band)
    picks = {p: _material(lib, cls, band, tier, rng) for p, cls in sorted(parts.items())}
    for p, name in (fixed or {}).items():
        if p in picks:
            colours = [c for by_tier in ((lib.materials.get(parts[p]) or {}).get(band) or {}).values()
                       for m in by_tier if m.get("name") == name for c in m.get("colors", [])]
            picks[p] = (name, colours[0] if colours else "")
    main = next(iter(parts.values()), "*")
    cond = _condition_word(lib, main, condition)
    noun = (obj.get("names") or {}).get(band) or (obj.get("names") or {}).get("*") or obj.get("id")

    def fill(text):
        def sub(m):
            tok = m.group(1)
            if tok.startswith("A:"):
                # "a"/"an" agreeing with whatever word comes next once filled
                return "\x00" + sub(re.match(r"(.*)", tok[2:]))
            if tok == "noun":
                return noun
            if tok == "condition":
                return cond
            if tok.endswith(".color"):
                name, colour = picks.get(tok[:-6], ("", ""))
                # "chrome chrome-plated steel": the material already says it
                return "" if colour and colour.lower() in name.lower() else colour
            return picks.get(tok, (tok, ""))[0]
        s = TOKEN_RE.sub(sub, text)
        s = re.sub(r"\x00\s*(\S+)", lambda m: _article(m.group(1)) + " " + m.group(1), s)
        s = re.sub(r"\s{2,}", " ", s.replace("\x00", ""))
        # "marble marble altar", "polished polished walnut": a word the fill repeated
        s = re.sub(r"\b(\w[\w-]*) \1\b", r"\1", s, flags=re.I)
        # a fixed "a"/"an" written before a token agrees with what filled it
        s = re.sub(r"\b([Aa]n?) ([A-Za-z][\w-]*)",
                   lambda m: (_article(m.group(2)) if m.group(1).islower()
                              else _article(m.group(2)).capitalize()) + " " + m.group(2), s)
        s = re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s{2,}", " ", s)).strip()
        return s[:1].upper() + s[1:]

    text = obj.get("text") or {}
    return {"description": fill(text.get("description", "")),
            "physical": fill(text.get("physical", "")),
            "materials": {p: v[0] for p, v in picks.items()}}


# ------------------------------------------------------------------ report

def report(lib, errors, warnings, infos=(), gaps=None, out=print):
    """Print a short summary for the ``library`` command."""
    out(f"library {lib.path}")
    out(f"  {len(lib.objects)} objects, {len(lib.layouts)} layouts, {len(lib.suites)} suites, "
        f"{len(lib.wings)} wings, {len(lib.buildings)} buildings, "
        f"{len([p for p in lib.purposes if not p.startswith('_')])} purposes")
    by_band = Counter()
    for o in lib.objects.values():
        for b in (lib.bands if o.get("bands") == ["*"] else o.get("bands") or []):
            by_band[b] += 1
    out("  objects per band: " + ", ".join(f"{b} {by_band[b]}" for b in lib.bands))
    out(f"  {len(errors)} error(s), {len(warnings)} warning(s), "
        f"{len(infos)} info note(s)")
    for e in errors:
        out("ERROR " + e)
    if gaps is not None:
        hard = [g for g in gaps if not g[7]]
        out(f"  coverage: {len(gaps)} slot gaps, {len(hard)} with no object at any tier")
        by = Counter((g[0], g[1], g[5]) for g in hard)
        for (purpose, band, role), n in sorted(by.items()):
            out(f"GAP {purpose} {band} {role} ({n})")
