"""Widens the tight spots of the house: every interior doorway, the stair-top passage upstairs, the cellar stairs
and the pantry beside them. Pure Python, no packages.

    python widen_house.py          apply (always starts again from SourceArt/Original, so it can be re-run)
    python widen_house.py --undo   put the original meshes and manifest back

It edits the house meshes in SourceArt/Meshes (moves the vertices of wall openings, the cellar stairs, the hole in the
kitchen floor and the cellar ceiling) and manifest.json (door frames and doors 1.4x wider, hinges moved, the pantry
wall and two kitchen counters moved). Then rebuild in Unreal: Horror House menu > "Rebuild house + both maps",
then "Rebuild story dressing in L_Story".
"""
import json
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
MESHES = os.path.join(SRC, "Meshes")
ORIG = os.path.join(SRC, "Original")

DOOR_WIDTH = 1.55      # wall opening, m (was 1.1)
FRAME_SX = 1.4         # door frames and doors along their width: clear opening 1.02 -> 1.43 m
FRAME_HALF = 0.51      # half the original clear opening: the door hinge sits this far from the frame's centre
STAIR_WIDEN = 0.55     # cellar stairs get this much wider, to the west (0.87 -> 1.42 m treads)
PANTRY_X = 10.4        # pantry wall moves here from 11.35 (plan metres): the walkway beside the stairs gets wider
COUNTER_SHIFT = -1.0   # the two kitchen counters on that wall move with it

# Interior walls: mesh -> axis the wall runs along in the mesh (0 = X, 2 = Z)
WALLS = {
    "SM_G_Int_Closet": 2, "SM_G_Int_Hall_Bathroom": 0, "SM_G_Int_Living_Bedroom": 0, "SM_G_Int_Living_Hall": 2,
    "SM_G_Int_Maya_Hall": 2, "SM_G_Int_Maya_Kitchen": 0, "SM_G_Int_Pantry": 2, "SM_U_Int_East_Hall": 2,
    "SM_U_Int_West_Hall_A": 2, "SM_U_Int_West_Hall_B": 2,
}
STAIR_PASSAGE = ("SM_U_Int_West_Hall_B", (3.925, 5.225), (3.72, 5.38))  # upstairs, stairs -> hall: open the whole stairwell


# ------------------------------------------------------------------ glb
def read_glb(path):
    b = open(path, "rb").read()
    _, _, length = struct.unpack_from("<III", b, 0)
    off, js, binb = 12, None, None
    while off < length:
        clen, ctype = struct.unpack_from("<II", b, off)
        off += 8
        chunk = b[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            js = json.loads(chunk)
        else:
            binb = bytearray(chunk)
    return js, binb


def write_glb(path, js, binb):
    j = json.dumps(js, separators=(",", ":")).encode("utf-8")
    j += b" " * ((4 - len(j) % 4) % 4)
    binb = bytes(binb) + b"\0" * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(j) + 8 + len(binb)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(j), 0x4E4F534A) + j)
        f.write(struct.pack("<II", len(binb), 0x004E4942) + binb)


def edit_positions(name, fn):
    """fn(x, y, z) -> (x, y, z) for every vertex of the mesh; returns how many vertices moved."""
    js, binb = read_glb(os.path.join(ORIG, "Meshes", name + ".glb"))
    moved, done = 0, set()
    for mesh in js["meshes"]:
        for prim in mesh["primitives"]:
            ai = prim["attributes"]["POSITION"]
            if ai in done:
                continue
            done.add(ai)
            acc = js["accessors"][ai]
            bv = js["bufferViews"][acc["bufferView"]]
            o, st = bv.get("byteOffset", 0) + acc.get("byteOffset", 0), bv.get("byteStride", 12)
            lo, hi = [1e9] * 3, [-1e9] * 3
            for i in range(acc["count"]):
                v = struct.unpack_from("<fff", binb, o + i * st)
                w = fn(*v)
                if any(abs(a - b) > 1e-6 for a, b in zip(v, w)):
                    moved += 1
                    struct.pack_into("<fff", binb, o + i * st, *w)
                lo = [min(a, b) for a, b in zip(lo, w)]
                hi = [max(a, b) for a, b in zip(hi, w)]
            acc["min"], acc["max"] = lo, hi
    write_glb(os.path.join(MESHES, name + ".glb"), js, binb)
    return moved


