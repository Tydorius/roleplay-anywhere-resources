"""cellar-stairs: a cellar's stairs line up with the ground, the way bl-04
lined up the storeys' stairs.

The cellar is its own floor plane far east of the play area, so where it
lies under the building was never recorded: the floors extension only
preferred the cellar cell under the ground stair, and the frozen entry's
``basement.at`` was the part's offset whatever the plane did. Now the
extension places the plane under its part (``FloorOut.under``, the ground
cell over the plane's top-left cell), shifting it — and, failing that,
moving the ground stair — until the cellar stair stands right under the
ground stair; a bulkhead lands right under its hatch when the hatch stands
over the plane, and on the cellar floor nearest the cell under it when it
stands past it. The freeze records the place as ``basement.at`` beside the
new ``basement.part``, the stamp reads it back, and ``check_built`` holds
every entry to it.

The stair links are checked from the world's own portals: every stair and
hatch is the end of exactly one portal, a down stair leads to a level below,
an up stair to a level above, and a cellar's up stairs to the ground —
report 015's "orphan" Landing stair in the inn's sleeping wing among them."""
import unittest

from worldgen import freeze, library, stamp

from tests.test_basements import PRESERVE_POOL, suite_with_cellar


def _levels(world):
    """{region name prefix: level} for every floor plane (the cellar -1)."""
    return {f.region_name: (f.storey - 1 if f.storey else -1)
            for f in world.floors}


def stair_links(world):
    """[problem] for the world's stair and hatch objects, read from the
    emitted portals: each is the end of one portal, a down stair (or a
    hatch) leads to a lower level, an up stair to a higher one, and a
    cellar's up stairs to the ground."""
    levels = _levels(world)
    counts, info = {}, {}
    for o in world.objects:
        counts[o.template] = counts.get(o.template, 0) + 1
        name = f"{o.template} {counts[o.template]}"
        lv = next((v for k, v in levels.items()
                   if o.region == k or o.region.startswith(k + " ")), 0)
        info[name] = (o.template.lower(), o.region, lv)
    ends = {}
    for p in world.portals:
        a, b = p["from"]["object"], p["to"]["object"]
        ends.setdefault(a, []).append(b)
        ends.setdefault(b, []).append(a)
    bad = []
    for name, (t, region, lv) in info.items():
        if t.endswith("stairs down") or "hatch" in t:
            kind = "down"
        elif t.endswith("stairs up"):
            kind = "up"
        else:
            continue
        other = ends.get(name, [])
        if len(other) != 1:
            bad.append(f"{name} in {region}: {len(other)} portal ends")
            continue
        olv = info[other[0]][2]
        if kind == "down" and not olv < lv:
            bad.append(f"{name} in {region} goes down to level {olv}")
        if kind == "up" and not olv > lv:
            bad.append(f"{name} in {region} goes up to level {olv}")
        if kind == "up" and lv == -1 and olv != 0:
            bad.append(f"{name} in {region} leads to level {olv}, not the ground")
    return bad


def cellar_alignment(world):
    """[problem] for every cellar's stairs against the ground, by its
    ``under``: the inside stair right under its ground stair; a bulkhead
    right under its hatch when the hatch stands over the plane, else on a
    cellar floor."""
    bad = []
    for f in world.floors:
        if f.storey != 0:
            continue
        ux, uy = f.under

        def plane(cell):
            return (cell[0] - ux, cell[1] - uy)

        def own(cell):
            return (cell[0] - f.rect.x, cell[1] - f.rect.y)

        floors = [r.rect.interior() for r in f.layout.rooms]
        pairs = [("stair" if not f.main_is_bulkhead else "bulkhead",
                  f.stair_below_up[1], f.stair_down[1])]
        if f.out_down is not None:
            pairs.append(("bulkhead", f.out_down[1], f.out_up[1]))
        for kind, ground, cell in pairs:
            under, at = plane(ground), own(cell)
            over = 0 <= under[0] < f.rect.w and 0 <= under[1] < f.rect.h
            if (kind == "stair" or over) and under != at:
                bad.append(f"{f.building}: {kind} at {at}, not under its "
                           f"ground cell ({under})")
            if not any(r.contains_cell(cell) for r in floors):
                bad.append(f"{f.building}: {kind} lands on no cellar floor")
    return bad


