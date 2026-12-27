"""Which way a fixed room's pieces face once they are placed.

A stored piece's ``back`` means "stands against this wall", so chairs at a
table and pieces out on the floor carry none. ``sides`` works out where each
piece should turn its back, and ``fireside`` seats people in front of a
hearth instead of beside it. Both run when a room is furnished, so stored
rooms, composed rooms and built entries all get them.

Everything here is in the rooms' own frame, where north is LOW y. The world
and the game have north at HIGH y: ``quarter_turns`` is the one place a side
becomes an object's ``rot``, and it swaps north and south.
"""
from . import fixed_rooms
from .fixed_rooms import OPPOSITE, SEAT_ROLES, SIDES
from .layout_room import TURN_SIDES, turned

HEARTHS = ("heat", "hearth")
STEP = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}


def quarter_turns(side):
    """The ``rot`` that points an object's back at this side of its room."""
    world = {"north": "south", "south": "north"}.get(side, side)
    return TURN_SIDES.index(world)


def rot_for(obj, rot, sides):
    """The object's quarter turns: the first of ``sides`` its back can point
    at while covering the same cells as ``rot`` does, else ``rot``'s own
    footprint. An object with no back only turns to fit, except something to
    sleep on: a bedroll is drawn with its head at the top."""
    size = tuple(obj["size"][:2])
    if obj.get("back") or obj.get("forSleep"):
        for side in sides:
            r = quarter_turns(side)
            if turned(size, r) == turned(size, rot):
                return r
    return rot % 2


def _rect(p):
    x, y = p.get("at") or (0, 0)
    w, h = p.get("size") or (1, 1)
    return x, y, w, h


