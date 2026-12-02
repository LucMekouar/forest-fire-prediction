"""Poster of the data sources, for the participants.

One page, A0 wide (841 mm), as tall as needed: for each source, what it is
(content, space and time resolution, the columns it gives), a sample (one
day, or one cell) and aggregated maps or distributions. The BDIFF fires, the
target, get the largest block. Every daily sample is the same day, ``DAY``,
the day with the most cells on fire (18 July 2022). At the bottom, panels of
one cell from plot_cell_pixels.py (``CELL_VIEW``): what the vegetation
columns are computed from.

Also the same blocks on 4 A1 landscape pages (``PAGES``), one theme per
page.

    python plot_poster.py      # from pipeline/

Writes ``data/processed/data_poster.pdf`` (and a .png preview) and
``data/processed/data_poster_pages.pdf``. Needs the whole pipeline
(assemble.py) and two figures of plot_cell_pixels.py at 250 dpi, cropped
here::

    python plot_cell_pixels.py --dpi 250 --view 2023-08-10:917:landes-castets
        --view 2024-08-05:803:landes-arcachon

"""

import textwrap
from functools import cache

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import shapefile
from matplotlib.cm import ScalarMappable
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.colors import (ListedColormap, LogNorm, Normalize,
                               to_rgba, to_rgba_array)
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle
from matplotlib.transforms import Bbox
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

import build_landcover as bl
import build_vegetation as bv
from build_roads import SHP
from common import (CELL_SIZE, CRS_L93, FIRST_YEAR, INTERIM, LAST_YEAR,
                    PROCESSED, RAW, TEST_YEARS)
from plot_cell_pixels import CLC_GROUPS, TFV_GROUPS
from plot_map import CELL_EDGE, CELL_FILL, FIRE, INK, ROAD, cell_squares
from plot_map import frame, ramp, size
from plot_vegetation import (CATEGORICAL, DRY, GRID, LABELS, MUTED, NAN_C,
                             NBR_C, NDVI_C, OTHER_C, to_l93)
from plot_vegetation_data import L93_FRANCE, composite_of, raw_layers

DAY = pd.Timestamp("2022-07-18")  # most cells on fire of 2015-2025
LAST_DAY = pd.Timestamp(f"{LAST_YEAR}-12-31")
CAL_YEAR = 2023                   # year of the calendar timeline
CROP_PNG = PROCESSED / "cell_pixels_landes-castets_2023-08-10.png"
CELL_VIEW = (pd.Timestamp("2024-08-05"), 803, "landes-arcachon")
VIEW_PNG = (PROCESSED / f"cell_pixels_{CELL_VIEW[2]}_"
            f"{CELL_VIEW[0]:%Y-%m-%d}.png")

# Page: A0 wide, inches; 6 columns. H is the height of the figure being
# drawn (set by draw): a tall canvas for the poster, cut to the height
# used, or one A1 landscape page (PAGE_H) of the multi-page version.
W, H = 33.11, 80.
POSTER_H, PAGE_H = 80., 23.39
M, GAP, NCOL = .9, .45, 6
COL_W = (W - 2 * M - (NCOL - 1) * GAP) / NCOL
SEC_GAP, SEC_HEAD = .32, .72
TRAIN_C, TEST_C = "#b9b6ab", CATEGORICAL[0]
CARD_BG = "#f7f6f2"
LITTLE_FUEL_C = "#e9e7e0"
CELL_PX = 16                       # cell maps: image px per cell
CELL_LINE = ((1, 1, 1, .4), .3)    # cell maps: border colour, width (pt)
RES = 500                   # m, raw rasters (MODIS, Corine) shown at
PDF_DPI, PNG_DPI = 300, 150

plt.rcParams.update({"font.size": 12, "axes.edgecolor": CELL_EDGE,
                     "axes.labelcolor": INK, "xtick.color": INK,
                     "ytick.color": INK, "pdf.fonttype": 42})


# --- layout helpers ----------------------------------------------------------

def cx(col):
    """Left edge (in) of column ``col``."""
    return M + col * (COL_W + GAP)


def span(n):
    """Width (in) of ``n`` adjacent columns."""
    return n * COL_W + (n - 1) * GAP


def axes_in(fig, x, top, w, h):
    """Axes at x (in from the left), top (in from the top), w x h (in)."""
    return fig.add_axes([x / W, 1 - (top + h) / H, w / W, h / H])


def text_in(fig, x, top, s, **kw):
    kw.setdefault("color", INK)
    return fig.text(x / W, 1 - top / H, s, va="top", ha="left", **kw)


def wrap(s, w, fontsize):
    """Wrap ``s`` for a width of ``w`` inches at ``fontsize`` points."""
    return textwrap.fill(s, max(10, int(w * 72 / (fontsize * .52))))


def titles(fig, x, top, w, title, sub=None):
    text_in(fig, x, top, title, fontsize=17)
    if sub:
        text_in(fig, x, top + .34, wrap(sub, w, 12.5), fontsize=12.5,
                color=MUTED, linespacing=1.25)


def style_chart(ax, grid_axis="y"):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(CELL_EDGE)
    ax.tick_params(labelsize=11.5, colors=INK, length=0, pad=4)
    if grid_axis:
        ax.grid(True, axis=grid_axis, color=GRID, lw=.8)
    ax.set_axisbelow(True)


def chart(fig, col, top, h, title, sub=None, ncol=1, left=.75, bottom=.55,
          head=.95, grid_axis="y"):
    """A chart in a slot: titles on top, room for tick labels."""
    x, w = cx(col), span(ncol)
    titles(fig, x, top, w, title, sub)
    ax = axes_in(fig, x + left, top + head, w - left - .1,
                 h - head - bottom)
    style_chart(ax, grid_axis)
    return ax


def map_axes(fig, col, top, h, title, sub=None, ncol=1, foot=.75,
             head=.95):
    x, w = cx(col), span(ncol)
    titles(fig, x, top, w, title, sub)
    ax = axes_in(fig, x, top + head, w, h - head - foot)
    return ax


def colorbar(fig, mappable, col, top, h, label, extend="neither", ncol=1):
    """Horizontal colour bar at the foot of a slot."""
    x, w = cx(col), span(ncol)
    cax = axes_in(fig, x + .15 * w, top + h - .62, .7 * w, .13)
    cb = fig.colorbar(mappable, cax=cax, orientation="horizontal",
                      extend=extend)
    if isinstance(mappable.norm, LogNorm):
        cb.ax.xaxis.set_major_formatter("{x:g}")
        cb.ax.xaxis.set_minor_formatter("")
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=11, colors=INK, length=0)
    cb.set_label(label, color=INK, fontsize=11.5, labelpad=3)
    return cb


