"""Map of the communes under the 25 km grid of the training data.

Communes are filled with colours (neighbours differ, greedy
colouring), the grid cells are drawn as borders only. Left: metropolitan
France; right: a zoom (``ZOOM``) where single communes are readable.

    python plot_communes.py      # from pipeline/

Downloads the Etalab commune contours (2025, simplified to 100 m) to
``data/raw/geo/`` once, writes ``data/processed/communes_grid.png``.
"""

import gzip
import json
import time

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from matplotlib.collections import PolyCollection
from matplotlib.patches import Rectangle
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import shape

from common import CELL_SIZE, CRS_L93, GEO_DIR, INTERIM, PROCESSED
from plot_map import INK, cell_squares, frame

URL = ("https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/"
       "2025/geojson/communes-100m.geojson.gz")
COMMUNES = GEO_DIR / "communes-100m-2025.geojson.gz"
PALETTE = ["#e8a33d", "#4fa35e", "#4f86d1", "#d95f78", "#c4b232",
           "#9671cf"]
GRID_EDGE = "#2b2b29"
# Lambert-93 box (x0, y0, x1, y1), m: Provence, 8 x 6 cells.
ZOOM = (800_000, 6_225_000, 1_000_000, 6_375_000)


def download():
    if COMMUNES.exists():
        return
    tmp = COMMUNES.with_suffix(".part")
    for attempt in range(5):
        try:
            r = requests.get(URL, timeout=120)
            r.raise_for_status()
            tmp.write_bytes(r.content)
            tmp.rename(COMMUNES)
            return
        except requests.RequestException as e:
            print(f"download failed ({e}), retry {attempt + 1}/5")
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"could not download {URL}")


def load_communes():
    """Metropolitan communes: shapely geometries in Lambert-93."""
    feats = json.loads(gzip.open(COMMUNES).read().decode("utf-8"))
    feats = [f for f in feats["features"]
             if not f["properties"]["code"].startswith("97")]
    to_l93 = Transformer.from_crs("EPSG:4326", CRS_L93, always_xy=True)

    def project(rings):
        return [np.column_stack(to_l93.transform(*np.asarray(r).T))
                for r in rings]

    geoms = []
    for f in feats:
        g = f["geometry"]
        polys = (g["coordinates"] if g["type"] == "MultiPolygon"
                 else [g["coordinates"]])
        geoms.append(shape({"type": "MultiPolygon",
                            "coordinates": [project(p) for p in polys]}))
    return geoms


def greedy_colours(geoms):
    """Colour index per commune, different from its touching neighbours."""
    tree = STRtree(geoms)
    a, b = tree.query(geoms, predicate="intersects")
    keep = a != b
    nbrs = pd.Series(b[keep]).groupby(a[keep]).agg(list)
    colour = np.full(len(geoms), -1)
    # Most connected first: fewer colours needed.
    order = np.argsort(-np.bincount(a[keep], minlength=len(geoms)))
    for i in order:
        used = {colour[j] for j in nbrs.get(i, [])}
        colour[i] = next(c for c in range(len(PALETTE) + 10)
                         if c not in used)
    return colour


def exterior_rings(geoms, colour):
    rings, faces = [], []
    for g, c in zip(geoms, colour):
        for p in g.geoms:
            rings.append(np.asarray(p.exterior.coords))
            faces.append(PALETTE[c % len(PALETTE)])
    return rings, faces


def draw(ax, rings, faces, cells, lw_commune, lw_cell):
    ax.add_collection(PolyCollection(rings, facecolors=faces,
                                     edgecolor="white",
                                     linewidth=lw_commune))
    ax.add_collection(PolyCollection(cells, facecolor="none",
                                     edgecolor=GRID_EDGE, linewidth=lw_cell))


def main():
    download()
    geoms = load_communes()
    colour = greedy_colours(geoms)
    rings, faces = exterior_rings(geoms, colour)
    grid = pd.read_parquet(INTERIM / "grid.parquet")
    cells = cell_squares(grid)

    # Communes per cell, by the cell containing a point of the commune.
    pts = np.array([g.representative_point().coords[0] for g in geoms])
    ix, iy = (np.floor_divide(pts, CELL_SIZE).astype(int).T)
    per_cell = (pd.DataFrame({"ix": ix, "iy": iy})
                .merge(grid[["ix", "iy", "cell_id"]], on=["ix", "iy"])
                .groupby("cell_id").size())
    n_in = int(per_cell.sum())

    fig, (ax, az) = plt.subplots(1, 2, figsize=(18, 9.5), dpi=200,
                                 gridspec_kw={"width_ratios": [1, 1.1],
                                              "wspace": .04})
    draw(ax, rings, faces, cells, .05, .5)
    frame(ax, cells)
    x0, y0, x1, y1 = ZOOM
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="none",
                           edgecolor="#d9480f", linewidth=1.5, zorder=3))
    ax.set_title(f"{len(geoms):,} communes (Etalab 2025) and the "
                 f"{len(grid)} cells of {CELL_SIZE // 1000} km: median "
                 f"{per_cell.median():.0f} communes per cell (range "
                 f"{per_cell.min()}-{per_cell.max()})",
                 color=INK, fontsize=12, loc="left")

    draw(az, rings, faces, cells, .4, 1.2)
    az.set_xlim(x0, x1)
    az.set_ylim(y0, y1)
    az.set_aspect("equal")
    az.set_xticks([])
    az.set_yticks([])
    for s in az.spines.values():
        s.set_edgecolor("#d9480f")
        s.set_linewidth(1.5)
    az.set_title("Zoom on Provence (Marseille, Etang de Berre)",
                 color=INK, fontsize=12, loc="left")

    out = PROCESSED / "communes_grid.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    print(f"{len(geoms)} communes ({n_in} inside a cell), "
          f"{colour.max() + 1} colours, {len(grid)} cells -> {out}")


if __name__ == "__main__":
    main()
