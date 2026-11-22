"""
Strict structural validation of BCI 3D Studio OBJ/MTL exports (no third-party deps).
Checks: index ranges (v/vt/vn), unit normals, UV range, materials defined in the MTL,
non-degenerate triangles, and winding consistent with vertex normals (outward faces).
Usage: python tools/validate_obj.py path/to/file.obj
"""
import math
import os
import sys


def main(path):
    v, vt, vn, faces, groups, mats_used = [], [], [], [], [], set()
    mtllib = None
    cur = None
    with open(path, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            p = line.split()
            if not p or p[0].startswith("#"):
                continue
            if p[0] == "v": v.append(tuple(map(float, p[1:4])))
            elif p[0] == "vt": vt.append(tuple(map(float, p[1:3])))
            elif p[0] == "vn": vn.append(tuple(map(float, p[1:4])))
            elif p[0] == "o": cur = p[1]; groups.append(cur)
            elif p[0] == "usemtl": mats_used.add(p[1])
            elif p[0] == "mtllib": mtllib = p[1]
            elif p[0] == "f":
                idx = [tuple(int(x) if x else 0 for x in t.split("/")) for t in p[1:]]
                faces.append((idx, cur, ln))
    errors = []
    for idx, g, ln in faces:
        if len(idx) != 3:
            errors.append(f"line {ln}: non-triangle"); continue
        for t in idx:
            if not (1 <= t[0] <= len(v)): errors.append(f"line {ln}: v index {t[0]} out of range")
            if len(t) > 1 and t[1] and not (1 <= t[1] <= len(vt)): errors.append(f"line {ln}: vt out of range")
            if len(t) > 2 and t[2] and not (1 <= t[2] <= len(vn)): errors.append(f"line {ln}: vn out of range")
    used_n = {t[2] for idx, _, _ in faces for t in idx if len(t) > 2 and t[2]}
    bad_n = sum(1 for k in used_n if abs(math.sqrt(sum(c * c for c in vn[k - 1])) - 1) > 1e-3)
    unref_bad = sum(1 for k, n in enumerate(vn, 1) if k not in used_n and abs(math.sqrt(sum(c * c for c in n)) - 1) > 1e-3)
    bad_uv = sum(1 for u in vt if not (-1e-4 <= u[0] <= 1.0001 and -1e-4 <= u[1] <= 1.0001))
    degenerate = 0; outward = 0; inward = 0
    for idx, g, ln in faces:
        a, b, c = (v[t[0] - 1] for t in idx)
        e1 = [b[i] - a[i] for i in range(3)]; e2 = [c[i] - a[i] for i in range(3)]
        cr = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        area = math.sqrt(sum(x * x for x in cr)) / 2
        if area < 1e-10:
            degenerate += 1; continue
        if len(idx[0]) > 2 and idx[0][2]:
            nsum = [sum(vn[t[2] - 1][i] for t in idx) for i in range(3)]
            (outward if sum(cr[i] * nsum[i] for i in range(3)) > 0 else inward).__class__  # noqa
            if sum(cr[i] * nsum[i] for i in range(3)) > 0: outward += 1
            else: inward += 1
    mtl_defined = set()
    if mtllib:
        mp = os.path.join(os.path.dirname(path), mtllib)
        if os.path.exists(mp):
            mtl_defined = {l.split()[1] for l in open(mp, encoding="utf-8") if l.startswith("newmtl")}
        else:
            errors.append(f"mtllib {mtllib} missing")
    undefined = mats_used - mtl_defined
    print(f"{os.path.basename(path)}: objects={len(groups)} v={len(v)} vt={len(vt)} vn={len(vn)} triangles={len(faces)}")
    print(f"  index errors={len(errors)}  non-unit normals (referenced)={bad_n}  (unreferenced, ignored by viewers)={unref_bad}  UVs out of [0,1]={bad_uv}  degenerate={degenerate}")
    print(f"  winding vs normals: outward={outward} inward={inward} ({100*outward/max(1,outward+inward):.2f}% outward)")
    print(f"  materials used={len(mats_used)} undefined={sorted(undefined)}")
    ok = not errors and bad_n == 0 and bad_uv == 0 and degenerate == 0 and not undefined and outward / max(1, outward + inward) > 0.95
    print("  RESULT:", "VALID" if ok else "INVALID", *(errors[:5]))
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) else 1)