class TestInnCellars(unittest.TestCase):
    """The courtyard inn's cellar — the kitchen stair plus the courtyard's
    delivery hatch — at the tiers report 015 flagged, in both its bands."""

    CONFIGS = [("medieval", "poor"), ("medieval", "wealthy"),
               ("industrial", "wealthy"), ("industrial", "elite")]

    @classmethod
    def setUpClass(cls):
        lib = library.load()
        rd = lib.buildings["inn.courtyard"]
        cls.worlds = {}
        for band, wealth in cls.CONFIGS:
            plan = freeze.freeze_plan(rd, band, wealth, lib=lib)
            cls.worlds[(band, wealth)] = freeze.layout(plan, 1)[0]

    def cellar(self, world):
        return next(f for f in world.floors if f.storey == 0)

    def test_every_stair_leads_where_it_says(self):
        for key, world in self.worlds.items():
            with self.subTest(config=key):
                self.assertEqual(stair_links(world), [])

    def test_the_sleeping_wing_has_no_stair_down(self):
        # report 015: "the sleeping.inn ground-floor Landing has a v
        # although that wing has no cellar" — its one ground stair goes up
        for key, world in self.worlds.items():
            with self.subTest(config=key):
                ground = [o.template for o in world.objects
                          if o.region.startswith("sleeping.inn")
                          and not o.region.startswith("sleeping.inn (")
                          and "stairs" in o.template]
                self.assertEqual(ground, ["sleeping.inn stairs up"])

    def test_the_kitchen_stair_and_the_hatch_are_two_portals(self):
        # the two cellar up stairs against one kitchen down stair are the
        # inside stair and the delivery hatch's — intentional, each its own
        # portal pair
        for key, world in self.worlds.items():
            with self.subTest(config=key):
                f = self.cellar(world)
                self.assertFalse(f.main_is_bulkhead)
                self.assertIsNotNone(f.out_down)
                names = [p["name"] for p in world.portals
                         if p["name"].startswith("inn.courtyard gate")]
                self.assertEqual(sorted(names),
                                 ["inn.courtyard gate Cellar Bulkhead",
                                  "inn.courtyard gate Cellar Stairs"])

    def test_the_cellar_stairs_stand_under_the_ground(self):
        for key, world in self.worlds.items():
            with self.subTest(config=key):
                self.assertEqual(cellar_alignment(world), [])

    def test_the_plane_lies_under_its_part(self):
        for key, world in self.worlds.items():
            with self.subTest(config=key):
                f = self.cellar(world)
                part = next(b.layout.rect for b in world.buildings
                            if b.layout.design.name == f.building)
                ux, uy = f.under
                self.assertTrue(part.x <= ux and ux + f.rect.w <= part.x + part.w
                                and part.y <= uy and uy + f.rect.h <= part.y + part.h,
                                f"{key}: plane {f.rect.w}x{f.rect.h} under "
                                f"{f.under} reaches past {part}")

    def test_the_wealthy_cellar_shifts_under_its_kitchen_stair(self):
        # the wealthy cellar is one 10x8 room under a 29-wide gate: at the
        # part's own offset its kitchen stair stood past the plane
        world = self.worlds[("medieval", "wealthy")]
        f = self.cellar(world)
        part = next(b.layout.rect for b in world.buildings
                    if b.layout.design.name == f.building)
        self.assertEqual(f.rect.w, 10)
        self.assertGreater(f.under[0], part.x)


class TestFarmBulkheadAlignment(unittest.TestCase):
    """A bulkhead-only cellar (the mixed farm's preserving cellar) lies
    under the lot — the farmhouse and its yard — and its stair lands right
    under the hatch."""

    @classmethod
    def setUpClass(cls):
        import worldgen
        data = suite_with_cellar("farm.mixed", "industrial",
                                 {"Preserving cellar": PRESERVE_POOL})
        cls.world = worldgen.run(data, seed=1, extensions=("floors",))

    def test_the_stair_lands_under_the_hatch(self):
        f = next(f for f in self.world.floors if f.storey == 0)
        self.assertTrue(f.main_is_bulkhead)
        self.assertEqual(cellar_alignment(self.world), [])
        self.assertEqual(stair_links(self.world), [])


class TestFreezeRecordsThePlace(unittest.TestCase):
    """The entry's basement names its part and places its plane where the
    extension placed it."""

    @classmethod
    def setUpClass(cls):
        cls.result = freeze.gate("inn.courtyard", "medieval", "wealthy", 1)

    def test_part_and_at(self):
        e = self.result["entry"]
        self.assertIsNotNone(e, self.result["entry_blocked"])
        base = e["basement"]
        self.assertEqual(base["part"], "inn.courtyard gate")
        ground, cell, at = base["stairs"]["ground"], base["stairs"]["cellar"], base["at"]
        self.assertEqual([ground[0] - at[0], ground[1] - at[1]], cell)
        gate = next(w for w in e["wings"] if w["part"] == base["part"])
        gx, gy, gw, gh = gate["rect"]
        self.assertTrue(gx <= at[0] and at[0] + base["footprint"][0] <= gx + gw)


class TestStampReadsThePlace(unittest.TestCase):
    """The stamp carries ``at`` back as the plane's place in world cells
    (the ground cell over its top-left cell), finds the cellar's part by
    ``part``, and the stamped build freezes back to the same entry."""

    def test_under_is_the_origin_plus_at(self):
        from unittest import mock
        from tests.test_stamp import fixture, stamp_gate
        want = fixture("inn.courtyard.medieval.wealthy.village.1")
        seen = []
        real = stamp.cellar

        def spy(*a, **k):
            make, cells = real(*a, **k)
            seen.append(cells)
            return make, cells
        with mock.patch.object(stamp, "cellar", spy):
            r = stamp_gate(want)
        self.assertTrue(seen)
        base = want["basement"]
        for cells in seen:
            # both in world cells, from one origin: their difference is the
            # entry's own
            self.assertEqual(
                [cells["under"][0] - cells["ground"][0],
                 cells["under"][1] - cells["ground"][1]],
                [base["at"][0] - base["stairs"]["ground"][0],
                 base["at"][1] - base["stairs"]["ground"][1]])
        self.assertEqual(r["entry"], want)

    def test_cellar_part(self):
        entry = {"entrance": {"part": "gate"}, "basement": {"part": "back"}}
        self.assertEqual(stamp.cellar_part(entry), "back")
        older = {"entrance": {"part": "gate"}, "basement": {}}
        self.assertEqual(stamp.cellar_part(older), "gate")


if __name__ == "__main__":
    unittest.main()
