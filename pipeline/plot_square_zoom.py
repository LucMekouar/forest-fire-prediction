"""Zoom on a 25 km square that is not a cell, and the cells around it.

What the square holds and where its fires come from, to decide whether to
drop it or merge it into a neighbouring cell (build_grid.py):

- map: Corine Land Cover 2018 at 100 m, burnable classes (green family,
  orange farmland) against the land that cannot burn (greys) and water
  (blue); commune contours, the communes whose centroid is in the square
  in bold; fires 2015-2025 at their commune centroid (BDIFF has no
  coordinates); burn scars detected on the MODIS fuel pixels
  (build_vegetation.py), i.e. where fires actually burned;
- land of the square, of each neighbouring cell and of the merge, by
  class (km²);
- the merge criteria per neighbouring cell: land edge shared with the
  square, burnable land of the square's communes in the cell, burn scars
  of those communes in the cell; and the fires per 100 km² of burnable
  land under each option.

    python plot_square_zoom.py [--square 35 249] [--name marseille]

Writes ``data/processed/square_zoom_<name>.png``.
"""

import argparse
import gzip
import json

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import shape

import build_vegetation as bv
from build_fires import load_bdiff, load_centroids
from build_grid import burnable_km2
from build_landcover import CODES, RES, area_counts, load_raster
from common import (CELL_SIZE, CRS_L93, FIRST_YEAR, INTERIM, LAST_YEAR,
                    PROCESSED, cell_index)
from plot_communes import COMMUNES, download
from plot_map import INK

MUTED, GRID = "#6b6a64", "#e6e4dd"
NO_DATA_C = "#e3ebf3"   # outside Corine: open sea (or abroad)
# Display classes: (label, colour, Corine codes). Burnable: green family
# (natural vegetation, by density) and orange (farmland); not burnable:
# greys (urban, bare) and blue (water).
CLASSES = [
    ("Forest", "#0e7c56", range(311, 314)),
    ("Maquis, garrigue, heath, grassland", "#1baf7a", range(321, 325)),
    ("Sparse vegetation, burnt areas, marsh", "#93d9bb",
     [333, 334, 411, 412, 421]),
    ("Farmland", "#eb6834", range(211, 245)),
    ("Urban, industry, roads, urban parks", "#5f5e5a", range(111, 143)),
    ("Bare rock", "#a9a7a0", [332]),
    ("Beaches, dunes, salines, tidal flats", "#d8d2bf",
     [331, 335, 422, 423]),
    ("Water: sea, lakes, rivers", "#a9c9ee", range(511, 524)),
]
N_BURNABLE = 4                    # the first classes are the burnable ones
MARGIN = 2_000                    # m around the land shown
HALO = [pe.withStroke(linewidth=2.5, foreground="white")]
NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0),
              (1, 1)]


def class_of_value():
    """Display class index of each Corine raster value (-1: none)."""
    lut = np.full(len(CODES) + 1, -1)
    for v, code in enumerate(CODES, 1):
        lut[v] = next(k for k, (_, _, codes) in enumerate(CLASSES)
                      if code in codes)
    return lut


def square_rc(sq, x0, ytop):
    """Raster rows / columns of a square."""
    n = CELL_SIZE // RES
    c0 = (sq[0] * CELL_SIZE - x0) // RES
    r0 = (ytop - (sq[1] + 1) * CELL_SIZE) // RES
    return slice(r0, r0 + n), slice(c0, c0 + n)


def km2_by_class(cls):
    """km² of each display class in an array of class indices."""
    return np.bincount(cls[cls >= 0], minlength=len(CLASSES)) * RES ** 2 / 1e6


def shared_edge_km(a, b, d):
    """Length (km) of the edge between squares a and b (offset d = (dx,
    dy) of b) where both sides are land (any Corine class but water)."""
    land_a, land_b = a < 7, b < 7
    land_a &= a >= 0
    land_b &= b >= 0
    dx, dy = d
    if dx and dy:   # diagonal: a corner, no edge
        return 0.
    if dx == 1:
        n = (land_a[:, -1] & land_b[:, 0]).sum()
    elif dx == -1:
        n = (land_a[:, 0] & land_b[:, -1]).sum()
    elif dy == 1:
        n = (land_a[0] & land_b[-1]).sum()
    else:
        n = (land_a[-1] & land_b[0]).sum()
    return n * RES / 1e3


def load_fires():
    f = load_bdiff().merge(load_centroids(), on="insee")
    f = f[f["year"].between(FIRST_YEAR, LAST_YEAR)]
    to_l93 = Transformer.from_crs("EPSG:4326", CRS_L93, always_xy=True)
    f["x"], f["y"] = to_l93.transform(f["lon"].to_numpy(),
                                      f["lat"].to_numpy())
    f["ix"], f["iy"] = cell_index(f["x"], f["y"])
    return f


