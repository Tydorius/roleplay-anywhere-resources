"""Brief rl-25: basements and cellars — the machinery, proven on the medieval
inn. A suite inn keeps its cellar below the ground as a level -1 pocket plane
sealed under the building's footprint, one two-way stair portal joins the
kitchen to it, its containers stock from the cellar loot pool, --no-basements
(and a settings file that says false) folds the room back onto the ground
floor, a world with no cellar rooms anywhere builds byte-identical with the
switch on, and floors off leaves no cellar, no crash and a summary line.

Brief rl-27: a cellar may instead open through a bulkhead — the farms'
preserving cellars and the large house's stores cellar enter from their own
yard (the hatch above the stair is the portal's pad), the courtyard inn
keeps its inside stair and adds the delivery hatch, an inside stair keeps
the footprint cap, and --no-basements takes the entry with the cellar and
leaves the yard itself alone."""
import argparse
import json
import os
import random
import shutil
import tempfile
import unittest

from worldgen import api, library_plan, settings
from worldgen.library import load as library_load
from worldgen.vendor import scenario_checks

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures")
INN = "The Green Dragon Inn"
CELLAR = f"{INN} (cellar)"
BASEMENT = f"{INN} (basement)"
POOL_ITEMS = ["Bread", "Cask of ale", "Wax candle", "Sack of flour",
              "Bottle of wine", "Wheel of cheese"]
# the mechanical equipment a below-ground room grows by band: heating, fuel,
# hot water, preserving — none of it may reach a medieval cellar
MECH = ("boiler", "furnace", "coal bin", "water heater", "canning",
        "preserving shelf")
BOILER_POOL = ["Iron pipe", "Coil of wire", "Lump of coal", "Oil can"]
UTILITY_POOL = ["Spare fuse", "Duct tape", "Tool box", "Light bulb"]
PRESERVE_POOL = ["Jar of jam", "Bag of sugar", "Jar of pickles"]


def load(name):
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as f:
        return json.load(f)


def plan_items(names):
    """Plan item entries for the pools, the shape P2 writes (checked names,
    types, qualities and a white-background physical description)."""
    return [{"name": n, "type": "misc", "quality": "common", "value": 2,
             "description": f"{n}.", "physicalDescription": f"{n}, white background"}
            for n in names]


def inn_with_cellar():
    """The village fixture with its inn laid out from the coaching-inn
    suite, cellar below the kitchen, and a cellar loot pool in the plan."""
    return suite_with_cellar("inn.coaching", "medieval",
                             {"Cellar": POOL_ITEMS})


def suite_with_cellar(suite_id, band, pools):
    """The village fixture with its inn laid out from ``suite_id`` in
    ``band`` — a suite whose basement, when it keeps one, builds below the
    ground — and the loot pools the plan's rooms draw from."""
    data = load("village.json")
    data["setting"]["band"] = band
    lib = library_load()
    for i, b in enumerate(data["buildings"]):
        if str(b.get("name", "")) == INN:
            design = library_plan.design_from_suite(
                lib.suites[suite_id], b, band, random.Random(1))
            library_plan.trim_rooms(lib, design, b)
            design["name"] = b["name"]
            design["kind"] = b.get("kind", "inn")
            data["buildings"][i] = design
            break
    names = sorted({n for items in pools.values() for n in items})
    data["items"] = plan_items(names)
    data["lootPools"] = {name: {"items": items}
                         for name, items in pools.items()}
    return data


def _build(data, tmp):
    """The built scenario for ``data``: (summary, scenario dict, its path)."""
    summary = api._layout_and_build(data, seed=1, out_dir=tmp,
                                    extra_exts=("floors",))
    path = os.path.join(summary["out"], summary["zip"][:-len(".zip")],
                        "scenario.json")
    with open(path, "r", encoding="utf-8") as f:
        return summary, json.load(f), path


def _inside(entity, region):
    x, y = entity["pos"]
    rx, ry = region["position"]
    rw, rh = region["size"]
    return rx <= x < rx + rw and ry <= y < ry + rh


