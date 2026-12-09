"""Tests for the 3D box geometry used by the Streamlit app."""
import sys
from collections import defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import plot3d  # noqa: E402


def tri_area(a, b, c):
    ux, uy, uz = (b[n] - a[n] for n in range(3))
    vx, vy, vz = (c[n] - a[n] for n in range(3))
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * (cx * cx + cy * cy + cz * cz) ** 0.5


def vertices(xs, ys, zs):
    return list(zip(xs, ys, zs))


def test_box_triangles_tile_the_six_faces_exactly():
    xs, ys, zs = plot3d.box(0, 2, 0, 3, 5)          # a 2 x 3 x 5 box
    pts = vertices(xs, ys, zs)
    by_face = defaultdict(float)
    for i, j, k in zip(plot3d.TRI_I, plot3d.TRI_J, plot3d.TRI_K):
        tri = [pts[i], pts[j], pts[k]]
        # every triangle must lie flat on one face of the box
        flat = [axis for axis in range(3) if len({p[axis] for p in tri}) == 1]
        assert len(flat) == 1, "triangle is not on a single face"
        axis = flat[0]
        by_face[(axis, tri[0][axis])] += tri_area(*tri)
    expected = {(0, 0): 15, (0, 2): 15, (1, 0): 10, (1, 3): 10, (2, 0): 6, (2, 5): 6}
    assert set(by_face) == set(expected)
    for face, area in expected.items():
        assert by_face[face] == pytest.approx(area)        # no gaps, no overlaps
    assert sum(by_face.values()) == pytest.approx(2 * (6 + 10 + 15))


def test_meshes_one_per_column_and_heights_match_values():
    values = [[1, 2, 3], [4, 5, 6]]                         # 2 rows x 3 cols
    meshes = plot3d.build_meshes(values, "col")
    assert len(meshes) == 3
    for c, mesh in enumerate(meshes):
        assert len(mesh["x"]) == 16 and len(mesh["i"]) == 24   # 2 bars: 16 vertices, 24 triangles
        for r in range(2):
            tops = [z for z, cell in zip(mesh["z"], mesh["cell"]) if cell == (r, c) and z > 0]
            assert tops and set(tops) == {values[r][c]}


def test_meshes_one_per_row_and_indices_in_range():
    values = [[1, 2], [3, 4], [5, 6]]
    meshes = plot3d.build_meshes(values, "row")
    assert len(meshes) == 3
    for mesh in meshes:
        n = len(mesh["x"])
        assert len(mesh["y"]) == len(mesh["z"]) == len(mesh["cell"]) == n
        assert max(mesh["i"] + mesh["j"] + mesh["k"]) < n


def test_bars_stay_inside_their_cells_and_do_not_touch():
    meshes = plot3d.build_meshes([[7, 8], [9, 10]], "col", gap=0.2)
    for mesh in meshes:
        for x, y, (r, c) in zip(mesh["x"], mesh["y"], mesh["cell"]):
            assert c < x < c + 1 and r < y < r + 1


def test_full_size_grid():
    values = [[float(r * 5 + c + 1) for c in range(5)] for r in range(7)]   # 7 states x 5 categories
    meshes = plot3d.build_meshes(values, "col")
    assert sum(len(m["x"]) for m in meshes) == 7 * 5 * 8


def test_invalid_color_by():
    with pytest.raises(ValueError):
        plot3d.build_meshes([[1]], "diagonal")
