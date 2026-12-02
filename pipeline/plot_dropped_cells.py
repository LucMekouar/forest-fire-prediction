"""Map of the 25 km squares left out of the grid and the land they hold.

A square is a cell when it holds a SIM2 point, a French commune centroid
and at least MIN_BURNABLE km² of burnable French land (build_grid.py).
Left: France, the cells, the squares holding French burnable land that are
not cells, and the French border (commune contours). Right: one inset per
square dropped for too little burnable land, and per square with enough
burnable land but no commune centroid, showing the Corine land the grid
ignores there (farmland / natural vegetation) next to the burnable land of
the neighbouring cells, and the commune centroids of the fires lost.

    python plot_dropped_cells.py      # from pipeline/, after build_grid.py

Writes ``data/processed/dropped_cells.png``.
"""

import json

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import PolyCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin

from build_fires import load_bdiff, load_centroids
from build_grid import MIN_BURNABLE, burnable_km2, candidates
from build_landcover import (BURNABLE, CODES, LAND, RES, area_counts,
                             in_codes, load_raster)
from common import (CELL_SIZE, CRS_L93, FIRST_YEAR, GEO_DIR, INTERIM,
                    LAST_YEAR, PROCESSED, cell_index)
from plot_communes import download, load_communes
from plot_map import CELL_EDGE, CELL_FILL, INK, cell_squares

# Reference categorical palette, slots 2 and 3 (validated all-pairs).
FARM_C, NATURAL_C = "#eb6834", "#1baf7a"
KEPT_BURN_C = "#d3d0c6"      # burnable land of the cells: context
OTHER_LAND_C = "#ebe8df"     # other French land
OUT_C, OUT_EDGE = "#e9e7e0", "#a9a7a0"
MUTED = "#6b6a64"
MARGIN = 8_000               # m shown around a square in its inset
NCOL = 4
HALO = [pe.withStroke(linewidth=2.5, foreground="white")]


def squares_out(grid):
    """Squares holding burnable French land that are not cells: ``kind``
    'dropped' (centroid, SIM2 point, < MIN_BURNABLE km2 burnable),
    'no_centroid' (SIM2 point, no commune centroid), 'no_sim2'."""
    _, cand = candidates()
    counts = area_counts(*load_raster())
    burn = burnable_km2(counts).reset_index()
    sq = burn.merge(cand, on=["ix", "iy"], how="left")
    sq = sq[~sq.set_index(["ix", "iy"]).index.isin(
        grid.set_index(["ix", "iy"]).index)].copy()
    sq["kind"] = np.where(sq["cell_id"].isna(), "no_sim2",
                          np.where(sq["n_communes"] > 0, "dropped",
                                   "no_centroid"))
    farm = (counts[(counts["code"] >= 200) & (counts["code"] < 300)]
            .groupby(["ix", "iy"])["n"].sum() * RES ** 2 / 1e6)
    sq = sq.join(farm.rename("farm_km2"), on=["ix", "iy"])
    sq["farm_km2"] = sq["farm_km2"].fillna(0.)
    return sq.reset_index(drop=True)


def lost_fires(grid):
    """Fires of FIRST_YEAR..LAST_YEAR whose commune centroid is in no cell:
    ``x``, ``y``, ``ix``, ``iy``."""
    f = load_bdiff().merge(load_centroids(), on="insee")
    f = f[f["year"].between(FIRST_YEAR, LAST_YEAR)]
    to_l93 = Transformer.from_crs("EPSG:4326", CRS_L93, always_xy=True)
    f["x"], f["y"] = to_l93.transform(f["lon"].to_numpy(),
                                      f["lat"].to_numpy())
    f["ix"], f["iy"] = cell_index(f["x"], f["y"])
    kept = pd.MultiIndex.from_frame(f[["ix", "iy"]]).isin(
        pd.MultiIndex.from_frame(grid[["ix", "iy"]]))
    return f[~kept]


def place_names():
    """Commune centroids (Lambert-93) and names."""
    rows = json.loads((GEO_DIR / "communes_all.json").read_text(
        encoding="utf-8"))
    rows = [r for r in rows if r.get("centre")
            and not r["code"].startswith("97")]
    lon, lat = np.array([r["centre"]["coordinates"] for r in rows]).T
    x, y = Transformer.from_crs("EPSG:4326", CRS_L93,
                                always_xy=True).transform(lon, lat)
    return x, y, np.array([r["nom"] for r in rows])


def land_image(v, rows, cols, inside):
    """RGB image of a raster window: white outside French land, CELL_FILL
    on non-burnable land, KEPT_BURN_C on burnable land, and the burnable
    land where ``inside`` by type (farmland / natural)."""
    w = v[rows, cols]
    code = np.r_[0, CODES][w]
    rgb = np.ones(w.shape + (3,))
    paint = [(in_codes(LAND)[w], OTHER_LAND_C),
             (in_codes(BURNABLE)[w], KEPT_BURN_C),
             (in_codes(BURNABLE)[w] & inside & (code < 300), FARM_C),
             (in_codes(BURNABLE)[w] & inside & (code >= 300), NATURAL_C)]
    for mask, color in paint:
        rgb[mask] = plt.matplotlib.colors.to_rgb(color)
    return rgb