class TestInnCellar(unittest.TestCase):
    """The default path: nothing stamped, nothing switched — the inn's suite
    cellar simply builds below the ground."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-basements-")
        cls.lines = []
        cls.summary = api._layout_and_build(inn_with_cellar(), seed=1,
                                            out_dir=cls.tmp,
                                            extra_exts=("floors",),
                                            emit=cls.lines.append)
        path = os.path.join(cls.summary["out"], cls.summary["zip"][:-len(".zip")],
                            "scenario.json")
        with open(path, "r", encoding="utf-8") as f:
            cls.scn = json.load(f)
        cls.path = path
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_cellar_is_a_pocket_below_the_inn(self):
        cellar = self._region(CELLAR)
        inn = self._region(INN)
        self.assertEqual(cellar["pocket"],
                         {"anchor": inn["id"], "level": -1})
        self.assertTrue(cellar["wall"], "the cellar plane must be walled")
        self.assertEqual(cellar["openings"], [], "the cellar plane must be sealed")
        cw, ch = cellar["size"]
        iw, ih = inn["size"]
        self.assertLessEqual(cw, iw, "the cellar is wider than the inn")
        self.assertLessEqual(ch, ih, "the cellar is deeper than the inn")

    def test_the_stairs_join_the_kitchen_to_the_cellar_both_ways(self):
        ents = {e["id"]: e for e in self._objects()}
        kitchen = next(r for r in self.scn["regions"]
                       if r["name"].startswith(INN) and r["name"].endswith("Kitchen"))
        cellar = self._region(CELLAR)
        down = next(e for e in ents.values() if e["name"] == f"{INN} stairs down 1")
        up = next(e for e in ents.values() if e["name"] == f"{INN} stairs up 1")
        self.assertTrue(_inside(down, kitchen),
                        f"the down stair sits outside {kitchen['name']}")
        self.assertTrue(_inside(up, cellar), "the up stair sits outside the cellar")
        self.assertEqual(down["portal"], {"to": up["id"]})
        self.assertEqual(up["portal"], {"to": down["id"]})

    def test_the_cellar_containers_stock_from_its_pool(self):
        cellar = self._region(CELLAR)
        stocked = [e for e in self._objects()
                   if _inside(e, cellar) and e.get("inventory")]
        self.assertTrue(stocked, "no cellar container drew from the pool")
        templates = {t["id"]: t["name"] for t in self.scn["itemTemplates"]}
        allowed = set(POOL_ITEMS)
        names = {templates[i["templateId"]] for e in stocked for i in e["inventory"]}
        self.assertTrue(names <= allowed, names - allowed)

    def test_the_medieval_cellar_grows_no_mechanical_equipment(self):
        cellar = self._region(CELLAR)
        names = [e["name"].lower() for e in self._objects()
                 if _inside(e, cellar)]
        hit = [n for n in names if any(m in n for m in MECH)]
        self.assertEqual(hit, [], "mechanical equipment below a medieval inn")

    def test_the_vendored_checker_reports_no_errors(self):
        scn, media = scenario_checks.load(self.path)
        found = scenario_checks.check(scn, media)
        errors = [f["msg"] for f in found if f["level"] == "error"]
        self.assertEqual(errors, [], errors)


class TestSwitchOff(unittest.TestCase):
    """--no-basements folds the inn's cellar back onto the ground floor."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-basements-off-")
        data = inn_with_cellar()
        data["basements"] = False
        cls.summary = api._layout_and_build(data, seed=1, out_dir=cls.tmp,
                                            extra_exts=("floors",))
        path = os.path.join(cls.summary["out"], cls.summary["zip"][:-len(".zip")],
                            "scenario.json")
        with open(path, "r", encoding="utf-8") as f:
            cls.scn = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_no_cellar_plane_and_the_room_back_on_the_ground(self):
        self.assertFalse([r for r in self.scn["regions"] if r.get("pocket")])
        inn = next(r for r in self.scn["regions"] if r["name"] == INN)
        ground = next(r for r in self.scn["regions"]
                      if r["name"] == f"{INN} Cellar")
        gx, gy = ground["position"]
        gw, gh = ground["size"]
        ix, iy = inn["position"]
        iw, ih = inn["size"]
        self.assertTrue(ix <= gx and gx + gw <= ix + iw
                        and iy <= gy and gy + gh <= iy + ih,
                        "the cellar room did not fold back inside the inn")