def cell_image(ax, grid, colors):
    """Draw the cells as one seamless RGBA image (CELL_PX px per cell, so
    that a viewer's smoothing stays within a cell's border), then faint
    vector borders (CELL_LINE): solid white edges, drawn at least one
    screen pixel wide, would hide the gradients when zoomed out."""
    ix, iy = grid["ix"].to_numpy(), grid["iy"].to_numpy()
    small = np.zeros((iy.max() - iy.min() + 1, ix.max() - ix.min() + 1, 4))
    small[iy.max() - iy, ix - ix.min()] = to_rgba_array(colors)
    img = small.repeat(CELL_PX, axis=0).repeat(CELL_PX, axis=1)
    ax.imshow(img, interpolation="none",
              extent=(ix.min() * CELL_SIZE, (ix.max() + 1) * CELL_SIZE,
                      iy.min() * CELL_SIZE, (iy.max() + 1) * CELL_SIZE))
    ax.add_collection(PolyCollection(cell_squares(grid), facecolor="none",
                                     edgecolor=CELL_LINE[0],
                                     linewidth=CELL_LINE[1]))


def cell_map(fig, grid, cells, values, cmap, norm, col, top, h, title,
             sub, label, extend="neither", bad=NAN_C, override=None):
    """Cells coloured by ``values`` (NaN: ``bad``); ``override``: (mask,
    colour) painted over."""
    ax = map_axes(fig, col, top, h, title, sub)
    cmap = cmap.copy() if hasattr(cmap, "copy") else plt.get_cmap(cmap)
    cmap.set_bad(bad)
    colors = cmap(norm(np.ma.masked_invalid(values)))
    if override is not None:
        colors[override[0]] = to_rgba(override[1])
    cell_image(ax, grid, colors)
    frame(ax, cells)
    colorbar(fig, ScalarMappable(norm, cmap), col, top, h, label, extend)
    return ax


def card(fig, col, top, h, items, ncol=1, fontsize=13.2, x=None, w=None):
    """Text card: (key, text) pairs on a light background (at column
    ``col``, or at ``x`` (in) with width ``w`` (in))."""
    if x is None:
        x, w = cx(col), span(ncol)
    fig.patches.append(FancyBboxPatch(
        (x / W, 1 - (top + h) / H), w / W, h / H,
        boxstyle="round,pad=0,rounding_size=0.004", transform=fig.transFigure,
        facecolor=CARD_BG, edgecolor="none", zorder=-1))
    y, line = top + .22, fontsize * 1.3 / 72
    for key, body in items:
        if key:
            text_in(fig, x + .2, y, key.upper(), fontsize=fontsize - 2.2,
                    color=MUTED, fontweight="bold")
            y += line * .95
        body = wrap(body, w - .4, fontsize)
        text_in(fig, x + .2, y, body, fontsize=fontsize, linespacing=1.3)
        y += line * (body.count("\n") + 1) + .14
    if y > top + h:
        print(f"warning: card at column {col} overflows by "
              f"{y - top - h:.2f} in")


def section(fig, top, number, name, source):
    text_in(fig, M, top, f"{number}", fontsize=30, color=FIRE,
            fontweight="bold")
    text_in(fig, M + .6, top, name, fontsize=30)
    fig.text((W - M) / W, 1 - (top + .12) / H, source, va="top", ha="right",
             fontsize=15, color=MUTED)
    fig.add_artist(Line2D([M / W, (W - M) / W],
                          [1 - (top + .6) / H] * 2, color=CELL_EDGE, lw=1.2))
    return top + SEC_HEAD


def legend_below(ax, entries, ncol=2, fontsize=11):
    handles = [Patch(facecolor=c, edgecolor="none", label=n)
               for n, c in entries]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, -.01),
              ncol=ncol, frameon=False, fontsize=fontsize, labelcolor=INK,
              handlelength=1.1, handleheight=1.1, columnspacing=1.,
              borderaxespad=0, handletextpad=.5)


# --- data --------------------------------------------------------------------

def load():
    d = {}
    d["grid"] = pd.read_parquet(INTERIM / "grid.parquet")
    d["cells"] = cell_squares(d["grid"])
    d["fires"] = pd.read_parquet(INTERIM / "fires.parquet")
    d["cd"] = pd.read_parquet(INTERIM / "fires_cell_day.parquet")
    d["fg"] = pd.read_parquet(
        PROCESSED / "firegrid.parquet",
        columns=["cell_id", "date", "t_max", "rh", "rain", "days_since_rain",
                 "ndvi_pct", "burnt_5y", "fire"])
    return d


def per_cell(grid, s):
    """Series indexed by cell_id -> array in the order of the grid."""
    return s.reindex(grid["cell_id"]).to_numpy(dtype="float64")


# --- header ------------------------------------------------------------------

def header(fig, d):
    fg = d["fg"]
    text_in(fig, M, .75, "Forest fire prediction: the data", fontsize=60,
            fontweight="bold")
    text_in(fig, M, 1.85, "Each day, rank the 949 cells (25 km) of "
            "metropolitan France by wildfire risk. One row = one (cell, day), "
            f"{FIRST_YEAR}-{LAST_YEAR}. Eight sources, what they hold, a "
            "sample of each and how they are distributed.", fontsize=21,
            color=MUTED)
    tiles = [
        (f"{len(d['grid'])}", "cells of 25 x 25 km, Corsica included"),
        (f"{fg['date'].nunique():,}", f"days, {FIRST_YEAR}-{LAST_YEAR}"),
        (f"{len(fg) / 1e6:.2f} M", "rows (cell, day)"),
        ("112", "columns, 8 sources"),
        (f"{len(d['fires']):,}", "located wildfire alerts (BDIFF)"),
        (f"{fg['fire'].mean():.2%}", "of the rows have a fire (target = 1)"),
    ]
    for i, (big, lab) in enumerate(tiles):
        x = cx(i)
        fig.add_artist(Line2D([x / W] * 2, [1 - 2.65 / H, 1 - 3.75 / H],
                              color=FIRE if i == 5 else CELL_EDGE, lw=3))
        text_in(fig, x + .2, 2.6, big, fontsize=40, fontweight="bold")
        text_in(fig, x + .2, 3.35, lab, fontsize=14, color=MUTED)
    return 3.95


# --- 1. BDIFF ----------------------------------------------------------------

