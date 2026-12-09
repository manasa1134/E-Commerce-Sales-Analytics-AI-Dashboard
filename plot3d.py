"""Geometry for the Streamlit 3D bar chart (pure Python: no plotly or streamlit needed).

Plotly has no 3D bar trace, so each bar is drawn as a box made of 12 triangles
(a `Mesh3d`). All boxes of one colour group are merged into a single mesh, which
keeps the figure light: 35 bars become 5 traces, not 35.
"""
from __future__ import annotations

from typing import Any, Sequence

# Triangle indices for a box whose 8 vertices are ordered as in `box()` below
# (the layout used in the Plotly documentation's Mesh3d cube example).
TRI_I = [7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2]
TRI_J = [3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3]
TRI_K = [0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6]


def box(x0: float, x1: float, y0: float, y1: float, height: float) -> tuple[list[float], list[float], list[float]]:
    """The 8 corners of a bar standing on z=0."""
    xs = [x0, x0, x1, x1, x0, x0, x1, x1]
    ys = [y0, y1, y1, y0, y0, y1, y1, y0]
    zs = [0, 0, 0, 0, height, height, height, height]
    return xs, ys, zs


def build_meshes(values: Sequence[Sequence[float]], color_by: str = "col", gap: float = 0.18) -> list[dict[str, Any]]:
    """Merge the bars of a rows x cols grid into one mesh per colour group.

    values[r][c] is the bar height. Bars sit in unit cells: x is the column, y the row.
    `color_by` is "col" (one group per column) or "row" (one group per row).
    Each returned dict has x, y, z, i, j, k (Plotly Mesh3d arrays), `group` (the
    row/column index) and `cell`, the (row, col) of every vertex, for hover text.
    """
    if color_by not in ("col", "row"):
        raise ValueError("color_by must be 'col' or 'row'")
    rows = len(values)
    cols = len(values[0]) if rows else 0
    groups = cols if color_by == "col" else rows
    meshes = [
        {"group": g, "x": [], "y": [], "z": [], "i": [], "j": [], "k": [], "cell": []}
        for g in range(groups)
    ]
    for r in range(rows):
        for c in range(cols):
            mesh = meshes[c if color_by == "col" else r]
            xs, ys, zs = box(c + gap, c + 1 - gap, r + gap, r + 1 - gap, float(values[r][c]))
            offset = len(mesh["x"])
            mesh["x"] += xs
            mesh["y"] += ys
            mesh["z"] += zs
            mesh["i"] += [offset + n for n in TRI_I]
            mesh["j"] += [offset + n for n in TRI_J]
            mesh["k"] += [offset + n for n in TRI_K]
            mesh["cell"] += [(r, c)] * 8
    return meshes