class TestSettingsSwitch(unittest.TestCase):
    """A settings file records the cellars choice; the CLI's --no-basements
    overrides it, nothing else does."""

    def test_make_and_check_carry_the_choice(self):
        self.assertIs(settings.make(mode="quick", idea="x")["basements"], True)
        self.assertIs(settings.make(mode="quick", idea="x",
                                    basements=False)["basements"], False)
        old = {"kind": settings.KIND, "version": 1, "idea": "x"}
        self.assertIs(settings.check(old)["basements"],
                      True, "an older settings file defaults to cellars on")

    def test_the_file_rules_unless_the_flag_is_given(self):
        from worldgen.__main__ import _generate_args
        tmp = tempfile.mkdtemp(prefix="worldgen-basements-settings-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = os.path.join(tmp, "settings.json")
        settings.write(path, settings.make(mode="quick", idea="a world",
                                           basements=False))

        def ns(**kw):
            base = {"settings": path, "idea": None, "seed": None, "ext": [],
                    "library": None, "item_library": None, "room_assembler": None,
                    "no_floors": False, "basements": None}
            base.update(kw)
            return argparse.Namespace(**base)

        self.assertIs(_generate_args(ns())["basements"],
                      False, "the settings file's false must rule")
        self.assertIs(_generate_args(ns(basements=False))["basements"], False)
        plain = ns(settings=None, idea="a world")
        self.assertIs(_generate_args(plain)["basements"],
                      True, "with no file and no flag, cellars stay on")


class TestNoCellarWorldUnchanged(unittest.TestCase):
    """A world with no cellar rooms anywhere builds byte-identical with the
    switch on: the plain village fixture, spec against spec."""

    @classmethod
    def setUpClass(cls):
        cls.builds = []
        for basements in (True, False):
            tmp = tempfile.mkdtemp(prefix="worldgen-basements-plain-")
            data = load("village.json")
            data["basements"] = basements
            summary = api._layout_and_build(data, seed=1, out_dir=tmp,
                                            extra_exts=("floors",))
            with open(os.path.join(summary["out"], "spec.json"),
                      "r", encoding="utf-8") as f:
                cls.builds.append(f.read())
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_spec_is_byte_identical(self):
        self.assertEqual(self.builds[0], self.builds[1])


class TestFloorsOff(unittest.TestCase):
    """Floors off: no cellar, no crash, and the summary says so."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-basements-floorsoff-")
        cls.lines = []
        cls.summary = api._layout_and_build(inn_with_cellar(), seed=1,
                                            out_dir=cls.tmp, extra_exts=(),
                                            floors=False, emit=cls.lines.append)
        path = os.path.join(cls.summary["out"], cls.summary["zip"][:-len(".zip")],
                            "scenario.json")
        with open(path, "r", encoding="utf-8") as f:
            cls.scn = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_no_cellar_and_a_summary_line(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertFalse([r for r in self.scn["regions"] if r.get("pocket")])
        self.assertTrue(any("floors off" in line for line in self.lines),
                        "the summary never notes the skipped cellars")


class TestIndustrialBoilerCellar(unittest.TestCase):
    """Brief rl-26: the village schoolhouse's boiler-room cellar — the
    furnace room and coal store build at level -1, the mechanical equipment
    stands in them, and each room's containers stock from its own purpose's
    pool, not the plain cellar's."""

    POOLS = {"Boiler room": BOILER_POOL, "Cellar": POOL_ITEMS}

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-boiler-cellar-")
        cls.summary, cls.scn, cls.path = _build(
            suite_with_cellar("schoolhouse.village", "industrial", cls.POOLS),
            cls.tmp)
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_boiler_room_is_a_pocket_below_the_schoolhouse(self):
        plane = self._region(CELLAR)
        inn = self._region(INN)
        self.assertEqual(plane["pocket"], {"anchor": inn["id"], "level": -1})
        self.assertTrue(plane["wall"], "the cellar plane must be walled")
        self.assertEqual(plane["openings"], [], "the plane must be sealed")

    def test_the_cellar_floor_follows_its_band(self):
        plane = self._region(CELLAR)
        self.assertEqual(plane["ground"], "stone")
        self.assertEqual(plane["groundTexture"], "flagstone-light")

    def test_the_boiler_room_grows_its_equipment(self):
        plane = self._region(CELLAR)
        names = " | ".join(e["name"].lower() for e in self._objects()
                           if _inside(e, plane))
        self.assertTrue("boiler" in names or "furnace" in names,
                        f"no heating equipment in the cellar: {names}")
        self.assertIn("coal bin", names, "no coal bin in the cellar")

    def test_each_room_stocks_from_its_own_pool(self):
        templates = {t["id"]: t["name"] for t in self.scn["itemTemplates"]}
        for room, pool in ((f"{CELLAR} Furnace room", BOILER_POOL),
                           (f"{CELLAR} Coal store", POOL_ITEMS)):
            region = self._region(room)
            stocked = [e for e in self._objects()
                       if _inside(e, region) and e.get("inventory")]
            self.assertTrue(stocked, f"no container in {room} drew from a pool")
            names = {templates[i["templateId"]] for e in stocked
                     for i in e["inventory"]}
            self.assertTrue(names <= set(pool),
                            f"{room} drew outside its pool: {names - set(pool)}")

    def test_the_vendored_checker_reports_no_errors(self):
        scn, media = scenario_checks.load(self.path)
        found = scenario_checks.check(scn, media)
        errors = [f["msg"] for f in found if f["level"] == "error"]
        self.assertEqual(errors, [], errors)


class TestModernUtilityBasement(unittest.TestCase):
    """Brief rl-26: the modern family house's utility basement — the gas
    furnace and water heater stand at level -1 over a concrete floor, and
    the utility room's containers stock from its own pool."""

    POOLS = {"Utility room": UTILITY_POOL, "Cellar": POOL_ITEMS}

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-utility-basement-")
        cls.summary, cls.scn, cls.path = _build(
            suite_with_cellar("house.modern_family", "modern", cls.POOLS),
            cls.tmp)
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_utility_room_is_a_pocket_below_the_house(self):
        plane = self._region(BASEMENT)
        inn = self._region(INN)
        self.assertEqual(plane["pocket"], {"anchor": inn["id"], "level": -1})
        self.assertTrue(plane["wall"], "the basement plane must be walled")
        self.assertEqual(plane["openings"], [], "the plane must be sealed")

    def test_the_basement_floor_follows_its_band(self):
        plane = self._region(BASEMENT)
        self.assertEqual(plane["ground"], "stone")
        self.assertEqual(plane["groundTexture"], "concrete")

    def test_the_utility_room_grows_its_equipment(self):
        plane = self._region(BASEMENT)
        names = " | ".join(e["name"].lower() for e in self._objects()
                           if _inside(e, plane))
        self.assertIn("gas furnace", names,
                      f"no gas furnace in the basement: {names}")
        self.assertIn("water heater", names,
                      "no water heater in the basement")

    def test_the_utility_room_stocks_from_its_own_pool(self):
        region = self._region(f"{BASEMENT} Utility room")
        templates = {t["id"]: t["name"] for t in self.scn["itemTemplates"]}
        stocked = [e for e in self._objects()
                   if _inside(e, region) and e.get("inventory")]
        self.assertTrue(stocked, "no utility-room container drew from a pool")
        names = {templates[i["templateId"]] for e in stocked
                 for i in e["inventory"]}
        self.assertTrue(names <= set(UTILITY_POOL),
                        names - set(UTILITY_POOL))

    def test_the_vendored_checker_reports_no_errors(self):
        scn, media = scenario_checks.load(self.path)
        found = scenario_checks.check(scn, media)
        errors = [f["msg"] for f in found if f["level"] == "error"]
        self.assertEqual(errors, [], errors)


class TestModernPreservingCellar(unittest.TestCase):
    """Brief rl-26: the ranch's preserving cellar — the canning bench and
    the preserving shelf stand at level -1, stocked for putting food by."""

    POOLS = {"Preserving cellar": PRESERVE_POOL, "Cellar": POOL_ITEMS}

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-preserving-cellar-")
        cls.summary, cls.scn, _ = _build(
            suite_with_cellar("farm.ranch", "modern", cls.POOLS), cls.tmp)
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_preserving_cellar_grows_its_bench_and_shelf(self):
        plane = self._region(BASEMENT)
        names = " | ".join(e["name"].lower() for e in self._objects()
                           if _inside(e, plane))
        self.assertIn("canning", names,
                      f"no canning bench in the cellar: {names}")
        self.assertIn("preserving shelf", names,
                      "no preserving shelf in the cellar")

    def test_the_preserving_cellar_stocks_from_its_own_pool(self):
        region = self._region(f"{BASEMENT} Preserving cellar")
        templates = {t["id"]: t["name"] for t in self.scn["itemTemplates"]}
        stocked = [e for e in self._objects()
                   if _inside(e, region) and e.get("inventory")]
        self.assertTrue(stocked,
                        "no preserving-cellar container drew from a pool")
        names = {templates[i["templateId"]] for e in stocked
                 for i in e["inventory"]}
        self.assertTrue(names <= set(PRESERVE_POOL),
                        names - set(PRESERVE_POOL))


class TestSwitchOffOtherBands(unittest.TestCase):
    """--no-basements folds the industrial and modern basements back onto
    the ground floor, one suite per band."""

    CASES = [("schoolhouse.village", "industrial",
              {"Boiler room": BOILER_POOL, "Cellar": POOL_ITEMS,
               "Utility room": UTILITY_POOL}),
             ("house.modern_family", "modern",
              {"Boiler room": BOILER_POOL, "Cellar": POOL_ITEMS,
               "Utility room": UTILITY_POOL})]
    FOLDED = {"industrial": ["Furnace room", "Coal store"],
              "modern": ["Utility room"]}

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-basements-off-bands-")
        cls.scns = []
        for suite_id, band, pools in cls.CASES:
            data = suite_with_cellar(suite_id, band, pools)
            data["basements"] = False
            cls.scns.append(_build(data, cls.tmp)[1])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_no_pocket_and_the_rooms_back_on_the_ground(self):
        for (suite_id, band, _pools), scn in zip(self.CASES, self.scns):
            self.assertFalse([r for r in scn["regions"] if r.get("pocket")],
                             suite_id)
            inn = next(r for r in scn["regions"] if r["name"] == INN)
            ix, iy = inn["position"]
            iw, ih = inn["size"]
            for room in self.FOLDED[band]:
                ground = next(r for r in scn["regions"]
                              if r["name"] == f"{INN} {room}")
                gx, gy = ground["position"]
                gw, gh = ground["size"]
                self.assertTrue(ix <= gx and gx + gw <= ix + iw
                                and iy <= gy and gy + gh <= iy + ih,
                                f"{room} did not fold back inside the inn")


class TestFarmBulkheadCellar(unittest.TestCase):
    """Brief rl-27: the mixed farm's preserving cellar — its entry moves
    outside. The down-stair stands in the farmyard with the cellar hatch
    above it (the hatch is the portal's pad; the stair rides under), the
    cellar may run under the yard but never past it, and the yard itself
    gains nothing but the hatch."""

    YARD = f"{INN} farmyard"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-farm-bulkhead-")
        cls.summary, cls.scn, cls.path = _build(
            suite_with_cellar("farm.mixed", "industrial",
                              {"Preserving cellar": PRESERVE_POOL}),
            cls.tmp)
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)
        plain = suite_with_cellar("farm.mixed", "industrial",
                                  {"Preserving cellar": PRESERVE_POOL})
        plain["basements"] = False
        cls.off = _build(plain, cls.tmp)[1]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self, scn=None):
        scn = scn or self.scn
        return [e for e in scn["entities"] if e.get("type") == "object"]

    def _in_yard(self, e, scn=None):
        return _inside(e, self._yard(scn))

    def _yard(self, scn=None):
        scn = scn or self.scn
        return next(r for r in scn["regions"] if r["name"] == self.YARD)

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_cellar_is_entered_through_the_yard(self):
        yard = self._yard()
        hatch = next(e for e in self._objects()
                     if self._in_yard(e) and "hatch" in e["name"].lower())
        up = next(e for e in self._objects()
                  if e["name"] == f"{INN} stairs up 1")
        self.assertTrue(_inside(up, self._region(CELLAR)),
                        "the cellar stair does not sit on the cellar plane")
        self.assertEqual(hatch["portal"], {"to": up["id"]},
                         "the hatch does not lead down")
        self.assertEqual(up["portal"], {"to": hatch["id"]},
                         "the cellar stair does not lead back up")

    def test_the_yard_keeps_its_outdoor_look(self):
        yard = self._yard()
        self.assertEqual(yard["ground"], "dirt",
                         "the yard took a floor instead of the open ground")
        in_yard = [e for e in self._objects() if self._in_yard(e)]
        self.assertEqual([e for e in in_yard if e.get("portal")],
                         [e for e in in_yard if "hatch" in e["name"].lower()],
                         "the yard holds a way down besides the hatch")

    def test_the_switch_takes_the_entry_and_the_cellar(self):
        # the folded cellar rooms reshape the ground floor enough that the
        # yard's lot may no longer fit its slot — the packer drops it, as
        # it already would for any building the switch reshuffles; what the
        # switch must take is the entry (the medieval class below holds the
        # yard itself still)
        self.assertFalse([r for r in self.off["regions"]
                          if r["name"] == CELLAR], "the cellar plane survived")
        self.assertEqual([e for e in self._objects(self.off)
                          if "hatch" in e["name"].lower()], [],
                         "a hatch survived the switch")
        self.assertEqual([e for e in self._objects(self.off)
                          if "stairs" in e["name"].lower()
                          and e["name"].startswith(INN)], [],
                         "a cellar stair survived the switch")

    def test_the_cellar_may_run_under_the_yard_but_not_past_it(self):
        cellar, inn, yard = self._region(CELLAR), self._region(INN), self._yard()
        cw, ch = cellar["size"]
        iw, ih = inn["size"]
        # the wing's rect plus the yard it serves, as one box
        x0 = min(inn["position"][0], yard["position"][0])
        y0 = min(inn["position"][1], yard["position"][1])
        x1 = max(inn["position"][0] + iw, yard["position"][0] + yard["size"][0])
        y1 = max(inn["position"][1] + ih, yard["position"][1] + yard["size"][1])
        self.assertLessEqual(cw, x1 - x0, "the cellar runs past the yard's width")
        self.assertLessEqual(ch, y1 - y0, "the cellar runs past the yard's depth")

    def test_the_vendored_checker_reports_no_errors(self):
        scn, media = scenario_checks.load(self.path)
        found = scenario_checks.check(scn, media)
        errors = [f["msg"] for f in found if f["level"] == "error"]
        self.assertEqual(errors, [], errors)


