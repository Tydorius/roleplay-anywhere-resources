"""The library's art as the library-art mod's data."""
import json
import os
import tempfile
import unittest

from worldgen import art_pack

SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "code-mod-loader",
                       "examples", "library-art", "data")


class ArtPack(unittest.TestCase):
    def test_every_row_has_a_name_a_picture_and_its_own_file(self):
        rows = art_pack.objects() + art_pack.items()
        self.assertGreater(len(rows), 1000)
        for row, src in rows:
            self.assertTrue(row["names"], row["file"])
            self.assertTrue(os.path.exists(src), src)
        self.assertEqual(len({r["file"] for r, _ in rows}), len(rows))

    def test_the_shipped_data_is_what_the_library_gives_today(self):
        with tempfile.TemporaryDirectory() as tmp:
            objects, items = art_pack.write(tmp)
            with open(os.path.join(tmp, "index.json"), encoding="utf-8") as f:
                fresh = json.load(f)
        with open(os.path.join(SHIPPED, "index.json"), encoding="utf-8") as f:
            shipped = json.load(f)
        self.assertEqual((len(fresh["objects"]), len(fresh["items"])), (objects, items))
        self.assertEqual(fresh, shipped, "run: python -m worldgen places art --out <library-art/data>")
        for row, src in art_pack.objects() + art_pack.items():
            self.assertEqual(os.path.getsize(os.path.join(SHIPPED, *row["file"].split("/"))),
                             os.path.getsize(src), row["file"])


if __name__ == "__main__":
    unittest.main()
