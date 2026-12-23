"""Makes SourceArt/Meshes/SM_Key.glb: an old brass key lying flat, with a paper tag on a string. Pure Python.

    python make_key.py      then Horror House menu > "Rebuild story dressing in L_Story" (it imports the key)
"""
import json
import math
import os
import struct

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Meshes", "SM_Key.glb")
CM = 0.01  # glTF is in metres: X along the key, Y up, Z across


class Part:
    def __init__(self):
        self.p, self.n, self.i = [], [], []

    def quad(self, pts, normals):
        """Two triangles, wound so the face looks along its normals (counter-clockwise = front in glTF)."""
        a, b, c = pts[0], pts[1], pts[2]
        u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
        cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if sum(cross[k] * sum(n[k] for n in normals) for k in range(3)) < 0:
            pts, normals = pts[::-1], normals[::-1]
        o = len(self.p)
        self.p += [tuple(c * CM for c in p) for p in pts]
        self.n += [tuple(n) for n in normals]
        self.i += [o, o + 1, o + 2, o, o + 2, o + 3]

    def box(self, lo, hi):
        for ax in range(3):
            b, c = (ax + 1) % 3, (ax + 2) % 3
            for side, val in ((-1.0, lo[ax]), (1.0, hi[ax])):
                pts = []
                for s, t in ((lo[b], lo[c]), (hi[b], lo[c]), (hi[b], hi[c]), (lo[b], hi[c])):
                    p = [0.0] * 3
                    p[ax], p[b], p[c] = val, s, t
                    pts.append(tuple(p))
                n = [0.0] * 3
                n[ax] = side
                self.quad(pts, [n] * 4)

    def rod(self, x0, x1, y, r, seg=16):
        """Cylinder along X, with end caps."""
        for k in range(seg):
            a, b = 2 * math.pi * k / seg, 2 * math.pi * (k + 1) / seg
            na, nb = (0, math.cos(a), math.sin(a)), (0, math.cos(b), math.sin(b))
            pa, pb = (y + r * na[1], r * na[2]), (y + r * nb[1], r * nb[2])
            self.quad([(x0, *pa), (x1, *pa), (x1, *pb), (x0, *pb)], [na, na, nb, nb])
            for x, s in ((x0, -1.0), (x1, 1.0)):
                self.quad([(x, y, 0), (x, *pa), (x, *pb), (x, y, 0)], [(s, 0, 0)] * 4)

    def ring(self, cx, cy, cz, big, tube, seg=32, sides=12, squash=1.0):
        """Torus lying flat; squash < 1 makes it an oval."""
        def at(u, v):
            cu, su, cv, sv = math.cos(u), math.sin(u), math.cos(v), math.sin(v)
            return ((cx + (big + tube * cv) * cu, cy + tube * sv, cz + (big * squash + tube * cv) * su),
                    (cv * cu, sv, cv * su))
        for i in range(seg):
            for j in range(sides):
                u0, u1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
                v0, v1 = 2 * math.pi * j / sides, 2 * math.pi * (j + 1) / sides
                c = [at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)]
                self.quad([q[0] for q in c], [q[1] for q in c])


def build():
    y = 0.45                                   # half the thickest part: it rests on the table
    brass, paper = Part(), Part()
    brass.ring(-2.4, y, 0, 2.1, 0.42, squash=1.15)         # handle
    brass.rod(-0.35, 9.6, y, 0.42)                         # shaft
    brass.rod(-0.1, 0.45, y, 0.45)                         # collars
    brass.rod(1.0, 1.35, y, 0.45)
    brass.box((6.3, y - 0.22, 0.2), (7.1, y + 0.22, 2.1))   # teeth
    brass.box((7.6, y - 0.22, 0.2), (8.2, y + 0.22, 1.5))
    brass.box((8.6, y - 0.22, 0.2), (9.4, y + 0.22, 2.3))
    paper.ring(-5.3, 0.25, 0.6, 1.05, 0.08, seg=20, sides=6, squash=0.35)   # string
    paper.box((-10.6, 0.02, -0.9), (-6.2, 0.1, 1.9))                       # tag
    return [("M_Brass", brass), ("M_KeyTag", paper)]


def write(parts):
    blob, views, accs, prims = b"", [], [], []

    def add(data, target, ctype, count, kind, bounds=None):
        nonlocal blob
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob += data + b"\0" * (-len(data) % 4)
        a = {"bufferView": len(views) - 1, "componentType": ctype, "count": count, "type": kind}
        if bounds:
            a["min"], a["max"] = bounds
        accs.append(a)
        return len(accs) - 1

    for m, (_, g) in enumerate(parts):
        lo, hi = [min(p[k] for p in g.p) for k in range(3)], [max(p[k] for p in g.p) for k in range(3)]
        pos = add(b"".join(struct.pack("<fff", *p) for p in g.p), 34962, 5126, len(g.p), "VEC3", (lo, hi))
        nrm = add(b"".join(struct.pack("<fff", *n) for n in g.n), 34962, 5126, len(g.n), "VEC3")
        uv = add(b"".join(struct.pack("<ff", p[0] * 10, p[2] * 10) for p in g.p), 34962, 5126, len(g.p), "VEC2")
        idx = add(struct.pack("<%dH" % len(g.i), *g.i), 34963, 5123, len(g.i), "SCALAR")
        prims.append({"attributes": {"POSITION": pos, "NORMAL": nrm, "TEXCOORD_0": uv}, "indices": idx, "material": m})
    js = {"asset": {"version": "2.0", "generator": "make_key.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
          "nodes": [{"mesh": 0, "name": "SM_Key"}], "meshes": [{"name": "SM_Key", "primitives": prims}],
          "materials": [{"name": n, "doubleSided": True} for n, _ in parts],
          "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    j = json.dumps(js, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(OUT, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)))
        f.write(struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print("SM_Key.glb: {} triangles, {} bytes".format(sum(len(g.i) for _, g in parts) // 3, 28 + len(j) + len(blob)))


if __name__ == "__main__":
    write(build())
