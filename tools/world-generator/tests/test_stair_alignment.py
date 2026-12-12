"""bl-04: a stair's two ends stand on one cell. The assembler lays each upper
storey around the stair below, but a corridor band clamped to keep its
rooms' walls, or a gallery flush against the outline's edge, cannot always
hold that cell — the landing then went to the nearest corridor cell, beside
the stair it pairs with (42 of the freeze's builds). ``_align_stair`` moves
the pair to a cell both storeys can take instead. Hand-built assemblies for
the rule, one real layout of the courtyard inn for the case that showed it."""
import types
import unittest

from worldgen import assembler
from worldgen.assembler import _align_stair, _Fallback, _Placed, _Storey
from worldgen.layout_room import RoomLayout
from worldgen.model import Rect


def ground(pieces=(), stair=(3, 3)):
    """An 8x8 ground of one hall (floor x, y 1..6), its stair reserved."""
    hall = _Placed("Hall", {"pieces": [dict(p) for p in pieces]},
                   Rect(0, 0, 8, 8))
    layout = RoomLayout()
    layout.reserved = {stair}
    return types.SimpleNamespace(rooms=[hall], layouts={"Hall": layout},
                                 stair_cell=stair)


def storey(n, cells, down, up=None):
    st = _Storey(n, None, [], [], down, up, {}, [], [])
    st.stair_cells = set(cells)
    return st


ROWS_5_6 = [(x, y) for x in range(1, 7) for y in (5, 6)]


class TestAlignStair(unittest.TestCase):
    def test_the_ground_stair_moves_under_the_storeys_corridor(self):
        asm = ground()
        st = storey(2, ROWS_5_6, down=(3, 5))
        _align_stair(asm, Rect(0, 0, 8, 8), [], st, (3, 3))
        self.assertEqual(st.down, (3, 5))
        self.assertEqual(asm.stair_cell, (3, 5))
        self.assertEqual(asm.layouts["Hall"].reserved, {(3, 5)})

    def test_a_piece_on_the_ground_keeps_the_stair_off_its_cell(self):
        asm = ground(pieces=[{"role": "table", "size": [1, 1], "at": [2, 4]}])
        st = storey(2, ROWS_5_6, down=(3, 5))
        _align_stair(asm, Rect(0, 0, 8, 8), [], st, (3, 3))
        # (3, 5) is under the table: the nearest free cell both can take
        self.assertEqual(st.down, (2, 5))
        self.assertEqual(asm.stair_cell, (2, 5))

    def test_the_storeys_up_stair_is_picked_again_from_its_new_down(self):
        asm = ground()
        st = storey(2, ROWS_5_6, down=(1, 5), up=(4, 5))
        _align_stair(asm, Rect(0, 0, 8, 8), [], st, (3, 3))
        self.assertEqual(st.down, (3, 5))
        self.assertEqual(st.up, assembler._up_stair(set(ROWS_5_6), (3, 5)))
        self.assertGreaterEqual(max(abs(st.up[0] - 3), abs(st.up[1] - 5)), 2)

    def test_a_ground_box_off_the_origin_shifts_the_frame(self):
        asm = ground(stair=(3, 3))
        asm.rooms[0].rect = Rect(2, 1, 8, 8)       # floor x 3..8, y 2..7
        st = storey(2, ROWS_5_6, down=(1, 5))
        _align_stair(asm, Rect(2, 1, 8, 8), [], st, (1, 2))
        self.assertEqual(st.down, (1, 5))
        self.assertEqual(asm.stair_cell, (3, 6))

    def test_a_storey_above_moves_the_up_stair_of_the_storey_below(self):
        below = storey(2, ROWS_5_6, down=(1, 5), up=(4, 5))
        st = storey(3, [(x, 6) for x in range(1, 7)], down=(4, 6))
        _align_stair(ground(), Rect(0, 0, 8, 8), [below], st, (4, 5))
        self.assertEqual(st.down, (4, 6))
        self.assertEqual(below.up, (4, 6))

    def test_the_storey_below_keeps_its_two_stairs_apart(self):
        below = storey(2, ROWS_5_6, down=(1, 5), up=(4, 5))
        st = storey(3, [(1, 6), (2, 6), (3, 6)], down=(3, 6))
        _align_stair(ground(), Rect(0, 0, 8, 8), [below], st, (4, 5))
        # (1, 6) and (2, 6) stand beside the stair down at (1, 5)
        self.assertEqual(st.down, (3, 6))
        self.assertEqual(below.up, (3, 6))

    def test_no_cell_both_storeys_can_take_falls_the_building_back(self):
        st = storey(2, [(9, 9)], down=(9, 9))
        with self.assertRaises(_Fallback):
            _align_stair(ground(), Rect(0, 0, 8, 8), [], st, (3, 3))


class TestTheCourtyardInnsStairsLineUp(unittest.TestCase):
    """The courtyard inn's sleeping wing at poor wealth: its storey's corridor
    is clamped two cells off the ground stair, the case 24 of the freeze's
    builds showed. Every assembled part's storeys now line up."""

    @classmethod
    def setUpClass(cls):
        from worldgen import freeze, library
        lib = library.load()
        plan = freeze.freeze_plan(lib.buildings["inn.courtyard"], "medieval",
                                  "poor", lib=lib)
        cls.world, _trace = freeze.layout(plan, 1)

    def test_every_storey_lands_on_the_stair_below(self):
        seen = 0
        for comp in self.world.compounds:
            for b in comp.parts:
                bl = b.layout
                uppers = getattr(bl, "upper_asm", None) or []
                if not uppers:
                    continue
                seen += 1
                # the storeys' frame starts where the ground's outline does
                ground_rel = (bl.stair_cell[0] - bl.rect.x,
                              bl.stair_cell[1] - bl.rect.y)
                self.assertEqual(uppers[0].down, ground_rel, bl.design.name)
                for lo, hi in zip(uppers, uppers[1:]):
                    self.assertEqual(hi.down, lo.up, bl.design.name)
        self.assertGreaterEqual(seen, 2)


if __name__ == "__main__":
    unittest.main()