def main():
    grid = pd.read_parquet(INTERIM / "grid.parquet")
    sq = squares_out(grid)
    fires = lost_fires(grid)
    n_lost = fires.groupby(["ix", "iy"]).size().rename("fires")
    sq = sq.join(n_lost, on=["ix", "iy"])
    sq["fires"] = sq["fires"].fillna(0).astype(int)
    inset = sq[(sq["kind"] == "dropped")
               | ((sq["kind"] == "no_centroid")
                  & (sq["burnable_km2"] >= MIN_BURNABLE))]
    inset = inset.sort_values(["iy", "ix"], ascending=[False, True])
    inset = inset.reset_index(drop=True)

    v, x0, ytop = load_raster()
    # Pad with "no data" so the insets of edge squares fit in the raster.
    p = MARGIN // RES
    v = np.pad(v, p)
    x0, ytop = x0 - p * RES, ytop + p * RES
    download()
    fr = rasterize(((g, 1) for g in load_communes()), out_shape=v.shape,
                   transform=from_origin(x0, ytop, RES, RES), fill=0,
                   dtype="uint8")
    px, py, names = place_names()

    nrow = int(np.ceil(len(inset) / NCOL))
    fig = plt.figure(figsize=(26, 3.3 * nrow + 1.5), dpi=150)
    gs = fig.add_gridspec(nrow, 1 + NCOL, width_ratios=[5.2] + [1] * NCOL,
                          wspace=.1, hspace=.42)
    ax = fig.add_subplot(gs[:, 0])

    cells = cell_squares(grid)
    ax.add_collection(PolyCollection(cells, facecolor=CELL_FILL,
                                     edgecolor=CELL_EDGE, linewidth=.3))
    before = sq[sq["kind"] != "dropped"]
    ax.add_collection(PolyCollection(cell_squares(before), facecolor=OUT_C,
                                     edgecolor=OUT_EDGE, linewidth=.5,
                                     linestyle="--"))
    dropped = sq[sq["kind"] == "dropped"]
    ax.add_collection(PolyCollection(cell_squares(inset), facecolor="none",
                                     edgecolor=INK, linewidth=1.4,
                                     zorder=3))
    # Burnable land the grid ignores, 500 m (visible as specks only).
    step = 5
    sub = v[step // 2::step, step // 2::step]
    r, c = np.nonzero(in_codes(BURNABLE)[sub])
    bx = x0 + (c * step + step / 2) * RES
    by = ytop - (r * step + step / 2) * RES
    bix, biy = cell_index(bx, by)
    out = pd.MultiIndex.from_arrays([bix, biy]).isin(
        pd.MultiIndex.from_frame(sq[["ix", "iy"]]))
    farm = np.r_[0, CODES][sub[r, c]] < 300
    for m, color in ((out & farm, FARM_C), (out & ~farm, NATURAL_C)):
        ax.scatter(bx[m], by[m], s=.4, c=color, marker="s", linewidths=0,
                   zorder=2)
    # French border, 500 m.
    fsub = fr[step // 2::step, step // 2::step]
    gx = x0 + (np.arange(fsub.shape[1]) * step + step / 2) * RES
    gy = ytop - (np.arange(fsub.shape[0]) * step + step / 2) * RES
    ax.contour(gx, gy, fsub, levels=[.5], colors=INK, linewidths=.6,
               zorder=4)
    for k, s in inset.iterrows():
        ax.text((s["ix"] + .5) * CELL_SIZE, (s["iy"] + .5) * CELL_SIZE,
                str(k + 1), ha="center", va="center", fontsize=8,
                color=INK, fontweight="bold", zorder=5, path_effects=HALO)
    allsq = np.concatenate([cells, cell_squares(before)])
    pad = CELL_SIZE
    ax.set_xlim(allsq[..., 0].min() - pad, allsq[..., 0].max() + pad)
    ax.set_ylim(allsq[..., 1].min() - pad, allsq[..., 1].max() + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()

    def km2(df):
        return f"{df['burnable_km2'].sum():.0f} km²"

    no_c = sq[sq["kind"] == "no_centroid"]
    no_s = sq[sq["kind"] == "no_sim2"]
    ax.legend(handles=[
        Patch(facecolor=CELL_FILL, edgecolor=CELL_EDGE,
              label=f"{len(grid)} cells"),
        Patch(facecolor="none", edgecolor=INK, linewidth=1.4,
              label=f"Dropped now: < {MIN_BURNABLE:.0f} km² burnable "
              f"({len(dropped)} squares, {km2(dropped)}, "
              f"{dropped['fires'].sum()} fires), or never a cell with "
              f"≥ {MIN_BURNABLE:.0f} km² (numbered: insets)"),
        Patch(facecolor=OUT_C, edgecolor=OUT_EDGE, linestyle="--",
              label=f"Never cells: no commune centroid ({len(no_c)}, "
              f"{km2(no_c)}) or no SIM2 point ({len(no_s)}, {km2(no_s)})"),
        Line2D([], [], color=INK, lw=.6, label="French border (communes)"),
        Patch(facecolor=FARM_C, label="Ignored burnable land: farmland"),
        Patch(facecolor=NATURAL_C, label="Ignored burnable land: forest, "
              "grassland, heath, maquis, marsh"),
    ], loc="upper left", bbox_to_anchor=(0, .02), frameon=False,
        fontsize=10, labelcolor=INK)
    ax.set_title("Squares of 25 km holding French burnable land that are "
                 "not cells", color=INK, fontsize=12, loc="left")

    for k, s in inset.iterrows():
        a = fig.add_subplot(gs[k // NCOL, 1 + k % NCOL])
        xa = s["ix"] * CELL_SIZE - MARGIN
        xb = (s["ix"] + 1) * CELL_SIZE + MARGIN
        ya = s["iy"] * CELL_SIZE - MARGIN
        yb = (s["iy"] + 1) * CELL_SIZE + MARGIN
        c0, c1 = int((xa - x0) / RES), int((xb - x0) / RES)
        r0, r1 = int((ytop - yb) / RES), int((ytop - ya) / RES)
        rr, cc = np.ix_(np.arange(r0, r1), np.arange(c0, c1))
        wx = x0 + (cc + .5) * RES
        wy = ytop - (rr + .5) * RES
        inside = ((np.floor_divide(wx, CELL_SIZE) == s["ix"])
                  & (np.floor_divide(wy, CELL_SIZE) == s["iy"]))
        a.imshow(land_image(v, rr, cc, inside), extent=(xa, xb, ya, yb),
                 interpolation="none")
        a.contour(wx[0], wy[:, 0], fr[rr, cc], levels=[.5], colors=INK,
                  linewidths=.7)
        near = grid[(grid["ix"] - s["ix"]).abs().le(1)
                    & (grid["iy"] - s["iy"]).abs().le(1)]
        a.add_collection(PolyCollection(cell_squares(near),
                                        facecolor="none", edgecolor=MUTED,
                                        linewidth=.6))
        a.add_collection(PolyCollection(cell_squares(s.to_frame().T),
                                        facecolor="none", edgecolor=INK,
                                        linewidth=1.6))
        f = fires[(fires["ix"] == s["ix"]) & (fires["iy"] == s["iy"])]
        if len(f):
            n = f.groupby(["x", "y"]).size()
            xy = np.array(n.index.tolist())
            a.scatter(xy[:, 0], xy[:, 1], s=8 + 6 * np.sqrt(n.to_numpy()),
                      c=INK, edgecolors="white", linewidths=.8, zorder=4)
        # Place: the commune centroid nearest the ignored burnable land.
        b = in_codes(BURNABLE)[v[rr, cc]] & inside
        bxm, bym = wx[0][np.nonzero(b)[1]].mean(), wy[:, 0][
            np.nonzero(b)[0]].mean()
        name = names[np.argmin((px - bxm) ** 2 + (py - bym) ** 2)]
        a.set_xlim(xa, xb)
        a.set_ylim(ya, yb)
        a.set_aspect("equal")
        a.set_xticks([])
        a.set_yticks([])
        for side in a.spines.values():
            side.set_visible(False)
        tag = ("dropped" if s["kind"] == "dropped"
               else "never a cell: no commune centroid")
        a.set_title(f"{k + 1}. near {name}", color=INK, fontsize=10,
                    loc="left")
        a.text(0, -.02, f"{tag}\n{s['burnable_km2']:.1f} km² burnable, "
               f"{s['farm_km2']:.1f} farmland\n{s['fires']} fires lost",
               transform=a.transAxes, va="top", fontsize=8.5, color=MUTED,
               linespacing=1.3)

    fig.legend(handles=[
        Patch(facecolor=FARM_C, label="Ignored: farmland"),
        Patch(facecolor=NATURAL_C, label="Ignored: forest, grassland, "
              "heath, maquis, marsh"),
        Patch(facecolor=KEPT_BURN_C, label="Burnable land of the cells"),
        Patch(facecolor=OTHER_LAND_C,
              label="Other French land (urban, rock, wetland...)"),
        Line2D([], [], color=INK, lw=.7, label="French border"),
        Line2D([], [], ls="", marker="o", color=INK, mec="white",
               label="Commune centroid of lost fires (size: count)"),
    ], loc="lower right", ncol=3, frameon=False, fontsize=9,
        labelcolor=INK, bbox_to_anchor=(.98, -.01))
    fig.suptitle("French land outside the 25 km grid (Corine Land Cover "
                 f"2018, 100 m; fires {FIRST_YEAR}-{LAST_YEAR}, BDIFF)",
                 color=INK, fontsize=13, x=.02, ha="left", y=.995)
    out = PROCESSED / "dropped_cells.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    by_kind = sq.groupby("kind")[["burnable_km2", "fires"]].sum().round(1)
    by_kind["squares"] = sq["kind"].value_counts()
    print(f"squares out of the grid with burnable land:\n{by_kind}\n"
          f"+ {len(fires) - sq['fires'].sum()} lost fires outside every "
          f"square with burnable land; {len(inset)} insets -> {out}")


if __name__ == "__main__":
    main()