def bdiff(fig, d, top):
    grid, cells, fires, cd = d["grid"], d["cells"], d["fires"], d["cd"]
    top = section(fig, top, "1", "Fires: BDIFF, the target",
                  "Base de Données sur les Incendies de Forêts en France, "
                  "Ministère de l'Agriculture, 2015-2025")
    n_years = LAST_YEAR - FIRST_YEAR + 1
    days = pd.date_range(f"{FIRST_YEAR}-01-01", f"{LAST_YEAR}-12-31")
    per_day = cd.groupby("date").size().reindex(days, fill_value=0)
    years = np.arange(FIRST_YEAR, LAST_YEAR + 1)
    split_c = [TEST_C if y in TEST_YEARS else TRAIN_C for y in years]

    # Row A, left: every fire.
    h_a = 7.7
    ax = map_axes(fig, 0, top, h_a,
                  f"{len(fires):,} fires at their commune centroid",
                  "BDIFF gives no coordinates: a fire goes to the cell of "
                  "its commune's centroid. Dot area: log of the burnt area.",
                  ncol=2, foot=.1)
    ax.add_collection(PolyCollection(cells, facecolor=CELL_FILL,
                                     edgecolor=CELL_EDGE, linewidth=.4))
    f = fires.sort_values("area_m2")
    ax.scatter(f["x"], f["y"], s=size(f["area_m2"]) * 1.6, c=FIRE,
               alpha=.45, linewidths=0, zorder=3, rasterized=True)
    frame(ax, cells)
    handles = [Line2D([], [], ls="", marker="o", color=FIRE, alpha=.6,
                      markeredgewidth=0, markersize=np.sqrt(size(a) * 1.6),
                      label=lab)
               for a, lab in [(1e2, "100 m²"), (1e4, "1 ha"),
                              (1e6, "1 km²"), (1e8, "100 km²")]]
    ax.legend(handles=handles, loc="lower left", frameon=False, fontsize=12,
              labelcolor=INK, title="burnt area", title_fontsize=12)

    # Row A, right: two rows of four charts.
    h_c = (h_a - .3) / 2
    top2 = top + h_c + .3

    pos = cd.groupby(cd["date"].dt.year).size().reindex(years, fill_value=0)
    ax = chart(fig, 2, top, h_c, "Target positives per year",
               "(cell, day) with ≥ 1 fire; blue: test years")
    ax.bar(years, pos.to_numpy(), color=split_c, width=.72)
    for y, lab in zip(TEST_YEARS, ("public", "private")):
        ax.text(y, pos[y] * .5, lab, ha="center", va="center", fontsize=11,
                color="white", rotation=90)
    ax.set_xticks(years[::2])

    area = fires.groupby("year")["area_m2"].sum().reindex(years) / 1e6
    ax = chart(fig, 3, top, h_c, "Burnt area per year (km²)",
               "2022: Gironde fires (Landiras, La Teste-de-Buch)")
    ax.bar(years, area.to_numpy(), color=split_c, width=.72)
    ax.set_xticks(years[::2])

    month = fires["date"].dt.month.value_counts().sort_index()
    ax = chart(fig, 4, top, h_c, "Fires per month",
               "July-August peak, and a second one in March-April")
    ax.bar(month.index, month.to_numpy(), color=FIRE, width=.72)
    ax.set_xticks(range(1, 13), list("JFMAMJJASOND"))

    hour = fires["alert"].dt.hour.value_counts().sort_index()
    ax = chart(fig, 5, top, h_c, "Fires per hour of the first alert",
               "local time; most alerts in the afternoon")
    ax.bar(hour.index, hour.to_numpy(), color=FIRE, width=.75)
    ax.set_xticks([0, 6, 12, 18, 23], ["0h", "6h", "12h", "18h", "23h"])

    a = fires["area_m2"].to_numpy()
    ax = chart(fig, 2, top2, h_c, "Burnt area per fire",
               f"median {np.median(a):,.0f} m², max "
               f"{a.max() / 1e6:.0f} km²; log scale")
    bins = np.logspace(1, 9, 9)  # one per decade
    ax.hist(a, bins=bins, color=FIRE, rwidth=.85)
    ax.set_xscale("log")
    ax.set_xticks([1e1, 1e4, 1e6, 1e8], ["10 m²", "1 ha", "1 km²",
                                         "100 km²"])
    ax.set_ylabel("fires", fontsize=11.5)

    s = np.sort(a)[::-1]
    lor = np.r_[0, s.cumsum() / s.sum()]
    share = np.linspace(0, 1, len(lor))
    k = int(.01 * len(s))
    ax = chart(fig, 3, top2, h_c, "A few fires burn most of the area",
               "share of the burnt area against share of the fires, "
               "largest first", grid_axis="both")
    ax.plot(share * 100, lor * 100, color=FIRE, lw=2.5)
    ax.plot(1, lor[k] * 100, "o", color=FIRE, ms=9, mec="white", mew=2)
    ax.annotate(f"1 % of the fires:\n{lor[k]:.0%} of the area",
                (1, lor[k] * 100),
                xytext=(14, 50), textcoords="data", fontsize=11.5, color=INK,
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=.8))
    ax.set_xscale("symlog", linthresh=1)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 1, 10, 100], ["0", "1 %", "10 %", "100 %"])
    ax.set_ylim(0, 102)
    ax.yaxis.set_major_formatter("{x:.0f} %")

    per = cd.groupby("cell_id").size().reindex(grid["cell_id"],
                                               fill_value=0)
    s = np.sort(per.to_numpy())[::-1]
    lor = np.r_[0, s.cumsum() / s.sum()]
    share = np.linspace(0, 100, len(lor))
    k = int(.1 * len(s))
    ax = chart(fig, 4, top2, h_c, "A few cells hold most fire days",
               "share of the positives against share of the cells, most "
               "burnt first", grid_axis="both")
    ax.plot(share, lor * 100, color=FIRE, lw=2.5)
    ax.plot(share[k], lor[k] * 100, "o", color=FIRE, ms=9, mec="white",
            mew=2)
    ax.annotate(f"10 % of the cells:\n{lor[k]:.0%} of the positives",
                (share[k], lor[k] * 100), xytext=(35, 45), fontsize=11.5,
                color=INK,
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=.8))
    ax.text(97, 88, f"{(per == 0).sum()} cells\nnever burnt", ha="right",
            va="top", fontsize=11.5, color=MUTED)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 102)
    ax.xaxis.set_major_formatter("{x:.0f} %")
    ax.yaxis.set_major_formatter("{x:.0f} %")

    ax = chart(fig, 5, top2, h_c, "Cells on fire per day",
               f"median {per_day.median():.0f}; the metric looks at the "
               "daily top 50", grid_axis="y")
    cnt = per_day.value_counts().sort_index()
    ax.bar(cnt.index, cnt.to_numpy(), color=FIRE, width=.85)
    ax.axvline(50, color=INK, lw=1.2, ls=(0, (3, 3)))
    ax.text(51.5, cnt.max() * .9, f"top 50\n{(per_day > 50).sum()} days "
            "above", fontsize=11.5, color=INK, va="top")
    ax.set_xlabel("cells with fire = 1 on the day", fontsize=11.5)
    ax.set_ylabel("days", fontsize=11.5)

    # Row B.
    top = top + h_a + .35
    h_b = 4.6
    card(fig, 0, top, h_b, [
        ("Content", "Every wildfire alert of 10 m² or more: date and time "
         "of the first alert, commune, burnt area (and its split by land "
         "type, cause when known)."),
        ("Space / time", "Commune (no coordinates) -> 25 km cell; one record "
         "per fire -> per (cell, day)."),
        ("Kept", f"{len(fires):,} of 28,524 alerts: 884 overseas and 40 "
         "unlocated communes dropped."),
        ("Columns", "fire (target), n_fires, area_m2. The last two are "
         "outcomes, never features."),
    ])

    fire_days = per_cell(grid, per) / n_years
    cell_map(fig, grid, cells, np.where(fire_days > 0, fire_days, np.nan),
             ramp("Oranges"), LogNorm(.09, fire_days.max()), 1, top, h_b,
             "Fire days per year", "per cell, 2015-2025; beige: no fire "
             "in 11 years", "days with fire = 1, per year (log)",
             bad=CELL_FILL)

    today = fires[fires["date"] == DAY]
    on = grid["cell_id"].isin(today["cell_id"]).to_numpy()
    ax = map_axes(fig, 2, top, h_b, f"One day: {DAY:%d %B %Y}",
                  f"{on.sum()} cells with fire = 1 (orange), "
                  f"{(~on).sum()} with 0; dots: its {len(today)} fires",
                  foot=.2)
    cell_image(ax, grid, np.where(on, FIRE, CELL_FILL))
    ax.scatter(today["x"], today["y"], s=5, c=INK, linewidths=0, zorder=3)
    frame(ax, cells)

    ax = chart(fig, 3, top, h_b, "Fires come in runs",
               "P(fire in a cell k days after a fire there), against that "
               "cell's own daily rate", grid_axis="both")
    keys = set(zip(cd["cell_id"], cd["date"].to_numpy()))
    lags = np.arange(1, 31)
    cond = [np.mean([(c, t + np.timedelta64(int(k), "D")) in keys
                     for c, t in keys]) for k in lags]
    base = np.average(per.to_numpy() / len(days), weights=per.to_numpy())
    ax.plot(lags, np.array(cond) * 100, color=FIRE, lw=2.5, marker="o",
            ms=5)
    ax.axhline(base * 100, color=MUTED, lw=1.5, ls=(0, (3, 3)))
    ax.text(30, base * 100 + .4, "cell's own rate", ha="right",
            va="bottom", fontsize=11.5, color=MUTED)
    ax.text(2.2, cond[0] * 100, f"next day: {cond[0]:.1%}", fontsize=11.5,
            color=INK, va="center")
    ax.set_xlabel("k (days)", fontsize=11.5)
    ax.yaxis.set_major_formatter("{x:.0f} %")
    ax.set_ylim(0, None)

    raw = pd.read_csv(RAW / "Incendies.csv", sep=";", skiprows=3,
                      usecols=["Département", "Nature"], dtype=str)
    raw = raw[~raw["Département"].str.startswith("97")]
    names = {"Malveillance": "Arson", "Involontaire (particulier)":
             "Careless, private person", "Involontaire (travaux)":
             "Careless, works", "Accidentelle": "Accident (line, vehicle)",
             "Naturelle": "Natural (lightning)"}
    cause = raw["Nature"].map(names).value_counts()
    known = raw["Nature"].notna().mean()
    ax = chart(fig, 4, top, h_b, "Cause, when known",
               f"known for {known:.0%} of the alerts; not in the data",
               left=2.15, grid_axis="x")
    ax.barh(cause.index[::-1], cause.to_numpy()[::-1] / cause.sum() * 100,
            color=FIRE, height=.65)
    ax.xaxis.set_major_formatter("{x:.0f} %")
    ax.tick_params(axis="y", labelsize=11.5)

    x = cx(5)
    titles(fig, x, top, COL_W, "Numbers for the metric")
    stats = [(f"{per_day.quantile(.9):.0f}", "fire cells on the 90th "
              "percentile day (99th: "
              f"{per_day.quantile(.99):.0f}, max {per_day.max()})"),
             (f"{(per_day == 0).mean():.0%}", "of the days have no fire "
              "at all"),
             (f"{(cd['n_fires'] > 1).mean():.0%}", "of the positive (cell, "
              "day) have 2 fires or more")]
    y = top + .6
    for big, lab in stats:
        text_in(fig, x, y, big, fontsize=30, fontweight="bold")
        text_in(fig, x, y + .58, wrap(lab, COL_W, 12.5), fontsize=12.5,
                color=MUTED, linespacing=1.25)
        y += 1.38
    return top + h_b


