"""Stand-in for RizomUVLink, used only by the tests.

It behaves like a RizomUV that re-unwraps everything: on Save it writes the
loaded mesh back with new UVs (a planar projection of the vertex positions),
in reversed face order and with renumbered vertices, like a real round trip
might. Set CRizomUVLink.drop_face = True to simulate a mesh changed in RizomUV.
"""

STATE = {"loaded": None, "token": 0, "running": False, "commands": []}


def planar_uv(x, y, z, axis=2):
    """Box projection: each face is projected along its main axis, which splits
    the mesh into islands at sharp turns, like a real unwrap."""
    a, b = [(y, z), (x, z), (x, y)][axis]
    return round(a * 0.1 + axis, 6), round(b * 0.1, 6)


def main_axis(points):
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = points[:3]
    ux, uy, uz = bx - ax, by - ay, bz - az
    vx, vy, vz = cx - ax, cy - ay, cz - az
    n = (abs(uy * vz - uz * vy), abs(uz * vx - ux * vz), abs(ux * vy - uy * vx))
    return n.index(max(n))


class CRizomUVLink:
    drop_face = False

    def RunRizomUV(self, exePath=None, **kw):
        STATE["running"] = True
        STATE["commands"].append(("Run", exePath))
        return 12345

    def Connect(self, port):
        STATE["running"] = True

    def RizomUVVersion(self):
        if not STATE["running"]:
            raise ConnectionError("RizomUV is gone")
        return "2027.0.500"

    def GetVersion(self, path):
        return STATE["token"]

    def Load(self, args):
        STATE["commands"].append(("Load", args))
        STATE["loaded"] = args["File"]["Path"]
        STATE["token"] += 1

    def Unfold(self, args):
        STATE["commands"].append(("Unfold", args))
        STATE["token"] += 1

    def Save(self, args):
        STATE["commands"].append(("Save", args))
        _rewrite(STATE["loaded"], args["File"]["Path"], self.drop_face)

    def Quit(self, args):
        STATE["running"] = False
        STATE["commands"].append(("Quit", args))


def _rewrite(src, dst, drop_face):
    pos, faces = [], []
    with open(src) as fh:
        for line in fh:
            if line.startswith("v "):
                pos.append(tuple(float(v) for v in line.split()[1:4]))
            elif line.startswith("f "):
                faces.append([int(tok.split("/")[0]) - 1 for tok in line.split()[1:]])
    if drop_face:
        faces = faces[1:]
    order = list(reversed(range(len(pos))))           # renumber vertices
    new_index = {old: new for new, old in enumerate(order)}
    lines = ["# fake RizomUV"]
    lines += ["v %.6f %.6f %.6f" % pos[old] for old in order]
    vt = []
    out_faces = []
    for face in reversed(faces):                      # reverse face order
        corners = []
        axis = main_axis([pos[v] for v in face])
        for v in face:
            vt.append(planar_uv(*pos[v], axis))
            corners.append(f"{new_index[v] + 1}/{len(vt)}")
        out_faces.append("f " + " ".join(corners))
    lines += ["vt %.6f %.6f 0.000000" % uv for uv in vt]
    lines += out_faces
    with open(dst, "w") as fh:
        fh.write("\n".join(lines) + "\n")