def load_burns():
    """Burn scars (MODIS fuel pixels) of FIRST_YEAR..LAST_YEAR: x, y."""
    b = pd.read_parquet(bv.WORK / "burns.parquet")
    b = b[b["burn_start"].dt.year.between(FIRST_YEAR, LAST_YEAR)]
    crs, tr, shp = bv.modis_grid()
    r, c = np.divmod(b["pix"].to_numpy(), shp[1])
    xs, ys = tr * (c + .5, r + .5)
    x, y = Transformer.from_crs(crs, CRS_L93, always_xy=True).transform(
        xs, ys)
    return pd.DataFrame({"x": x, "y": y}), abs(tr.a)


def commune_shapes(codes):
    """Lambert-93 polygons of the communes (INSEE codes) of the commune
    contour file, {code: (name, geometry)}."""
    download()
    feats = json.loads(gzip.open(COMMUNES).read().decode("utf-8"))
    to_l93 = Transformer.from_crs("EPSG:4326", CRS_L93, always_xy=True)
    out = {}
    for f in feats["features"]:
        code = f["properties"]["code"]
        if code in codes:
            g = shapely.transform(shape(f["geometry"]),
                                  lambda xy: np.column_stack(
                                      to_l93.transform(xy[:, 0], xy[:, 1])))
            out[code] = (f["properties"]["nom"], g)
    return out