# --- 2. Weather --------------------------------------------------------------

def weather(fig, d, top):
    grid, cells, fg = d["grid"], d["cells"], d["fg"]
    top = section(fig, top, "2", "Weather: SIM2",
                  "Météo-France SAFRAN-ISBA reanalysis, daily, 8 km grid, "
                  "Licence Ouverte")
    h = 4.6
    card(fig, 0, top, h, [
        ("Content", "Daily reanalysis of temperature, rain, snow, wind, "
         "humidity, radiation, evapotranspiration, soil wetness."),
        ("Space / time", "8 km points (9 per cell on average) -> mean per "
         "cell; daily."),
        ("Columns", "15 of the day (t_max, rain, wind, rh, swi...) + 7 "
         "antecedent, from the days strictly before (rain_7d, "
         "days_since_rain, t_max_7d...)."),
    ])
    day = fg[fg["date"] == DAY].set_index("cell_id")
    v = per_cell(grid, day["t_max"])
    lo, hi = np.nanpercentile(v, [2, 98])
    cell_map(fig, grid, cells, v, ramp("Reds"), Normalize(lo, hi), 1, top, h,
             f"Max temperature, {DAY:%d %b %Y}",
             "heatwave: hottest in the west, where the Gironde burns",
             "t_max (°C)", "both")
    v = per_cell(grid, day["rh"])
    lo, hi = np.nanpercentile(v, [2, 98])
    cell_map(fig, grid, cells, v, ramp("Greens"), Normalize(lo, hi), 2, top, h,
             f"Relative humidity, {DAY:%d %b %Y}", "same day",
             "rh (%)", "both")
    mean = fg.groupby("cell_id")[["rain", "days_since_rain"]].mean()
    v = per_cell(grid, mean["rain"]) * 365.25
    lo, hi = np.nanpercentile(v, [2, 98])
    cell_map(fig, grid, cells, v, ramp("Blues"), Normalize(lo, hi), 3, top, h,
             "Rainfall, yearly mean",
             f"{FIRST_YEAR}-{LAST_YEAR}; wettest on the mountains",
             "rain (mm per year)", "both")
    v = per_cell(grid, mean["days_since_rain"])
    lo, hi = np.nanpercentile(v, [2, 98])
    cell_map(fig, grid, cells, v, ramp("Oranges"), Normalize(lo, hi), 4,
             top, h, "Days since last rain, mean",
             f"{FIRST_YEAR}-{LAST_YEAR}; longest droughts in the "
             "Mediterranean", "days_since_rain (days)", "both")

    ax = chart(fig, 5, top, h, "Humidity on fire days",
               "distribution of rh, all (cell, day) against those with "
               "fire = 1", grid_axis="y")
    bins = np.arange(10, 101, 2.5)
    for sel, c, lab, xy in ((fg, MUTED, "all", (86, None)),
                            (fg[fg["fire"] == 1], FIRE, "fire = 1",
                             (50, None))):
        hist, _ = np.histogram(sel["rh"].dropna(), bins=bins, density=True)
        ax.stairs(hist * 100, bins, color=c, lw=2.2)
        i = np.searchsorted(bins, xy[0]) - 1
        ax.text(xy[0], hist[i] * 100 + .3, lab, color=INK, fontsize=11.5,
                ha="center", va="bottom")
    ax.set_xlabel("rh (%)", fontsize=11.5)
    ax.set_ylabel("% of the rows per 1 % of rh", fontsize=11.5)
    return top + h


# --- 3. MODIS ----------------------------------------------------------------

