"""Every object has a real height: the library's own, the one a plan gives, or
a guess from the name. The game casts shadows by it and draws anything under
0.15 m flat on the floor."""
import copy
import unittest

from worldgen import heights, library, library_rooms, phases
from worldgen.model import ObjectTemplate


def _template(name, **extras):
    return ObjectTemplate(name=name, size=(1, 1), walkability=0.0, description="",
                          physicalDescription="", tags=[], extras=extras)


class TestLibraryHeights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = library.load()

    def errors(self, oid, **change):
        lib = copy.copy(self.lib)
        lib.objects = dict(lib.objects)
        obj = dict(lib.objects[oid], **change)
        out = []
        library._check_object(lib, obj, obj["sources"], out.append, out.append)
        return [e for e in out if " m" in e or "heightM" in e]

    def test_only_what_lies_flat_is_flat(self):
        flat = {i for i, o in self.lib.objects.items() if o["heightM"] < library.FLAT_M}
        self.assertEqual({i.split(".")[0] for i in flat}, {"rug", "religious", "hatch"})

    def test_the_check_wants_a_real_height(self):
        self.assertEqual(self.errors("table.plank"), [])
        for bad in (None, 0, "0.8", True, 200):
            self.assertTrue(self.errors("table.plank", heightM=bad), bad)
        self.assertTrue(self.errors("table.plank", heightM=0.05))
        self.assertTrue(self.errors("rug.mat", heightM=1))

    def test_a_placed_object_keeps_it(self):
        reg = library_rooms.Templates(self.lib)
        t = reg.get(self.lib.objects["bookcase.standard"], "medieval", "modest", "kept")
        self.assertEqual(t["heightM"], 2)
        out = library_rooms.object_templates(reg)[t["name"]]
        self.assertEqual(out.extras["heightM"], 2)


class TestOtherTemplates(unittest.TestCase):
    def test_a_guess_goes_by_the_last_known_word(self):
        for name, tall in (("Old oak tree", 6), ("Tree stump", 0.45), ("Pine trees", 6),
                           ("Woven rug", 0.02), ("Kitchen table", 0.75),
                           ("Strange obelisk", heights.DEFAULT)):
            self.assertEqual(heights.guess(_template(name)), tall, name)

    def test_a_plan_with_a_bad_height_loses_it(self):
        for given, kept in ((2.5, 2.5), ("tall", None), (True, None), (0, None), (900, None)):
            log = []
            d = {"templates": [{"name": "Oak", "size": [1, 1], "heightM": given}]}
            phases.sanitize_p2(d, log)
            self.assertEqual(d["templates"][0].get("heightM"), kept, given)