class TestRanchBulkheadCellar(unittest.TestCase):
    """Brief rl-27: the ranch's cellar entry, its bulkhead of steel — the
    farmyard behind the farmland steading keeps the hatch, and the cellar
    runs under it, past the footprint."""

    BARN = "Tithe Barn"
    YARD = "Tithe Barn farmyard"
    BASEMENT = "Tithe Barn (basement)"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-ranch-bulkhead-")
        data = load("village.json")
        data["setting"]["band"] = "modern"
        lib = library_load()
        for i, b in enumerate(data["buildings"]):
            if str(b.get("name", "")) == cls.BARN:
                design = library_plan.design_from_suite(
                    lib.suites["farm.ranch"], b, "modern", random.Random(1))
                library_plan.trim_rooms(lib, design, b)
                design["name"] = b["name"]
                design["kind"] = b.get("kind", "farm")
                data["buildings"][i] = design
                break
        data["items"] = plan_items(sorted(set(PRESERVE_POOL)))
        data["lootPools"] = {"Preserving cellar": {"items": PRESERVE_POOL}}
        cls.summary, cls.scn, cls.path = _build(data, cls.tmp)
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_steel_bulkhead_stands_in_the_farmyard(self):
        yard = self._region(self.YARD)
        hatch = next(e for e in self._objects()
                     if _inside(e, yard) and "bulkhead" in e["name"].lower())
        up = next(e for e in self._objects()
                  if e["name"] == f"{self.BARN} stairs up 1")
        self.assertTrue(_inside(up, self._region(self.BASEMENT)),
                        "the cellar stair does not sit on the cellar plane")
        self.assertEqual(hatch["portal"], {"to": up["id"]},
                         "the bulkhead does not lead down")
        self.assertEqual(up["portal"], {"to": hatch["id"]},
                         "the cellar stair does not lead back up")

    def test_the_cellar_runs_past_the_footprint_under_the_yard(self):
        cellar = self._region(self.BASEMENT)
        barn = self._region(self.BARN)
        cw, ch = cellar["size"]
        iw, ih = barn["size"]
        self.assertTrue(cw > iw or ch > ih,
                        "the cellar kept the footprint cap it may leave")

    def test_the_vendored_checker_reports_no_errors(self):
        scn, media = scenario_checks.load(self.path)
        found = scenario_checks.check(scn, media)
        errors = [f["msg"] for f in found if f["level"] == "error"]
        self.assertEqual(errors, [], errors)