def modis(fig, d, top):
    grid, cells, fg = d["grid"], d["cells"], d["fg"]
    top = section(fig, top, "3", "Vegetation: MODIS NDVI and NBR",
                  "NASA MOD13Q1 v6.1 (Terra), 250 m, 16-day composites, via "
                  "AppEEARS")
    h = 4.6
    card(fig, 0, top, h, [
        ("Content", "Red, near- and short-wave infrared: NDVI (greenness) "
         "and NBR (leaf water), with a quality flag per pixel."),
        ("Space / time", "250 m pixels, one composite per 16 days. A row "
         "uses the last composite finished before its day."),
        ("Columns", "13: class percentiles on the fuel pixels (ndvi_pct, "
         "nbr_pct...), burn scars (burnt_1y, burnt_5y), pixel counts."),
    ])
    dates = bv.composites()
    comp = composite_of(DAY, dates)
    src = bv.modis_grid()
    ndvi, nbr = raw_layers(comp, dates)
    end = comp + pd.Timedelta(days=15)
    b = L93_FRANCE
    for col, (a, name, cmap, norm) in zip(
            (1, 2), ((ndvi, "NDVI", ramp("Greens"), Normalize(0, 1)),
                     (nbr, "NBR", ramp("Blues"), Normalize(-.2, .8)))):
        img = to_l93(a, src, b, RES, Resampling.average)
        ax = map_axes(fig, col, top, h, f"Raw {name}, {RES} m",
                      f"composite {comp:%d %b}-{end:%d %b %Y} (used on "
                      f"{DAY:%d %b}); every pixel, grey: no data")
        cm = cmap.copy()
        cm.set_bad("white")
        im = ax.imshow(np.ma.masked_invalid(img), extent=(b[0], b[2], b[1],
                       b[3]), cmap=cm, norm=norm, interpolation="none")
        frame(ax, cells)
        colorbar(fig, im, col, top, h, name, "both")

    day = fg[fg["date"] == DAY].set_index("cell_id")
    cell_map(fig, grid, cells, per_cell(grid, day["ndvi_pct"]), DRY,
             Normalize(0, 1), 3, top, h, f"ndvi_pct, {DAY:%d %b %Y}",
             "mean class percentile of the cell's fuel pixels; 0 = "
             "lowest of the class", "ndvi_pct")
    last = fg[fg["date"] == LAST_DAY].set_index("cell_id")
    v = per_cell(grid, last["burnt_5y"]) * 100
    cell_map(fig, grid, cells, v, ramp("Reds"),
             Normalize(0, max(np.nanpercentile(v, 99.5), .1)), 4, top, h,
             f"burnt_5y, {LAST_DAY:%d %b %Y}",
             "share of fuel pixels with a burn scar detected in the "
             "previous 5 years", "% of the fuel pixels", "max")

    veg = pd.read_parquet(INTERIM / "vegetation_cell.parquet",
                          columns=["composite_start", "vi_px", "ndvi_pct",
                                   "nbr_pct"]).dropna()
    s = veg.groupby("composite_start").apply(
        lambda g: pd.Series({c: np.average(g[c], weights=g["vi_px"])
                             for c in ("ndvi_pct", "nbr_pct")}))
    ax = chart(fig, 5, top, h, "France, every composite",
               "mean class percentile, weighted by usable pixels; "
               "low in late winter", grid_axis="y")
    for y in TEST_YEARS:
        ax.axvspan(pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y}-12-31"),
                   color=GRID, lw=0)
    for c, col, lab in (("ndvi_pct", NDVI_C, "NDVI"),
                        ("nbr_pct", NBR_C, "NBR")):
        ax.plot(s.index, s[c], color=col, lw=1.6, label=lab)
    ax.legend(loc="lower left", frameon=False, fontsize=11.5, ncol=2,
              labelcolor=INK, borderaxespad=0)
    ax.set_ylim(0, 1)
    ax.set_xticks(pd.to_datetime([f"{y}-01-01" for y in (2016, 2020,
                                                         2024)]),
                  ["2016", "2020", "2024"])
    ax.text(pd.Timestamp("2018-07-01"), .97, "2018", ha="center", va="top",
            fontsize=10.5, color=MUTED)
    ax.text(pd.Timestamp("2025-07-01"), .97, "2025", ha="center", va="top",
            fontsize=10.5, color=MUTED)
    return top + h


# --- 4. Corine Land Cover and BD Forêt --------------------------------------

@cache
def corine_raster():
    xmin, ymin, xmax, ymax = L93_FRANCE
    out = np.full((int((ymax - ymin) / RES), int((xmax - xmin) / RES)),
                  bl.NODATA, dtype="int16")
    with rasterio.open(bl.TIF) as src:
        reproject(rasterio.band(src, 1), out, src_nodata=bl.NODATA,
                  dst_transform=from_origin(xmin, ymax, RES, RES),
                  dst_crs=CRS_L93, resampling=Resampling.mode,
                  dst_nodata=bl.NODATA)
    group = np.full(256, np.nan)
    for v, code in enumerate(bl.CODES, 1):
        if code != bl.SEA:
            group[v] = next(k for k, (_, _, f) in enumerate(CLC_GROUPS)
                            if f(code))
    return group[out.astype("int64") % 256]


def landcover_forest(fig, d, top):
    grid, cells = d["grid"], d["cells"]
    top = section(fig, top, "4", "Land cover and forests: Corine Land "
                  "Cover, BD Forêt", "Copernicus CLC 2018 (100 m); IGN BD "
                  "Forêt v2 (polygons ≥ 0.5 ha); Licence Ouverte")
    h = 4.6
    card(fig, 0, top, h, [
        ("Corine Land Cover 2018", "44 land-cover classes at 100 m, "
         "patches ≥ 25 ha. Columns: area_km2, burnable_km2 + 12 groups "
         "lc_* (km² of French land)."),
        ("BD Forêt v2", "Forest and heath polygons photo-interpreted "
         "2007-2018: vegetation type and dominant species. Columns: 5 "
         "types, 19 species sp_*, 14 fuel classes fuel_* (km²) + 2 pixel "
         "counts."),
        ("Time", "static: one value per cell."),
    ])
    clc = corine_raster()
    b = L93_FRANCE
    ax = map_axes(fig, 1, top, h, f"Corine Land Cover, {RES} m",
                  f"most frequent class of each {RES} m square (raw 100 m)",
                  foot=1.2)
    colors = [c for _, c, _ in CLC_GROUPS]
    ax.imshow(np.ma.masked_invalid(clc), extent=(b[0], b[2], b[1], b[3]),
              cmap=ListedColormap(colors), vmin=-.5,
              vmax=len(colors) - .5, interpolation="none")
    frame(ax, cells)
    legend_below(ax, [(n, c) for n, c, _ in CLC_GROUPS], ncol=2,
                 fontsize=10)

    lc = pd.read_parquet(INTERIM / "landcover_cell.parquet").set_index(
        "cell_id")
    wild = lc[["lc_forest", "lc_grassland", "lc_shrub",
               "lc_maquis"]].sum(axis=1)
    cell_map(fig, grid, cells, per_cell(grid, wild / lc["area_km2"]) * 100,
             ramp("Greens"), Normalize(0, 100), 2, top, h,
             "Natural vegetation",
             "lc_forest + lc_grassland + lc_shrub + lc_maquis",
             "% of the cell's land")

    x = cx(3)
    titles(fig, x, top, COL_W, "BD Forêt, one cell (Landes)",
           "vegetation type at 25 m, 25 x 25 km; from plot_cell_pixels.py")
    img = plt.imread(CROP_PNG)
    x0, y0, x1, y1, _ = panel_boxes(img)[0, 2]   # vegetation type, no legend
    ax = axes_in(fig, x + .55, top + .95, COL_W - 1.1, h - 2.15)
    ax.imshow(img[y0:y1, x0:x1], interpolation="none")
    ax.set_axis_off()
    ax.set_anchor("N")
    legend_below(ax, [(n, c) for n, c, _ in TFV_GROUPS]
                 + [("Not in BD Forêt", "#000000")], ncol=2, fontsize=10)

    fuel = pd.read_parquet(INTERIM / "fuel_cell.parquet").set_index(
        "cell_id")
    shares = fuel[[f"fuel_{c}" for c in bv.CLASSES]]
    dom = shares.idxmax(axis=1).str.removeprefix("fuel_")
    little = shares.sum(axis=1) < .1 * lc["area_km2"].reindex(shares.index)
    top6 = dom[~little].value_counts().index[:6]
    entries = [(LABELS[c], CATEGORICAL[i]) for i, c in enumerate(top6)]
    entries += [("Other class", OTHER_C), ("Fuel < 10 % of the land",
                                           LITTLE_FUEL_C)]
    color = {c: CATEGORICAL[i] for i, c in enumerate(top6)}
    fc = [LITTLE_FUEL_C if little.get(i, True)
          else color.get(dom[i], OTHER_C) for i in grid["cell_id"]]
    ax = map_axes(fig, 4, top, h, "Dominant fuel class",
                  "largest of the 14 fuel_* areas of the cell", foot=1.2)
    cell_image(ax, grid, fc)
    frame(ax, cells)
    legend_below(ax, entries, ncol=2, fontsize=10)

    nat = shares.sum().sort_values() / 1000
    ax = chart(fig, 5, top, h, "Fuel area per class",
               "France, thousand km²", left=2.05, grid_axis="x")
    ax.barh([LABELS[c.removeprefix("fuel_")] for c in nat.index],
            nat.to_numpy(), color=CATEGORICAL[5], height=.68)
    ax.tick_params(axis="y", labelsize=10.5)
    return top + h