def _toward(a, b):
    """(side of ``a`` that looks at ``b``, sort key: nearest and squarest
    first)."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    gx = max(bx - (ax + aw), ax - (bx + bw))
    gy = max(by - (ay + ah), ay - (by + bh))
    dx = (bx + bw / 2.0) - (ax + aw / 2.0)
    dy = (by + bh / 2.0) - (ay + ah / 2.0)
    vertical = gy > gx if gx != gy else abs(dy) >= abs(dx)
    side = ("south" if dy > 0 else "north") if vertical \
        else ("east" if dx > 0 else "west")
    # edge to edge first (one gap is 0 and the other overlaps), then corners
    return side, (max(gx, 0) + max(gy, 0), min(gx, gy) >= 0,
                  abs(dx) + abs(dy))


def _walls(rect, size, taken):
    """The room edges the piece stands on, the one it has open floor in
    front of first."""
    x, y, w, h = rect
    on = [s for s, hit in (("north", y == 0), ("south", y + h == size[1]),
                           ("east", x + w == size[0]), ("west", x == 0)) if hit]

    def blocked(side):
        cells = fixed_rooms._side_cells_of(x, y, w, h, OPPOSITE[side])
        return sum(1 for c in cells if tuple(c) in taken
                   or not (0 <= c[0] < size[0] and 0 <= c[1] < size[1]))
    return sorted(on, key=lambda s: (blocked(s), SIDES.index(s)))


def sides(room):
    """For every piece of the room, the sides to turn its back to, best
    first. Empty means nothing says which way it goes."""
    pieces = room.get("pieces") or []
    size = room.get("size") or [0, 0]
    rects = [_rect(p) for p in pieces]
    taken = {(cx, cy) for x, y, w, h in rects
             for cx in range(x, x + w) for cy in range(y, y + h)}
    siblings = {}
    for inst in fixed_rooms.instances(room):
        for i in inst["indices"]:
            siblings[i] = [j for j in inst["indices"] if j != i]
    out = []
    for i, p in enumerate(pieces):
        want = []
        role = p.get("role") or ""
        sibs = siblings.get(i) or []
        if p.get("turned") in SIDES or p.get("back") in SIDES:
            want.append(p.get("turned") or p["back"])
            on = _walls(rects[i], size, taken)
            if not p.get("turned") and on and p["back"] not in on \
                    and not room.get("outdoor"):
                want.pop()      # moved off a doorway to another wall
        elif role in SEAT_ROLES:
            at = [_toward(rects[i], rects[j]) for j in sibs
                  if fixed_rooms.seat_facing(pieces[j].get("role"))
                  or pieces[j].get("role") in HEARTHS]
            if at:
                want.append(OPPOSITE[min(at, key=lambda t: t[1])[0]])
        elif fixed_rooms.seat_facing(role) and role not in HEARTHS:
            # a desk or bench turns its working side to whoever sits at it
            at = [_toward(rects[i], rects[j]) for j in sibs
                  if pieces[j].get("role") in SEAT_ROLES]
            at = [t for t in at if t[1][0] == 0]
            if at:
                want.append(OPPOSITE[min(at, key=lambda t: t[1])[0]])
        if not room.get("outdoor"):
            want += _walls(rects[i], size, taken)
        # out on the floor beside a piece that has a wall: the same way round
        want += [pieces[j]["back"] for j in sibs if pieces[j].get("back") in SIDES]
        out.append(list(dict.fromkeys(want)))
    return out


def _reached(free, starts):
    seen = {c for c in starts if c in free}
    stack = list(seen)
    while stack:
        x, y = stack.pop()
        for dx, dy in STEP.values():
            c = (x + dx, y + dy)
            if c in free and c not in seen:
                seen.add(c)
                stack.append(c)
    return seen


def fireside(room, keep=()):
    """The room with the seats of each hearth group moved in front of the
    fire, a clear cell or two away and facing it. A seat stays where it was
    when there is no good spot: on furniture, on a ``keep`` cell (inside a
    door, a stair), or where it would cut off floor people could reach."""
    pieces = room.get("pieces") or []
    if room.get("outdoor") or not any(p.get("role") in HEARTHS for p in pieces):
        return room
    w, h = room.get("size") or (0, 0)
    pieces = [dict(p) for p in pieces]
    keep = {tuple(c) for c in keep}
    floor = {(x, y) for x in range(w) for y in range(h)}

    def cells(p, at=None):
        x, y, pw, ph = _rect(p)
        x, y = at or (x, y)
        return {(cx, cy) for cx in range(x, x + pw) for cy in range(y, y + ph)}

    for inst in fixed_rooms.instances(room):
        fire = next((i for i in inst["indices"]
                     if pieces[i].get("role") in HEARTHS
                     and pieces[i].get("back") in SIDES), None)
        seats = [i for i in inst["indices"]
                 if pieces[i].get("role") in SEAT_ROLES
                 and pieces[i].get("back") not in SIDES
                 and tuple(pieces[i].get("size") or ()) == (1, 1)]
        if fire is None or not seats:
            continue
        back = pieces[fire]["back"]
        fx, fy = STEP[OPPOSITE[back]]
        x, y, pw, ph = _rect(pieces[fire])
        front = {tuple(c) for c in fixed_rooms._side_cells_of(
            x, y, pw, ph, OPPOSITE[back])}
        spots = []
        for away in (2, 3):
            if fy:
                row = y + ph - 1 + away if fy > 0 else y - away
                mid, line = x + (pw - 1) / 2.0, [(c, row) for c in range(x - 1, x + pw + 1)]
                spots += sorted(line, key=lambda c: (abs(c[0] - mid), c))
            else:
                col = x + pw - 1 + away if fx > 0 else x - away
                mid, line = y + (ph - 1) / 2.0, [(col, c) for c in range(y - 1, y + ph + 1)]
                spots += sorted(line, key=lambda c: (abs(c[1] - mid), c))
        for i in seats:
            others = set().union(*(cells(p) for j, p in enumerate(pieces) if j != i))
            before = floor - others - cells(pieces[i])
            starts = keep & before
            for spot in spots:
                if spot not in floor or spot in others or spot in keep:
                    continue
                # the way from the fire to the seat stays open
                between = {(spot[0] - fx * k, spot[1] - fy * k)
                           for k in range(1, 3)} - cells(pieces[fire])
                if between & others and min(
                        abs(spot[0] - x), abs(spot[0] - x - pw + 1)) == 0:
                    continue
                after = floor - others - {spot}
                if starts:
                    now = _reached(after, starts)
                    ok = _reached(before, starts) - {spot} <= now and bool(front & now)
                else:
                    ok = len(_reached(after, sorted(after)[:1])) == len(after)
                if ok:
                    pieces[i]["at"] = list(spot)
                    # its back away from the fire
                    pieces[i]["turned"] = OPPOSITE[back]
                    break
    return dict(room, pieces=pieces)