def main(sq, name):
    grid = pd.read_parquet(INTERIM / "grid.parquet")
    cells = {(ix, iy): int(cid) for cid, ix, iy in
             grid[["cell_id", "ix", "iy"]].itertuples(index=False)}
    if sq in cells:
        raise SystemExit(f"square {sq} is cell {cells[sq]}, not left out")
    v, x0, ytop = load_raster()
    cls = class_of_value()
    sq_cls = cls[v[square_rc(sq, x0, ytop)]]
    neigh = [(sq[0] + dx, sq[1] + dy) for dx, dy in NEIGHBOURS
             if (sq[0] + dx, sq[1] + dy) in cells]

    fires = load_fires()
    in_sq = fires[(fires["ix"] == sq[0]) & (fires["iy"] == sq[1])]
    codes = in_sq["insee"].unique()
    shapes = commune_shapes(set(codes))
    burns, px = load_burns()

    # Communes of the square's fires: their land and burns per square.
    com = np.zeros(v.shape, dtype=bool)
    if shapes:
        com = rasterize([(g, 1) for _, g in shapes.values()],
                        out_shape=v.shape,
                        transform=from_origin(x0, ytop, RES, RES),
                        fill=0, dtype="uint8").astype(bool)
    com_geom = shapely.union_all([g for _, g in shapes.values()]) \
        if shapes else None
    burns["in_com"] = (shapely.contains_xy(com_geom, burns["x"],
                                           burns["y"])
                       if com_geom is not None else False)
    burns["ix"], burns["iy"] = cell_index(burns["x"], burns["y"])

    rows = []
    for s in [sq] + neigh:
        rr, cc = square_rc(s, x0, ytop)
        c = cls[v[rr, cc]]
        k = km2_by_class(c)
        f = fires[(fires["ix"] == s[0]) & (fires["iy"] == s[1])]
        b = burns[(burns["ix"] == s[0]) & (burns["iy"] == s[1])]
        burn_c = (c >= 0) & (c < N_BURNABLE) & com[rr, cc]
        rows.append({
            "square": s, "cell_id": cells.get(s), "km2": k,
            "land": k[:7].sum(), "burnable": k[:N_BURNABLE].sum(),
            "fires": len(f), "ha": f["area_m2"].sum() / 1e4,
            "edge_km": (np.nan if s == sq else shared_edge_km(
                sq_cls, c, (s[0] - sq[0], s[1] - sq[1]))),
            "com_burnable": burn_c.sum() * RES ** 2 / 1e6,
            "com_scars": int(b["in_com"].sum()),
        })
    t = pd.DataFrame(rows)
    t["cell_id"] = t["cell_id"].astype("Int64")
    nb = t.iloc[1:]
    # Merge target: the neighbour sharing the longest land edge.
    target = nb.loc[nb["edge_km"].idxmax()]

    # National reference: fires per 100 km2 of burnable land, per cell.
    burn_sq = burnable_km2(area_counts(v, x0, ytop))
    nf = fires.groupby(["ix", "iy"]).size()
    ref = pd.DataFrame({"b": burn_sq, "f": nf}).fillna(0.)
    ref = ref[ref.index.isin(list(cells))]
    rate = 100 * ref["f"] / ref["b"]
    q = rate.quantile([.5, .9, .99])

    # --- figure -----------------------------------------------------------
    fig = plt.figure(figsize=(24, 13.5), dpi=150)
    gs = fig.add_gridspec(3, 2, width_ratios=[1.25, 1],
                          height_ratios=[1.05, .8, 1.15], wspace=.26,
                          hspace=.42)
    ax = fig.add_subplot(gs[:, 0])

    # Window: the square and its neighbouring cells, cropped to land.
    sqs = [sq] + neigh
    xa = min(s[0] for s in sqs) * CELL_SIZE
    xb = (max(s[0] for s in sqs) + 1) * CELL_SIZE
    ya = min(s[1] for s in sqs) * CELL_SIZE
    yb = (max(s[1] for s in sqs) + 1) * CELL_SIZE
    c0, c1 = int((xa - x0) / RES), int((xb - x0) / RES)
    r0, r1 = int((ytop - yb) / RES), int((ytop - ya) / RES)
    w = cls[v[r0:r1, c0:c1]]
    rows_l, cols_l = np.nonzero((w >= 0) & (w < 7))
    xa, xb = (x0 + (c0 + cols_l.min()) * RES - MARGIN,
              x0 + (c0 + cols_l.max() + 1) * RES + MARGIN)
    yb, ya = (ytop - (r0 + rows_l.min()) * RES + MARGIN,
              ytop - (r0 + rows_l.max() + 1) * RES - MARGIN)
    c0, c1 = int((xa - x0) / RES), int((xb - x0) / RES)
    r0, r1 = int((ytop - yb) / RES), int((ytop - ya) / RES)
    w = cls[v[r0:r1, c0:c1]]
    rgb = np.empty(w.shape + (3,))
    rgb[:] = to_rgb(NO_DATA_C)
    for k, (_, color, _) in enumerate(CLASSES):
        rgb[w == k] = to_rgb(color)
    ext = (x0 + c0 * RES, x0 + c1 * RES, ytop - r1 * RES, ytop - r0 * RES)
    ax.imshow(rgb, extent=ext, interpolation="none")

    # Commune contours: all (thin), the square's fire communes (bold).
    xmin, xmax, ymin, ymax = ext
    allc = commune_shapes_window(ext)
    for code, (_, g) in allc.items():
        for p in getattr(g, "geoms", [g]):
            xy = np.asarray(p.exterior.coords)
            ax.plot(xy[:, 0], xy[:, 1], color="white", lw=.5, alpha=.9)
    for code, (cname, g) in shapes.items():
        for p in getattr(g, "geoms", [g]):
            xy = np.asarray(p.exterior.coords)
            ax.plot(xy[:, 0], xy[:, 1], color=INK, lw=1.6, ls=(0, (4, 2)))

    # Squares.
    for s in sqs:
        is_sq, is_t = s == sq, s == target["square"]
        ax.add_patch(Rectangle((s[0] * CELL_SIZE, s[1] * CELL_SIZE),
                               CELL_SIZE, CELL_SIZE, fill=False,
                               edgecolor=INK, lw=2.6 if is_sq else 1.,
                               ls="-" if (is_sq or is_t) else (0, (2, 2))))
        label = (f"square {s}\nnot a cell" if is_sq else
                 f"cell {cells[s]}" + ("\nmerge target" if is_t else ""))
        tx = min(max(s[0] * CELL_SIZE + 800, xmin + 800), xmax - 8000)
        ty = min(max((s[1] + 1) * CELL_SIZE - 800, ymin + 3000), ymax - 800)
        ax.text(tx, ty, label, ha="left", va="top", fontsize=10.5,
                color=INK, fontweight="bold" if (is_sq or is_t) else None,
                zorder=7, bbox=dict(boxstyle="round,pad=.25", fc="white",
                                    ec="none", alpha=.85))

    # Burn scars and fires.
    bw = burns[burns["x"].between(xmin, xmax)
               & burns["y"].between(ymin, ymax)]
    ax.scatter(bw["x"], bw["y"], s=7, marker="s", facecolor="none",
               edgecolor="#b3261e", linewidths=.6, zorder=4)
    fw = fires[fires["x"].between(xmin, xmax)
               & fires["y"].between(ymin, ymax)]
    per = fw.groupby(["insee", "commune", "x", "y"]).size().rename(
        "n").reset_index()
    ax.scatter(per["x"], per["y"], s=6 + 4 * per["n"], c=INK,
               edgecolors="white", linewidths=.8, zorder=5, alpha=.85)
    for r in per[per["insee"].isin(codes) | (per["n"] >= 60)].itertuples():
        ax.annotate(f"{r.commune}: {r.n}", (r.x, r.y), xytext=(8, -4),
                    textcoords="offset points", fontsize=9.5, color=INK,
                    path_effects=HALO, zorder=6)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ax.spines.values():
        side.set_color(GRID)
    ax.set_title(f"{name.capitalize()}: square {sq} and the cells around "
                 "it", color=INK, fontsize=13, loc="left")
    ax.legend(handles=[Patch(facecolor=c, label=lab)
                       for lab, c, _ in CLASSES[:N_BURNABLE]]
              + [Patch(facecolor="none", edgecolor="none",
                       label="— cannot burn —")]
              + [Patch(facecolor=c, label=lab)
                 for lab, c, _ in CLASSES[N_BURNABLE:]]
              + [Patch(facecolor=NO_DATA_C,
                       label="Open sea (outside Corine)")]
              + [Line2D([], [], ls="", marker="o", color=INK, mec="white",
                        markersize=9,
                        label="Fires at their commune centroid "
                        "(size: count)"),
                 Line2D([], [], ls="", marker="s", mfc="none",
                        mec="#b3261e", markersize=6,
                        label="Burn scar detected on MODIS (250 m)"),
                 Line2D([], [], color=INK, lw=1.6, ls=(0, (4, 2)),
                        label="Commune(s) of the square's fires"),
                 Line2D([], [], color="white", lw=2, label="Communes")],
              loc="upper left", bbox_to_anchor=(0, -.01), ncol=3,
              frameon=False, fontsize=9.5, labelcolor=INK)

    # Land by class: the square, the neighbours, the merge.
    ax2 = fig.add_subplot(gs[0, 1])
    merged = t.iloc[0]["km2"] + target["km2"]
    bars = ([(f"square {sq} (not a cell)", t.iloc[0]["km2"])]
            + [(f"cell {r.cell_id}" + (" (target)" if r.square
                                       == target["square"] else ""), r.km2)
               for r in nb.itertuples()]
            + [(f"cell {target['cell_id']} + square (merged)", merged)])
    for i, (lab, k) in enumerate(bars[::-1]):
        left = 0.
        for j, (_, color, _) in enumerate(CLASSES):
            ax2.barh(i, k[j], left=left, color=color, height=.66,
                     edgecolor="white", linewidth=1)
            left += k[j]
        ax2.text(left + 6, i, f"{k[:N_BURNABLE].sum():.0f} km² burnable / "
                 f"{k[:7].sum():.0f} land", va="center", fontsize=9.5,
                 color=INK)
    ax2.set_yticks(range(len(bars)), [lab for lab, _ in bars[::-1]],
                   fontsize=10)
    ax2.set_xlim(0, 800)
    ax2.axvline(CELL_SIZE ** 2 / 1e6, color=MUTED, lw=.8, ls=":")
    ax2.text(CELL_SIZE ** 2 / 1e6, len(bars) - .4, " 625 km²: full square",
             fontsize=9, color=MUTED, va="bottom")
    style(ax2, "Land of each square by class (km²)", "x")

    # Merge criteria per neighbour.
    ax3 = fig.add_subplot(gs[1, 1])
    crit = [("edge_km", "land edge shared\nwith the square (km)"),
            ("com_burnable", "burnable land of the\nsquare's communes "
             "(km²)"),
            ("com_scars", "burn scars of the\nsquare's communes")]
    lab = [f"cell {r.cell_id}" for r in nb.itertuples()]
    width = .26
    for j, (col, name_c) in enumerate(crit):
        vals = nb[col].to_numpy(dtype=float)
        top = vals.max() if vals.max() > 0 else 1.
        y = np.arange(len(nb)) + (j - 1) * width
        ax3.barh(y, vals / top, height=width * .9,
                 color=["#2b2b29", "#6b6a64", "#a9a7a0"][j],
                 label=name_c.replace("\n", " "))
        for yy, vv in zip(y, vals):
            ax3.text(vv / top + .01, yy, f"{vv:.1f}" if col != "com_scars"
                     else f"{int(vv)}", va="center", fontsize=9,
                     color=INK)
    ax3.set_yticks(range(len(nb)), lab, fontsize=10)
    ax3.invert_yaxis()
    ax3.set_xlim(0, 1.15)
    ax3.set_xticks([])
    ax3.legend(frameon=False, fontsize=9, loc="upper left",
               bbox_to_anchor=(0, -.02), ncol=3, labelcolor=INK)
    style(ax3, "Merge criteria per neighbouring cell (bars: share of the "
          "largest)", None)
    ax3.text(0, 1.02, f"square's own: {t.iloc[0]['com_burnable']:.1f} km² "
             f"burnable; communes: "
             f"{', '.join(n for n, _ in shapes.values())}; burn scars are "
             "only detected on the fuel pixels of cells, so none in the "
             "square",
             transform=ax3.transAxes, fontsize=9, color=MUTED,
             va="bottom")

    # Options: fires per 100 km2 of burnable land.
    ax4 = fig.add_subplot(gs[2, 1])
    s0 = t.iloc[0]
    opts = [("Square alone, as its own cell",
             s0["fires"], s0["burnable"], INK)]
    for r in nb[nb["edge_km"] > 0].sort_values(
            "edge_km", ascending=False).itertuples():
        opts.append((f"Merge into cell {r.cell_id}", s0["fires"] + r.fires,
                     s0["burnable"] + r.burnable, INK))
    for r in nb[nb["edge_km"] > 0].sort_values(
            "edge_km", ascending=False).itertuples():
        opts.append((f"Cell {r.cell_id} today (square dropped)", r.fires,
                     r.burnable, MUTED))
    y = np.arange(len(opts))
    vals = [100 * f / b for _, f, b, _ in opts]
    ax4.barh(y, vals, color=[c for *_, c in opts], height=.55)
    for yy, (_, f, b, _), vv in zip(y, opts, vals):
        ax4.text(vv + max(vals) * .01, yy, f"{vv:.0f}   ({f:.0f} fires on "
                 f"{b:.0f} km² burnable)", va="center", fontsize=9.5,
                 color=INK)
    for qq in q:
        ax4.axvline(qq, color=MUTED, lw=.8, ls=":")
    ax4.set_yticks(y, [o[0] for o in opts], fontsize=10)
    ax4.invert_yaxis()
    ax4.set_xlim(0, max(vals) * 1.6)
    style(ax4, f"Fires {FIRST_YEAR}-{LAST_YEAR} per 100 km² of burnable "
          f"land; dropping the square loses {s0['fires']:.0f} fires "
          f"({s0['ha']:.0f} ha)", "x")
    ax4.text(0, 1.01, f"dotted: all cells, median {q.iloc[0]:.1f}, 90th "
             f"percentile {q.iloc[1]:.0f}, 99th {q.iloc[2]:.0f}",
             transform=ax4.transAxes, fontsize=9, color=MUTED,
             va="bottom")

    fig.suptitle(f"Drop or merge? {name.capitalize()} square {sq}: "
                 f"{s0['land']:.0f} km² of land, {s0['burnable']:.0f} "
                 f"burnable, {s0['fires']:.0f} fires {FIRST_YEAR}-"
                 f"{LAST_YEAR} (Corine 2018, BDIFF, MODIS)", color=INK,
                 fontsize=14, x=.02, ha="left", y=.995)
    out = PROCESSED / f"square_zoom_{name}.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    print(t.drop(columns="km2").round(1).to_string())
    print(f"target: cell {target['cell_id']}; national fires per 100 km2 "
          f"burnable: {q.round(1).to_dict()} -> {out}")