# --- 5. Population and roads -------------------------------------------------

def population_roads(fig, d, top):
    grid, cells, cd = d["grid"], d["cells"], d["cd"]
    top = section(fig, top, "5", "People: INSEE population, national roads",
                  "INSEE Filosofi 2019, 1 km squares; DGITM traffic (TMJA) "
                  "2019; Licence Ouverte")
    h = 4.6
    card(fig, 0, top, h, [
        ("Population", "Inhabitants of every inhabited 1 km square (2019). "
         "Columns: population, pop_density, inhabited_km2, sparse_km2 (1-50 "
         "inhabitants: scattered housing, the wildland-urban interface)."),
        ("Roads", "Motorways and national roads with their daily traffic "
         "(2019, last full year). Columns: road_km, motorway_km, "
         "road_traffic, road_dist. NaN in Corsica."),
        ("Time", "static: one value per cell."),
    ])
    pop = pd.read_parquet(INTERIM / "population_cell.parquet").set_index(
        "cell_id")
    v = per_cell(grid, pop["pop_density"])
    cell_map(fig, grid, cells, np.clip(v, 1, None), ramp("Purples"),
             LogNorm(1, np.nanpercentile(v, 99.5)), 1, top, h,
             "Population density", "inhabitants per km² of the cell's "
             "French land", "pop_density (log)", "both")

    n_years = LAST_YEAR - FIRST_YEAR + 1
    fd = cd.groupby("cell_id").size().reindex(pop.index, fill_value=0)
    fd = fd / n_years
    x = pop["pop_density"].clip(lower=1.)
    ax = chart(fig, 2, top, h, "Fire days against density",
               "each cell (grey), mean per density decile (line)",
               grid_axis="both")
    ax.scatter(x, fd, s=10, c=CELL_EDGE, linewidths=0)
    binned = pd.DataFrame({"x": x, "y": fd}).groupby(
        pd.qcut(x, 10), observed=True).agg(x=("x", "median"),
                                           y=("y", "mean"))
    ax.plot(binned["x"], binned["y"], color=FIRE, lw=2.5, marker="o",
            ms=8, mec="white", mew=2)
    ax.set_xscale("log")
    ax.set_yscale("symlog", linthresh=1., linscale=.6)
    ax.set_ylim(0, fd.max() * 1.3)
    ax.yaxis.set_major_formatter("{x:g}")
    ax.set_xlabel("inhabitants per km²", fontsize=11.5)
    ax.set_ylabel("fire days per year", fontsize=11.5)

    reader = shapefile.Reader(str(SHP), encoding="utf-8")
    lines = {True: [], False: []}
    for rec, shp in zip(reader.iterRecords(), reader.iterShapes()):
        pts = np.asarray(shp.points)
        bounds = list(shp.parts) + [len(pts)]
        lines[rec["route"].startswith("A")] += [
            pts[a:b] for a, b in zip(bounds[:-1], bounds[1:]) if b - a > 1]
    ax = map_axes(fig, 3, top, h, "National road network",
                  "motorways (thick) and national roads", foot=.2)
    ax.add_collection(PolyCollection(cells, facecolor=CELL_FILL,
                                     edgecolor=CELL_EDGE, linewidth=.3))
    ax.add_collection(LineCollection(lines[False], colors=ROAD,
                                     linewidths=.45, alpha=.7))
    ax.add_collection(LineCollection(lines[True], colors=ROAD,
                                     linewidths=1.))
    frame(ax, cells)

    roads = pd.read_parquet(INTERIM / "roads_cell.parquet").set_index(
        "cell_id")
    v = per_cell(grid, roads["road_traffic"])
    ax = cell_map(fig, grid, cells, np.where(v > 0, v, np.nan), ramp("Greys"),
                  LogNorm(10, np.nanpercentile(v, 99)), 4, top, h,
                  "Road traffic", "per cell; beige: no national road, "
                  "grey: Corsica (NaN)",
                  "road_traffic (thousand vehicle-km / day)", "both",
                  bad=CELL_FILL, override=(
                      np.isnan(per_cell(grid, roads["road_km"])), NAN_C))

    v = roads["road_dist"].dropna()
    ax = chart(fig, 5, top, h, "Distance to the nearest national road",
               "from the cell centre, per cell", grid_axis="y")
    ax.hist(v, bins=np.arange(0, v.max() + 2.5, 2.5), color=MUTED,
            rwidth=.85)
    ax.set_xlabel("road_dist (km)", fontsize=11.5)
    ax.set_ylabel("cells", fontsize=11.5)
    return top + h


# --- 6. Calendar and the assembled table ------------------------------------

def runs(flag, dates):
    """(start, length in days) of the runs of 1 in ``flag``."""
    f = np.r_[0, flag.astype(int), 0]
    edges = np.flatnonzero(np.diff(f))
    return [(dates[a], b - a) for a, b in zip(edges[::2], edges[1::2])]


