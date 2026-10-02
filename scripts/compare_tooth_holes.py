"""对比导出牙齿网格的内部破洞边界环数（打洞量化）。

边界环 = 只被 1 个面使用的边组成的连通圈。切牙的正常边界是
牙缘切割线（大圈）；内部破洞表现为额外的小圈。按周长分类：
小圈（< 50 边）计为破洞候选。

运行: python scripts/compare_tooth_holes.py output/_smoke_split output/_smoke_fill_0EJBIPTC
"""
import os
import sys
import glob

import numpy as np
import trimesh


def boundary_loops(path):
    m = trimesh.load(path, process=False)
    m.merge_vertices()
    edges = m.edges_sorted
    uniq, cnt = np.unique(edges, axis=0, return_counts=True)
    b = uniq[cnt == 1]
    if len(b) == 0:
        return 0, 0
    # 边 -> 邻接
    from collections import defaultdict
    adj = defaultdict(list)
    for u, v in b:
        adj[u].append(v)
        adj[v].append(u)
    seen = set()
    loops = []
    for start in adj:
        if start in seen:
            continue
        # 走环
        stack = [start]
        comp = []
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            comp.append(x)
            stack.extend(adj[x])
        loops.append(len(comp))
    n_hole = sum(1 for L in loops if L < 50)
    return len(loops), n_hole


def scan(d):
    rows = []
    for p in sorted(glob.glob(os.path.join(d, "tooth_*.stl"))):
        name = os.path.basename(p).replace("tooth_", "").replace(".stl", "")
        n_loops, n_hole = boundary_loops(p)
        rows.append((name, n_loops, n_hole))
    return rows


def main():
    a, b = sys.argv[1], sys.argv[2]
    ra, rb = scan(a), scan(b)
    da = {r[0]: r for r in ra}
    db = {r[0]: r for r in rb}
    print(f"{'FDI':>4} {'旧环/洞':>10} {'新环/洞':>10}")
    ta = tb = 0
    for k in sorted(set(da) | set(db), key=lambda x: int(x)):
        la, ha = da.get(k, (k, 0, 0))[1:3]
        lb, hb = db.get(k, (k, 0, 0))[1:3]
        ta += ha
        tb += hb
        print(f"{k:>4}   {la:3d}/{ha:3d}      {lb:3d}/{hb:3d}")
    print(f"\n破洞环合计: 旧 {ta} -> 新 {tb}")


if __name__ == "__main__":
    main()
