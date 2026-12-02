"""Corine Land Cover 2018 -> static land-cover areas per cell.

Source: CORINE Land Cover 2018 (Copernicus Land Monitoring Service, produced
for France by SDES and IGN), raster version V2020_20u1, 100 m, metropolitan
France, distributed by IGN on the Géoplateforme
(https://data.geopf.fr/telechargement/resource/CORINELANDCOVER), Licence
Ouverte. The raster comes in WGS84; ``build_grid.py`` reprojects it
(nearest neighbour) onto a 100 m Lambert-93 grid aligned on the 25 km
cells, 250 x 250 pixels per cell, and caches it (``RASTER``). It covers
France only: foreign land is outside its coverage, so every area below is
French.

Per cell, in km² (the fire risk of a cell adds up over its land, so the
model gets areas, not shares of the 625 km² square):

- ``area_km2``: French land, i.e. every class but water bodies (5xx: rivers,
  lakes, lagoons, estuaries, sea); wetlands included;
- ``burnable_km2``: land that can burn (BURNABLE): agriculture (2xx),
  forest, grassland, heath, shrub, maquis (311-324), sparse vegetation
  (333), burnt areas (334), inland marshes, peat bogs (411, 412) and salt
  marshes (421); not artificial surfaces (1xx), beaches and dunes (331),
  bare rock (332), glaciers (335), salines (422), intertidal flats (423);
- ``lc_urban``: artificial surfaces (1xx);
- ``lc_crops``: arable land and annual crops (211-213, 241, 242);
- ``lc_vine_orchard``: vineyards, orchards, olive groves (221-223);
- ``lc_pasture``: pastures (231);
- ``lc_agri_natural``: agriculture mixed with natural vegetation,
  agro-forestry (243, 244);
- ``lc_forest``: broad-leaved, coniferous and mixed forest (311-313);
- ``lc_grassland``: natural grassland (321);
- ``lc_shrub``: moors, heathland, transitional woodland-shrub (322, 324);
- ``lc_maquis``: sclerophyllous vegetation, i.e. maquis and garrigue (323);
- ``lc_sparse``: beaches, rocks, sparse vegetation, burnt areas, glaciers
  (331-335);
- ``lc_wetland``: inland and coastal wetlands (4xx);
- ``lc_water``: inland water bodies (511, 512, 521, 522), not part of
  ``area_km2``; Corine also maps the Swiss half of Lake Geneva.

The ``lc_*`` groups but ``lc_water`` sum to ``area_km2``.

    python pipeline/build_landcover.py   # after build_grid.py

Writes ``data/interim/landcover_cell.parquet``.
"""

import time

import numpy as np
import pandas as pd
import py7zr
import rasterio
import requests
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

from common import CELL_SIZE, CRS_L93, INTERIM, LANDCOVER_DIR, cell_index

NAME = "CLC_1-0__TIF_WGS84G_FXX_2018-01-01"
URL = ("https://data.geopf.fr/telechargement/download/CORINELANDCOVER/"
       f"{NAME}/{NAME}.7z")
TIF = (LANDCOVER_DIR / NAME / "U2018_CLC2018_V2020_20u1"
       / "U2018_CLC2018_V2020_20u1.tif")
RES = 100  # m, the CLC resolution
NODATA = -128
# Corine on the 100 m Lambert-93 grid of the cells (build_grid.py).
RASTER = INTERIM / "clc_l93.npz"

# Raster value v (1..44) is the CLC level-3 code CODES[v - 1].
CODES = [111, 112, 121, 122, 123, 124, 131, 132, 133, 141, 142,
         211, 212, 213, 221, 222, 223, 231, 241, 242, 243, 244,
         311, 312, 313, 321, 322, 323, 324, 331, 332, 333, 334, 335,
         411, 412, 421, 422, 423, 511, 512, 521, 522, 523]
GROUPS = {
    "lc_urban": range(100, 200),
    "lc_crops": [211, 212, 213, 241, 242],
    "lc_vine_orchard": [221, 222, 223],
    "lc_pasture": [231],
    "lc_agri_natural": [243, 244],
    "lc_forest": [311, 312, 313],
    "lc_grassland": [321],
    "lc_shrub": [322, 324],
    "lc_maquis": [323],
    "lc_sparse": range(331, 336),
    "lc_wetland": range(400, 500),
    "lc_water": [511, 512, 521, 522],
}
SEA = 523
LAND = range(100, 500)  # French land: every class but water bodies
BURNABLE = [*range(200, 300), *range(311, 325), 333, 334, 411, 412, 421]


def get(url, tries=8, **kwargs):
    """``requests.get``, retried with backoff when the Géoplateforme
    rate-limits (429) or fails (5xx)."""
    for k in range(tries):
        r = requests.get(url, timeout=300, **kwargs)
        if r.status_code != 429 and r.status_code < 500:
            break
        r.close()
        time.sleep(float(r.headers.get("Retry-After", 2 ** k)))
    r.raise_for_status()
    return r


def download(url, path, tries=8):
    """Download ``url`` to ``path`` (streamed) unless it exists.

    A dropped connection resumes from the ``.part`` file (HTTP Range).
    """
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    for k in range(tries):
        done = tmp.stat().st_size if tmp.exists() else 0
        headers = {"Range": f"bytes={done}-"} if done else {}
        try:
            with get(url, stream=True, headers=headers) as r:
                if r.status_code == 416:  # nothing left to fetch
                    break
                mode = "ab" if r.status_code == 206 else "wb"
                with open(tmp, mode) as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            break
        except (requests.ConnectionError,
                requests.exceptions.ChunkedEncodingError) as e:
            if k == tries - 1:
                raise
            print(f"  {path.name}: {type(e).__name__}, resuming", flush=True)
            time.sleep(2 ** k)
    tmp.replace(path)


