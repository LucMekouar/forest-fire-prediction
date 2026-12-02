"""Build the 25 km grid and the weights of the SIM2 8 km points.

Fires are only recorded in France (BDIFF), so a cell is its French land:
every feature reads French land only. The candidate cells are the 25 km
squares (Lambert-93) holding at least one SIM2 point; ``cell_id`` numbers
them all, so it has gaps but does not depend on the filter below. A
square is kept when it holds:

- at least MIN_BURNABLE km² of French land that can burn (Corine,
  ``build_landcover.BURNABLE``: crops, forest, grassland, heath...; not
  urban areas, water, rock...);
- at least one French commune centroid: a fire is located at its commune
  centroid, so a square without any could never have a fire.

This drops the slivers of France at the borders and on the coast.

Weather: each French land pixel of a cell (Corine, ``LAND``, sampled every
STEP pixels of 100 m) takes the nearest SIM2 point; a SIM2 point weighs, in
a cell, the land area it is nearest to. SIM2 also covers land beyond the
borders: those points only count for the French land nearest to them.

Writes ``data/interim/grid.parquet`` (one row per cell),
``data/interim/sim2_weights.parquet`` (SIM2 point, cell, weight in km²)
and the Corine raster cache (``build_landcover.RASTER``).
"""

import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy.spatial import cKDTree

from build_fires import load_centroids
from build_landcover import (BURNABLE, RES, area_counts, build_raster,
                             land_points, load_raster)
from common import (CELL_SIZE, CRS_L93, CRS_SIM2, FIRST_YEAR, INTERIM,
                    cell_index, sim2_file)

MIN_BURNABLE = 50.  # km2 of burnable French land in a kept cell
STEP = 2            # land sampled every STEP x STEP Corine pixels (200 m)


def candidates():
    """SIM2 points (``x``, ``y``, ``ix``, ``iy`` in Lambert-93) and the
    candidate squares: ``cell_id``, ``ix``, ``iy``, ``n_sim2_points``,
    ``n_communes``."""
    pts = pd.read_csv(sim2_file(FIRST_YEAR), sep=";",
                      usecols=["LAMBX", "LAMBY"]).drop_duplicates()
    to_l93 = Transformer.from_crs(CRS_SIM2, CRS_L93, always_xy=True)
    pts["x"], pts["y"] = to_l93.transform(pts["LAMBX"].to_numpy() * 100.,
                                          pts["LAMBY"].to_numpy() * 100.)
    pts["ix"], pts["iy"] = cell_index(pts["x"], pts["y"])

    grid = (pts.groupby(["ix", "iy"]).size().rename("n_sim2_points")
            .reset_index().sort_values(["iy", "ix"], ascending=[False, True])
            .reset_index(drop=True))
    grid.insert(0, "cell_id", np.arange(len(grid)))

    com = load_centroids()
    to_l93_wgs = Transformer.from_crs("EPSG:4326", CRS_L93, always_xy=True)
    cx, cy = to_l93_wgs.transform(com["lon"].to_numpy(),
                                  com["lat"].to_numpy())
    com["ix"], com["iy"] = cell_index(cx, cy)
    n_com = com.groupby(["ix", "iy"]).size().rename("n_communes")
    grid = grid.join(n_com, on=["ix", "iy"])
    grid["n_communes"] = grid["n_communes"].fillna(0).astype(int)
    return pts, grid


def burnable_km2(counts):
    """Burnable French land (km2) per square (``ix``, ``iy``) from
    ``build_landcover.area_counts``."""
    return (counts[counts["code"].isin(BURNABLE)]
            .groupby(["ix", "iy"])["n"].sum() * RES ** 2 / 1e6
            ).rename("burnable_km2")


def main():
    pts, grid = candidates()
    build_raster(grid)
    counts = area_counts(*load_raster())
    grid = grid.join(burnable_km2(counts), on=["ix", "iy"])
    grid["burnable_km2"] = grid["burnable_km2"].fillna(0.)

    keep = (grid["burnable_km2"] >= MIN_BURNABLE) & (grid["n_communes"] > 0)
    drop = grid[~keep]
    print(f"{len(grid)} squares with a SIM2 point; dropping {len(drop)}: "
          f"{(drop['n_communes'] == 0).sum()} without a commune centroid, "
          f"{(drop['burnable_km2'] < MIN_BURNABLE).sum()} with < "
          f"{MIN_BURNABLE:.0f} km2 burnable; burnable land dropped: "
          f"{drop['burnable_km2'].sum():.0f} km2 of "
          f"{grid['burnable_km2'].sum():.0f}")
    out = counts[counts["code"].isin(BURNABLE)].merge(
        grid[["ix", "iy"]], on=["ix", "iy"], how="left", indicator=True)
    print(f"burnable land outside every SIM2 square: "
          f"{out.loc[out['_merge'] == 'left_only', 'n'].sum() / 100:.0f} "
          "km2")
    grid = grid[keep].reset_index(drop=True)
    grid["x"] = (grid["ix"] + .5) * CELL_SIZE
    grid["y"] = (grid["iy"] + .5) * CELL_SIZE
    to_wgs = Transformer.from_crs(CRS_L93, "EPSG:4326", always_xy=True)
    grid["lon"], grid["lat"] = to_wgs.transform(grid["x"], grid["y"])

    # SIM2 weights: French land area of each cell nearest to each point.
    lx, ly, lcell = land_points(grid, STEP)
    dist, k = cKDTree(pts[["x", "y"]].to_numpy()).query(
        np.column_stack([lx, ly]), workers=-1)
    w = (pd.DataFrame({"k": k, "cell_id": lcell})
         .groupby(["k", "cell_id"]).size()
         .rename("weight").reset_index())
    w["weight"] *= (STEP * RES) ** 2 / 1e6
    w["LAMBX"] = pts["LAMBX"].to_numpy()[w["k"]]
    w["LAMBY"] = pts["LAMBY"].to_numpy()[w["k"]]
    w = w[["LAMBX", "LAMBY", "cell_id", "weight"]]
    print(f"SIM2 weights: {len(w)} (point, cell) pairs, "
          f"{len(np.unique(k))} points; land farthest from its point: "
          f"{dist.max() / 1e3:.1f} km")

    INTERIM.mkdir(parents=True, exist_ok=True)
    grid = grid.drop(columns="burnable_km2")
    grid.to_parquet(INTERIM / "grid.parquet", index=False)
    w.to_parquet(INTERIM / "sim2_weights.parquet", index=False)
    print(f"{len(grid)} cells of {CELL_SIZE // 1000} km; "
          f"lon {grid['lon'].min():.2f}..{grid['lon'].max():.2f}, "
          f"lat {grid['lat'].min():.2f}..{grid['lat'].max():.2f}")


if __name__ == "__main__":
    main()