def commune_shapes_window(ext):
    """Lambert-93 polygons of the communes intersecting the window."""
    xmin, xmax, ymin, ymax = ext
    feats = json.loads(gzip.open(COMMUNES).read().decode("utf-8"))
    to_l93 = Transformer.from_crs("EPSG:4326", CRS_L93, always_xy=True)
    box = shapely.box(xmin, ymin, xmax, ymax)
    out = {}
    for f in feats["features"]:
        code = f["properties"]["code"]
        if code.startswith("97") or code.startswith("132"):
            continue    # overseas; Marseille arrondissements (in 13055)
        g = shapely.transform(shape(f["geometry"]),
                              lambda xy: np.column_stack(
                                  to_l93.transform(xy[:, 0], xy[:, 1])))
        if g.intersects(box):
            out[code] = (f["properties"]["nom"], g)
    return out


def style(ax, title, grid_axis):
    ax.set_title(title, color=INK, fontsize=11.5, loc="left", pad=14)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK, labelsize=9, length=0)
    if grid_axis:
        ax.grid(True, axis=grid_axis, color=GRID, lw=.6)
        ax.set_axisbelow(True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--square", type=int, nargs=2, default=[35, 249],
                   metavar=("IX", "IY"))
    p.add_argument("--name", default="marseille")
    a = p.parse_args()
    main(tuple(a.square), a.name)