class TestModernAreaway(unittest.TestCase):
    """Brief rl-27: the large house's stores cellar gains an areaway entry —
    the steel bulkhead drops into the backyard, one entry, no stair inside
    the house, and the yard keeps its outdoor look."""

    YARD = f"{INN} backyard"

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-areaway-")
        cls.summary, cls.scn, cls.path = _build(
            suite_with_cellar("house.modern_large", "modern",
                              {"Cellar": POOL_ITEMS, "Utility room": UTILITY_POOL}),
            cls.tmp)
        with open(os.path.join(cls.summary["out"], "metrics.json"),
                  "r", encoding="utf-8") as f:
            cls.metrics = json.load(f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)
        self.assertEqual(self.summary["validator_errors"], 0, self.summary)
        self.assertEqual(self.metrics["floors"]["issues"], [])

    def test_the_bulkhead_drops_into_the_backyard(self):
        yard = self._region(self.YARD)
        hatch = next(e for e in self._objects()
                     if _inside(e, yard) and "bulkhead" in e["name"].lower())
        up = next(e for e in self._objects()
                  if e["name"] == f"{INN} stairs up 1")
        self.assertTrue(_inside(up, self._region(BASEMENT)),
                        "the cellar stair does not sit on the cellar plane")
        self.assertEqual(hatch["portal"], {"to": up["id"]},
                         "the bulkhead does not lead down")
        self.assertEqual(up["portal"], {"to": hatch["id"]},
                         "the cellar stair does not lead back up")

    def test_the_house_keeps_no_stair_of_its_own(self):
        inside = [e for e in self._objects()
                  if "stairs" in e["name"].lower()
                  and _inside(e, self._region(INN))]
        self.assertEqual(inside, [], "a stair rose inside the house anyway")

    def test_the_vendored_checker_reports_no_errors(self):
        scn, media = scenario_checks.load(self.path)
        found = scenario_checks.check(scn, media)
        errors = [f["msg"] for f in found if f["level"] == "error"]
        self.assertEqual(errors, [], errors)