def remap_axis(ax, mapping, tol=2e-3):
    """Move vertices whose coordinate on axis ax equals an old value to the new value."""
    def fn(x, y, z):
        v = [x, y, z]
        for old, new in mapping.items():
            if abs(v[ax] - old) < tol:
                v[ax] = new
                break
        return tuple(v)
    return fn


def openings(name, ax):
    """Pairs of inner edge coordinates (the wall's doorways) along the wall's axis, and the wall's two ends."""
    js, binb = read_glb(os.path.join(ORIG, "Meshes", name + ".glb"))
    vals = set()
    for mesh in js["meshes"]:
        for prim in mesh["primitives"]:
            acc = js["accessors"][prim["attributes"]["POSITION"]]
            bv = js["bufferViews"][acc["bufferView"]]
            o, st = bv.get("byteOffset", 0) + acc.get("byteOffset", 0), bv.get("byteStride", 12)
            for i in range(acc["count"]):
                vals.add(round(struct.unpack_from("<fff", binb, o + i * st)[ax], 3))
    vals = sorted(vals)
    inner = vals[1:-1]
    assert len(inner) % 2 == 0, (name, inner)
    return [(inner[i], inner[i + 1]) for i in range(0, len(inner), 2)], vals[0], vals[-1]


def widened(pairs, lo, hi):
    out = []
    for a, b in pairs:
        c = (a + b) / 2.0
        na, nb = c - DOOR_WIDTH / 2.0, c + DOOR_WIDTH / 2.0
        if nb > hi - 0.12:
            na, nb = na - (nb - (hi - 0.12)), hi - 0.12
        if na < lo + 0.12:
            na, nb = lo + 0.12, nb + (lo + 0.12 - na)
        out.append(((a, b), (round(na, 4), round(nb, 4))))
    return out


# ------------------------------------------------------------------ apply
def backup():
    os.makedirs(os.path.join(ORIG, "Meshes"), exist_ok=True)
    names = list(WALLS) + ["SM_CellarStairs", "SM_G_Floor_Kitchen", "SM_Cellar"]
    for n in names:
        dst = os.path.join(ORIG, "Meshes", n + ".glb")
        if not os.path.exists(dst):
            shutil.copy2(os.path.join(MESHES, n + ".glb"), dst)
    if not os.path.exists(os.path.join(ORIG, "manifest.json")):
        shutil.copy2(os.path.join(SRC, "manifest.json"), os.path.join(ORIG, "manifest.json"))
    return names


def to_plan(wall, ax, local):
    """Plan (x, y) of a point on the wall's axis. Mesh X is plan x; mesh Z runs against plan y."""
    x, y = wall["loc"][0], wall["loc"][1]
    return (x + local, y) if ax == 0 else (x, y - local)