def calendar_table(fig, d, top):
    cd = d["cd"]
    top = section(fig, top, "6", "Calendar, and the assembled table",
                  "Ministère de l'Éducation nationale school calendar, "
                  "A. Augusti compilation, public holidays")
    h = 4.75
    card(fig, 0, top, h, [
        ("Content", "School holidays per académie (zones A / B / C, "
         "Corsica), public holidays, bridge days, long weekends."),
        ("Space / time", "daily, the same for every cell; known in "
         "advance."),
        ("Columns", "9: holiday_pop_share (share of the population on "
         "school holiday), holiday_zone_a/b/c, summer_holiday, "
         "short_holiday, public_holiday, bridge_day, long_weekend."),
    ])
    cal = pd.read_parquet(INTERIM / "calendar_day.parquet")
    cal = cal[cal["date"].dt.year == CAL_YEAR].reset_index(drop=True)
    dates = cal["date"].to_numpy()
    rows = [("holiday_zone_a", "Zone A"), ("holiday_zone_b", "Zone B"),
            ("holiday_zone_c", "Zone C"), ("public_holiday",
                                           "Public holiday"),
            ("bridge_day", "Bridge day"), ("long_weekend", "Long weekend")]
    x, w = cx(1), span(2)
    titles(fig, x, top, w, f"School and public holidays, {CAL_YEAR}",
           "one bar per run of days; below: cells on fire per day, same "
           "days")
    ax = axes_in(fig, x + 1.4, top + .95, w - 1.5, 1.9)
    for i, (col, lab) in enumerate(rows):
        ax.broken_barh([(pd.Timestamp(s), pd.Timedelta(days=n))
                        for s, n in runs(cal[col].to_numpy(), dates)],
                       (i - .35, .7), facecolors=TEST_C)
    ax.set_yticks(range(len(rows)), [lab for _, lab in rows])
    ax.invert_yaxis()
    style_chart(ax, grid_axis="x")
    ax.tick_params(axis="x", labelbottom=False)
    ax2 = axes_in(fig, x + 1.4, top + 3.0, w - 1.5, 1.2)
    n = cd[cd["date"].dt.year == CAL_YEAR].groupby("date").size().reindex(
        cal["date"], fill_value=0)
    ax2.bar(n.index, n.to_numpy(), color=FIRE, width=1.)
    style_chart(ax2, grid_axis="x")
    ax2.set_ylabel("fire cells", fontsize=11)
    for a in (ax, ax2):
        a.set_xlim(pd.Timestamp(f"{CAL_YEAR}-01-01"),
                   pd.Timestamp(f"{CAL_YEAR}-12-31"))
        a.xaxis.set_major_locator(plt.matplotlib.dates.MonthLocator())
        a.xaxis.set_major_formatter(
            plt.matplotlib.dates.DateFormatter("%b"))

    # Splits.
    x, w = cx(3), span(3)
    titles(fig, x, top, w, "The assembled table: 112 columns per (cell, "
           "day), cut into three splits",
           "the platform trains once on all the training years; local "
           "cross-validation is optional")
    years = np.arange(FIRST_YEAR, LAST_YEAR + 1)
    fg = d["fg"]
    rate = fg.groupby(fg["date"].dt.year)["fire"].mean()
    ax = axes_in(fig, x, top + 1.0, w, .62)
    for y in years:
        test = y in TEST_YEARS
        ax.add_patch(Rectangle((y - .48, 0), .96, 1,
                               color=TEST_C if test else TRAIN_C, lw=0))
        lab = ("public" if y == TEST_YEARS[0] else "private") if test \
            else "train"
        ax.text(y, .66, str(y), ha="center", va="center", fontsize=12.5,
                color="white" if test else INK, fontweight="bold")
        ax.text(y, .27, f"{lab} {rate[y]:.2%}", ha="center", va="center",
                fontsize=10, color="white" if test else INK)
    ax.set_xlim(years[0] - .5, years[-1] + .5)
    ax.set_ylim(0, 1)
    ax.set_axis_off()
    text_in(fig, x, top + 1.7, "share of rows with fire = 1 under each "
            "year; 2025 labels are hidden from participants",
            fontsize=11, color=MUTED)

    groups = [
        ("Key", "cell_id, date, x, y, lon, lat", 6, "-"),
        ("Fire (target)", "fire; n_fires, area_m2 (outcomes)", 3, "daily"),
        ("Weather of the day", "t_max, rain, wind, rh, swi...", 15,
         "daily"),
        ("Antecedent weather", "rain_7d, days_since_rain, t_max_7d...", 7,
         "daily"),
        ("Vegetation", "ndvi_pct, nbr_pct, burnt_5y, vi_px...", 13,
         "16 days"),
        ("Calendar", "holiday_pop_share, public_holiday...", 9, "daily"),
        ("Land cover", "area_km2, lc_forest, lc_maquis...", 14, "static"),
        ("Forest types, species", "forest_conifer, sp_pine_aleppo...", 24,
         "static"),
        ("Fuel classes", "fuel_pine_maritime..., fuel_px", 16, "static"),
        ("Population, roads", "pop_density, sparse_km2, road_dist...", 8,
         "static"),
    ]
    y0, lh = top + 1.95, .24
    cols = (x, x + 2.75, x + w - 1.55, x + w - .05)
    for j, head in enumerate(("Group", "Examples", "Columns", "Changes")):
        fig.text(cols[j] / W, 1 - y0 / H, head, va="top",
                 ha="right" if j >= 2 else "left", fontsize=11,
                 color=MUTED, fontweight="bold")
    for i, (g, ex, n, freq) in enumerate(groups):
        y = y0 + (i + 1) * lh
        if i % 2 == 0:
            fig.patches.append(Rectangle(
                (x / W, 1 - (y + lh - .04) / H), w / W, lh / H,
                transform=fig.transFigure, color=CARD_BG, lw=0, zorder=-1))
        for j, s in enumerate((g, ex, str(n), freq)):
            fig.text(cols[j] / W, 1 - y / H, s, va="top",
                     ha="right" if j >= 2 else "left", fontsize=11.5,
                     color=INK)
    return top + h


# --- 7. One cell, pixel by pixel --------------------------------------------

def runs_of(mask, min_len):
    """(start, end) of the runs of True in ``mask`` of ``min_len`` or more."""
    idx = np.flatnonzero(mask)
    parts = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    return [(q[0], q[-1] + 1) for q in parts if len(q) >= min_len]