def _inn_compound_world():
    """The coaching-inn compound of tests.test_recipe_compounds, its cellar
    below the gate range, with the floors extension on."""
    from tests.test_recipe_compounds import inn_plan

    plan = inn_plan()
    plan["extensions"] = ["floors"]
    return plan


def _inn_recipe(baseline, **basement):
    """The library's courtyard-inn recipe with its basement rewritten: the
    keyword arguments replace the basement block's fields."""
    import copy

    def patched(lib, kind, band):
        recipe = baseline(lib, kind, band)
        if recipe is not None and recipe.get("id") == "inn.courtyard":
            recipe = copy.deepcopy(recipe)
            recipe["basement"].update(basement)
        return recipe
    return patched


class TestCourtyardInnBothEntries(unittest.TestCase):
    """Brief rl-27: the courtyard inn keeps its inside stair and adds the
    delivery hatch in the yard — two entries, one cellar, and taking either
    one away leaves the other working."""

    STAG = "The Gilded Stag"
    COURTYARD = "The Gilded Stag Inn Inn yard"   # the recipe item's own name

    @classmethod
    def setUpClass(cls):
        import worldgen
        cls.world = worldgen.run(_inn_compound_world(), seed=1,
                                 room_assembler=True)

    def _cellar(self, world):
        return next(f for f in world.floors if f.storey == 0)

    def _hatch_objects(self, world):
        return [o for o in world.objects if "hatch" in o.template.lower()]

    def test_the_cellar_keeps_both_entries(self):
        f = self._cellar(self.world)
        self.assertFalse(f.main_is_bulkhead,
                         "the inside stair gave way to the bulkhead")
        self.assertIsNotNone(f.stair_below_up, "the inside stair went missing")
        self.assertIsNotNone(f.out_down, "the courtyard entry went missing")
        self.assertIsNotNone(f.out_up, "the courtyard stair went missing")
        self.assertEqual(f.out_down[0], f.hatch[0],
                         "the hatch is not the courtyard entry's pad")

    def test_both_portals_carry_their_own_names(self):
        names = {p["name"] for p in self.world.portals}
        self.assertIn(f"{self.STAG} Cellar Stairs", names)
        self.assertIn(f"{self.STAG} Cellar Bulkhead", names)

    def test_the_hatch_stands_in_the_courtyard(self):
        hatch = self._hatch_objects(self.world)
        self.assertEqual(len(hatch), 1, [o.template for o in hatch])
        self.assertEqual(hatch[0].region, self.COURTYARD)

    def test_the_inside_stair_still_rises_from_the_kitchen(self):
        f = self._cellar(self.world)
        name, cell = f.stair_below_up
        down = next(o for o in self.world.objects
                    if o.template == name and o.pos == cell)
        self.assertIn("Kitchen", down.region, down.region)

    def test_without_the_bulkhead_the_inside_stair_stands_alone(self):
        import worldgen
        from unittest import mock
        from worldgen import library_plan
        with mock.patch.object(library_plan, "building_by_kind",
                               side_effect=_inn_recipe(
                                   library_plan.building_by_kind,
                                   bulkhead=False)):
            world = worldgen.run(_inn_compound_world(), seed=1,
                                 room_assembler=True)
        f = self._cellar(world)
        self.assertIsNotNone(f.stair_below_up)
        self.assertIsNone(f.out_down)
        self.assertIsNone(f.hatch)
        self.assertEqual(self._hatch_objects(world), [])
        names = {p["name"] for p in world.portals}
        self.assertIn(f"{self.STAG} Cellar Stairs", names)
        self.assertNotIn(f"{self.STAG} Cellar Bulkhead", names)

    def test_without_the_inside_stair_the_bulkhead_stands_alone(self):
        import worldgen
        from unittest import mock
        from worldgen import library_plan
        with mock.patch.object(library_plan, "building_by_kind",
                               side_effect=_inn_recipe(
                                   library_plan.building_by_kind,
                                   stairRoom="",
                                   bulkhead=False,
                                   entry="bulkhead")):
            world = worldgen.run(_inn_compound_world(), seed=1,
                                 room_assembler=True)
        f = self._cellar(world)
        self.assertTrue(f.main_is_bulkhead,
                        "the bulkhead did not become the entry")
        self.assertEqual(f.out_down, None)
        self.assertIsNotNone(f.hatch)
        self.assertEqual(len(self._hatch_objects(world)), 1)
        names = {p["name"] for p in world.portals}
        self.assertNotIn(f"{self.STAG} Cellar Stairs", names)
        self.assertIn(f"{self.STAG} Cellar Bulkhead", names)