def apply():
    backup()
    m = json.load(open(os.path.join(ORIG, "manifest.json"), encoding="utf-8"))
    places = m["places"]
    walls = {p["mesh"]: p for p in places if p["mesh"] in WALLS}
    shifts = []  # (old centre plan xy, new centre plan xy, z, axis)
    for name, ax in WALLS.items():
        pairs, lo, hi = openings(name, ax)
        plan = widened(pairs, lo, hi)
        mapping = {}
        for (a, b), (na, nb) in plan:
            if name == STAIR_PASSAGE[0] and (a, b) == STAIR_PASSAGE[1]:
                na, nb = STAIR_PASSAGE[2]
            else:
                w = walls[name]
                shifts.append((to_plan(w, ax, (a + b) / 2.0), to_plan(w, ax, (na + nb) / 2.0), w["loc"][2], ax))
            mapping[a], mapping[b] = na, nb
        n = edit_positions(name, remap_axis(ax, mapping))
        print("{:26s} openings {} -> {}  ({} vertices)".format(
            name, [round(b - a, 2) for a, b in pairs], [round(mapping[b] - mapping[a], 2) for a, b in pairs], n))
    # cellar stairs: the west half of every tread, the west stringer and rail move west
    n = edit_positions("SM_CellarStairs", lambda x, y, z: (x - STAIR_WIDEN, y, z) if x <= -0.245 else (x, y, z))
    print("SM_CellarStairs            treads 0.87 -> {:.2f} m  ({} vertices)".format(0.87 + STAIR_WIDEN, n))
    n = edit_positions("SM_G_Floor_Kitchen", remap_axis(0, {4.6: 4.6 - STAIR_WIDEN}))
    print("SM_G_Floor_Kitchen         stair hole wider  ({} vertices)".format(n))
    n = edit_positions("SM_Cellar", remap_axis(0, {4.55: 4.55 - STAIR_WIDEN}))
    print("SM_Cellar                  stair slot in the ceiling wider  ({} vertices)".format(n))

    # manifest: move the pantry wall first, so its doorway is found where it now stands
    pantry_dx = PANTRY_X - walls["SM_G_Int_Pantry"]["loc"][0]
    for i, s in enumerate(shifts):
        (ox, oy), (nx, ny), z, ax = s
        if abs(ox - walls["SM_G_Int_Pantry"]["loc"][0]) < 0.05 and ax == 2:
            shifts[i] = ((ox, oy), (nx + pantry_dx, ny), z, ax, pantry_dx)
    for p in places:
        if p["mesh"] == "SM_G_Int_Pantry":
            p["loc"][0] = PANTRY_X
        elif p["mesh"] in ("SM_KitchenCounter_1m", "SM_KitchenCounter_60") and p["loc"][0] > 9.5 and p["loc"][1] > 16:
            p["loc"][0] += COUNTER_SHIFT
    frames = [p for p in places if p["mesh"] == "SM_DoorFrame_Interior"]
    doors = [p for p in places if p["mesh"] == "SM_Door_Interior"]
    moved = 0
    for s in shifts:
        (ox, oy), (nx, ny), z, ax = s[:4]
        f = next((f for f in frames if abs(f["loc"][0] - ox) < 0.25 and abs(f["loc"][1] - oy) < 0.25 and abs(f["loc"][2] - z) < 0.5), None)
        if f is None:
            print("  (no frame for opening at", (round(ox, 2), round(oy, 2), z), ")")
            continue
        d = next((d for d in doors if abs(d["loc"][2] - z) < 0.5 and abs(d["loc"][0] - ox) < 0.8 and abs(d["loc"][1] - oy) < 0.8), None)
        f["loc"][0], f["loc"][1] = nx, ny
        f["sx"] = FRAME_SX
        if d:
            i = 0 if ax == 0 else 1  # the wall's direction in plan
            sign = 1.0 if (d["loc"][i] - (ox if i == 0 else oy)) > 0 else -1.0
            d["loc"][0], d["loc"][1] = nx, ny
            d["loc"][i] += sign * FRAME_HALF * FRAME_SX
            d["sx"] = FRAME_SX
        moved += 1
    json.dump(m, open(os.path.join(SRC, "manifest.json"), "w", encoding="utf-8"), indent=1)
    print("manifest: {} doorways widened, pantry wall to x {} m, counters moved".format(moved, PANTRY_X))


def undo():
    for f in os.listdir(os.path.join(ORIG, "Meshes")):
        shutil.copy2(os.path.join(ORIG, "Meshes", f), os.path.join(MESHES, f))
    shutil.copy2(os.path.join(ORIG, "manifest.json"), os.path.join(SRC, "manifest.json"))
    print("Original meshes and manifest restored.")


if __name__ == "__main__":
    undo() if "--undo" in sys.argv else apply()