def panel_boxes(img):
    """{(row, col): (x0, y0, x1, y1, y2)} px of the 4 x 4 panels of a
    plot_cell_pixels.py figure: the map is (x0, y0)-(x1, y1), its legend
    (or colour bar) ends at y2; titles left out. The maps are the long
    runs of nearly non-white rows and columns; a legend ends at a blank
    gap, or above the next row's titles."""
    ink = img[..., :3].mean(axis=-1) < .96
    h, w = ink.shape
    s = w / 2089                          # scale against the 120 dpi figure
    ys = runs_of(ink[:, :w // 4].mean(axis=1) > .85, w // 8)
    xs = runs_of(ink[ys[0][0]:ys[0][1]].mean(axis=0) > .9, w // 8)
    assert len(ys) == len(xs) == 4, (ys, xs)
    boxes = {}
    for r, (ya, yb) in enumerate(ys):
        limit = ys[r + 1][0] - int(40 * s) if r < 3 else h
        for c, (xa, xb) in enumerate(xs):
            end, gap = yb, 0
            for i, v in enumerate(ink[yb:limit, xa:xb].any(axis=1)):
                if v:
                    end, gap = yb + i + 1, 0
                elif (gap := gap + 1) > 25 * s:
                    break
            boxes[r, c] = (xa, ya, xb, yb, end)
    return boxes


def cell_pixels(fig, d, top):
    day, cell, _ = CELL_VIEW
    g = d["grid"].set_index("cell_id").loc[cell]
    comp = composite_of(day, bv.composites())
    end = comp + pd.Timedelta(days=15)
    fuel_px = pd.read_parquet(INTERIM / "fuel_cell.parquet").set_index(
        "cell_id").loc[cell, "fuel_px"]
    top = section(fig, top, "7", "Inside one cell: what the vegetation "
                  f"columns see (Landes, Arcachon, {day:%d %B %Y})",
                  f"cell {cell}, {g['lat']:.2f}° N {-g['lon']:.2f}° W; "
                  "panels of plot_cell_pixels.py")
    img = plt.imread(VIEW_PNG)
    boxes = panel_boxes(img)
    pw = (span(NCOL) - 3 * GAP) / 4
    rows = [
        [((1, 0), "Sentinel-2 + Corine Land Cover",
          f"Sentinel-2 true colour, 10 m, {day:%d %b %Y} (context only, "
          "not in the data); CLC 2018 at 45 % opacity"),
         ((1, 1), "Sentinel-2 + BD Forêt vegetation type",
          "TFV_G11, at 45 % opacity; not drawn: not in BD Forêt"),
         ((1, 2), "Sentinel-2 + BD Forêt dominant species",
          "ESSENCE: a species covering ≥ 75 % of the canopy; not drawn: "
          "not in BD Forêt"),
         ((2, 1), "Fuel class of the fuel pixels (250 m)",
          "MODIS pixels with one fuel class on ≥ 75 % of their area: the "
          "only pixels the vegetation columns use")],
        [((3, 0), "Observed MODIS NDVI",
          f"composite {comp:%d %b}-{end:%d %b %Y}, the one the rows of "
          f"{day:%d %b} use; every pixel"),
         ((2, 3), "Status of each 250 m pixel",
          "does the pixel enter the features of the cell, and if not, why"),
         ((3, 2), "NDVI class percentile",
          "of each usable fuel pixel, as the features use it; black: not "
          "fuel"),
         None],
    ]
    for row in rows:
        used = []
        for i, item in enumerate(row):
            if item is None:
                continue
            (r, c), title, sub = item
            x0, y0, x1, _, y1 = boxes[r, c]
            x, h_img = M + i * (pw + GAP), pw * (y1 - y0) / (x1 - x0)
            titles(fig, x, top, pw, title, sub)
            ax = axes_in(fig, x, top + .95, pw, h_img)
            ax.imshow(img[y0:y1, x0:x1], interpolation="none")
            ax.set_axis_off()
            used.append(.95 + h_img)
        h_row = max(used)
        if row[-1] is None:
            card(fig, 0, top, h_row, [
                ("Fuel pixel", "A 250 m MODIS pixel that one of the 14 BD "
                 "Forêt fuel classes covers at 75 % or more. The vegetation "
                 "columns use these pixels only: 1.73 million in France, "
                 f"{fuel_px:,} in this cell (fuel_px)."),
                ("Usable", "Its quality flag is good (no cloud, snow or "
                 "shadow), its bands are present and it has not burnt in "
                 "the last 5 years. Otherwise it takes its value of the "
                 "previous composite, if usable there (vi_prev_share)."),
                ("Class percentile", "pct = (#{r < v} + ½ #{r = v}) / #{r}, "
                 "where v is the pixel's NDVI (or NBR), corrected for the "
                 "rest of the pixel, and r runs over every value of its "
                 "fuel class, all of France, all the composites of the "
                 "training years. 0 = the lowest value ever seen for the "
                 "class, 1 = the highest."),
                ("In the table", "ndvi_pct: mean pct of the cell's usable "
                 "fuel pixels; ndvi_pct_p10: their 10th percentile; "
                 "ndvi_extreme: share below 0.1. Same for the NBR (nbr_*)."),
                ("Reading it", "a low pct means dry in summer, but leafless "
                 "or dormant in winter: read it with the date."),
            ], x=M + 3 * (pw + GAP), w=pw, fontsize=16.5)
        top += h_row + .35
    return top - .35


def footer(fig, top):
    text_in(fig, M, top + .2,
            "Built by pipeline/plot_poster.py from data/processed/"
            "firegrid.parquet (GitHub release data-v2). Every column: "
            "DATA.md. Model guide: CONTRIBUTING.md.",
            fontsize=13, color=MUTED)


def draw(blocks, d, height, top=0.):
    """A new figure ``height`` inches tall holding ``blocks`` from ``top``
    down: -> (figure, bottom of the last block)."""
    global H
    H = height
    fig = plt.figure(figsize=(W, H))
    for block in blocks:
        top = (header(fig, d) if block is header
               else block(fig, d, top + SEC_GAP))
        print(f"{block.__name__}: down to {top:.2f} in")
    return fig, top


# Pages of the multi-page version: (title, blocks).
PAGES = [("The target", (header, bdiff)),
         ("Weather, vegetation, land cover", (weather, modis,
                                              landcover_forest)),
         ("People, calendar, the table", (population_roads,
                                          calendar_table)),
         ("One cell, pixel by pixel", (cell_pixels,))]


def main():
    d = load()
    fig, top = draw([b for _, blocks in PAGES for b in blocks], d, POSTER_H)
    footer(fig, top)
    page = Bbox([[0, H - top - .8], [W, H]])
    print(f"page {W * 25.4:.0f} x {(top + .8) * 25.4:.0f} mm")
    out = PROCESSED / "data_poster.pdf"
    fig.savefig(out, dpi=PDF_DPI, facecolor="white", bbox_inches=page)
    fig.savefig(out.with_suffix(".png"), dpi=PNG_DPI, facecolor="white",
                bbox_inches=page)
    plt.close(fig)
    print(f"-> {out}")

    out = PROCESSED / "data_poster_pages.pdf"
    with PdfPages(out) as pdf:
        for i, (title, blocks) in enumerate(PAGES, 1):
            fig, top = draw(blocks, d, PAGE_H, .9 - SEC_GAP)
            if i > 1:
                text_in(fig, M, .35, "Forest fire prediction: the data",
                        fontsize=15, color=MUTED, fontweight="bold")
            fig.text((W - M) / W, 1 - .35 / H, f"{title}  ·  {i} / "
                     f"{len(PAGES)}", va="top", ha="right", fontsize=15,
                     color=MUTED)
            footer(fig, PAGE_H - .6)
            if top > PAGE_H - .6:
                print(f"warning: page {i} overflows by "
                      f"{top - PAGE_H + .6:.2f} in")
            pdf.savefig(fig, dpi=PDF_DPI, facecolor="white")
            plt.close(fig)
    print(f"{len(PAGES)} pages of {W * 25.4:.0f} x {PAGE_H * 25.4:.0f} mm "
          f"-> {out}")


if __name__ == "__main__":
    main()