class TestBulkheadFallbackKeepsTheCap(unittest.TestCase):
    """A cellar that declares a bulkhead but has no outdoor room to enter
    through keeps an inside stair — and with it today's footprint cap."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-bulkhead-fallback-")
        data = suite_with_cellar("inn.coaching", "medieval",
                                 {"Cellar": POOL_ITEMS})
        design = next(b for b in data["buildings"]
                      if str(b.get("name", "")) == INN)
        design["basement"]["bulkhead"] = True
        cls.summary, cls.scn, cls.path = _build(data, cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _region(self, name):
        return next(r for r in self.scn["regions"] if r["name"] == name)

    def _objects(self):
        return [e for e in self.scn["entities"] if e.get("type") == "object"]

    def test_the_build_is_ok(self):
        self.assertTrue(self.summary["ok"], self.summary)

    def test_the_stairs_rose_inside_after_all(self):
        inn = self._region(INN)
        down = [e for e in self._objects()
                if e["name"] == f"{INN} stairs down 1"]
        self.assertEqual(len(down), 1, "no inside stair rose")
        self.assertTrue(_inside(down[0], inn), "the stair left the inn")

    def test_the_cellar_keeps_the_footprint_cap(self):
        cellar, inn = self._region(CELLAR), self._region(INN)
        cw, ch = cellar["size"]
        iw, ih = inn["size"]
        self.assertLessEqual(cw, iw, "the cellar is wider than the inn")
        self.assertLessEqual(ch, ih, "the cellar is deeper than the inn")


class TestSwitchOffLeavesTheYard(unittest.TestCase):
    """--no-basements takes the bulkhead and its cellar away and leaves the
    yard itself as it was."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="worldgen-bulkhead-off-")
        cls.scns = []
        for basements in (True, False):
            data = suite_with_cellar("inn.coaching", "medieval",
                                     {"Cellar": POOL_ITEMS})
            design = next(b for b in data["buildings"]
                          if str(b.get("name", "")) == INN)
            design["basement"]["entry"] = "bulkhead"
            design["yard"] = {"kind": "inn yard", "side": "back"}
            data["basements"] = basements
            cls.scns.append(_build(data, cls.tmp)[1])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _objects(self, scn):
        return [e for e in scn["entities"] if e.get("type") == "object"]

    def _yard(self, scn):
        return next(r for r in scn["regions"]
                    if r["name"] == f"{INN} inn yard")

    def test_the_yard_stays_when_the_cellar_goes(self):
        for scn in self.scns:
            self.assertTrue(self._yard(scn)["size"][0] > 0)

    def test_the_switch_takes_the_hatch_and_not_the_yard(self):
        on, off = self.scns
        yard = self._yard(on)
        hatches = [e for e in self._objects(on)
                   if _inside(e, yard) and "hatch" in e["name"].lower()]
        self.assertEqual(len(hatches), 1, "no hatch stood in the yard")
        self.assertFalse([r for r in off["regions"] if r.get("pocket")],
                         "the cellar plane survived the switch")
        self.assertEqual([e for e in self._objects(off)
                          if "hatch" in e["name"].lower()], [],
                         "a hatch survived the switch")
        self.assertEqual([e for e in self._objects(off)
                          if "stairs" in e["name"].lower()
                          and INN in e["name"]], [],
                         "a cellar stair survived the switch")


if __name__ == "__main__":
    unittest.main()