def grid_frame(grid, res):
    """Top-left corner (m) and shape of a ``res`` m raster over the grid."""
    x0 = grid["ix"].min() * CELL_SIZE
    ytop = (grid["iy"].max() + 1) * CELL_SIZE
    per = CELL_SIZE // res
    shape = ((grid["iy"].max() - grid["iy"].min() + 1) * per,
             (grid["ix"].max() - grid["ix"].min() + 1) * per)
    return x0, ytop, shape


def cell_counts(a, x0, ytop, res, nvals):
    """Pixel counts per (cell, value) of a raster aligned on the cells.

    ``a`` holds integers in 0..nvals-1, its top-left corner is (x0, ytop) in
    Lambert-93 (multiples of CELL_SIZE) and its pixels are ``res`` m; its
    shape is a multiple of CELL_SIZE / res. Returns ``ix``, ``iy``,
    ``value``, ``n`` (non-zero counts only).
    """
    per = CELL_SIZE // res
    ncy, ncx = a.shape[0] // per, a.shape[1] // per
    col_cell = np.repeat(np.arange(ncx), per)[None, :] * nvals
    n = np.empty((ncy, ncx, nvals), dtype=np.int64)
    for k in range(ncy):
        key = col_cell + a[k * per:(k + 1) * per].astype(np.int64)
        n[k] = np.bincount(key.ravel(),
                           minlength=ncx * nvals).reshape(ncx, nvals)
    k, j, v = np.nonzero(n)
    return pd.DataFrame({"ix": x0 // CELL_SIZE + j,
                         "iy": ytop // CELL_SIZE - 1 - k,
                         "value": v, "n": n[k, j, v]})


def in_codes(codes):
    """Boolean lookup table: raster value (0..44) -> its code is in
    ``codes`` (value 0, outside the coverage, never is)."""
    return np.isin(np.r_[0, CODES], list(codes)) & (np.arange(45) > 0)


def build_raster(squares):
    """Reproject Corine onto the 100 m Lambert-93 grid of the 25 km
    ``squares`` (``ix``, ``iy``) and cache it in RASTER: raster values
    1..44 (code CODES[v - 1]), 0 outside the coverage."""
    archive = LANDCOVER_DIR / f"{NAME}.7z"
    download(URL, archive)
    if not TIF.exists():
        with py7zr.SevenZipFile(archive) as z:
            z.extractall(LANDCOVER_DIR)
    x0, ytop, shape = grid_frame(squares, RES)
    dst = np.full(shape, NODATA, dtype=np.int8)
    with rasterio.open(TIF) as src:
        reproject(source=rasterio.band(src, 1), destination=dst,
                  src_nodata=NODATA, dst_nodata=NODATA,
                  dst_transform=from_origin(x0, ytop, RES, RES),
                  dst_crs=CRS_L93, resampling=Resampling.nearest)
    dst[dst == NODATA] = 0
    INTERIM.mkdir(parents=True, exist_ok=True)
    np.savez(RASTER, v=dst, x0=x0, ytop=ytop)


def load_raster():
    """The cached Corine raster: values, top-left corner (m)."""
    with np.load(RASTER) as z:
        return z["v"], int(z["x0"]), int(z["ytop"])


def area_counts(v, x0, ytop):
    """Pixel counts per (ix, iy, Corine code), ``code`` 0 outside."""
    counts = cell_counts(v, x0, ytop, RES, len(CODES) + 1)
    counts["code"] = np.r_[0, CODES][counts["value"]]
    return counts


def land_points(grid, step):
    """Centres (Lambert-93, m) and ``cell_id`` of the French land pixels
    (LAND) of the grid's cells, one pixel in ``step`` x ``step``; each
    stands for ``(step * RES) ** 2`` m2."""
    v, x0, ytop = load_raster()
    sub = v[step // 2::step, step // 2::step]
    rows, cols = np.nonzero(in_codes(LAND)[sub])
    x = x0 + (cols * step + step // 2 + .5) * RES
    y = ytop - (rows * step + step // 2 + .5) * RES
    ix, iy = cell_index(x, y)
    lookup = pd.Series(grid["cell_id"].to_numpy(),
                       index=pd.MultiIndex.from_arrays([grid["ix"],
                                                        grid["iy"]]))
    cell = lookup.reindex(pd.MultiIndex.from_arrays([ix, iy])).to_numpy()
    keep = ~np.isnan(cell)
    return x[keep], y[keep], cell[keep].astype("int64")


def main():
    grid = pd.read_parquet(INTERIM / "grid.parquet")
    counts = area_counts(*load_raster())
    counts = counts.merge(grid[["ix", "iy", "cell_id"]], on=["ix", "iy"])
    per_code = counts.pivot_table(index="cell_id", columns="code",
                                  values="n", aggfunc="sum", fill_value=0)
    km2 = per_code * RES ** 2 / 1e6
    lc = pd.DataFrame(index=km2.index)
    lc["area_km2"] = km2[km2.columns.intersection(LAND)].sum(axis=1)
    lc["burnable_km2"] = km2[km2.columns.intersection(BURNABLE)].sum(axis=1)
    for name, codes in GROUPS.items():
        lc[name] = km2[km2.columns.intersection(codes)].sum(axis=1)
    lc = grid[["cell_id"]].join(lc, on="cell_id").fillna(0.)
    features = lc.columns.drop("cell_id")
    lc = lc.astype({f: "float32" for f in features})

    INTERIM.mkdir(parents=True, exist_ok=True)
    lc.to_parquet(INTERIM / "landcover_cell.parquet", index=False)
    print(f"{len(lc)} cells; mean km2 per cell:")
    print(lc[features].mean().round(2).to_string())


if __name__ == "__main__":
    main()
