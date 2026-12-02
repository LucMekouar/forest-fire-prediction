# Methods: how every column is computed

[DATA.md](DATA.md) says what each column of `firegrid.parquet` means. This
document says how it is computed, source by source, in enough detail to
rebuild the table from the raw data without the code. Each step is first
described in words; a formula follows where it removes an ambiguity. Every
threshold is listed with its location in the code in
[Parameters](#parameters).

Contents:

0. [Conventions](#0-conventions)
1. [Grid: SIM2 points, Corine, commune centres](#1-grid)
2. [Fire label: BDIFF](#2-fire-label-bdiff)
3. [Weather: Météo-France SIM2](#3-weather-météo-france-sim2)
4. [Land cover: Corine Land Cover 2018](#4-land-cover-corine-land-cover-2018)
5. [Roads: DGITM national network traffic](#5-roads-dgitm-national-network-traffic)
6. [Population: INSEE Filosofi 1 km grid](#6-population-insee-filosofi-1-km-grid)
7. [Forest types and species: IGN BD Forêt v2](#7-forest-types-and-species-ign-bd-forêt-v2)
8. [Fuel classes: BD Forêt on the MODIS grid](#8-fuel-classes-bd-forêt-on-the-modis-grid)
9. [Vegetation: MODIS MOD13Q1](#9-vegetation-modis-mod13q1)
10. [Calendar: school and public holidays](#10-calendar-school-and-public-holidays)
11. [Assembly and splits](#11-assembly-and-splits)

## 0. Conventions

**Period.** The table has one row per (cell, day) for every day from
2015-01-01 to 2025-12-31. Quantities that look back in time also read
2014: SIM2 from 2014-01-01, MODIS from the composite starting 2014-11-01.

**Coordinates.** Everything is computed in Lambert-93 (EPSG:2154), in
metres, unless stated otherwise. The other systems are converted to it with
the standard PROJ transformations: SIM2's Lambert II étendu (EPSG:27572;
SIM2 gives its coordinates in hectometres, multiply them by 100), WGS84
(EPSG:4326), ETRS89-LAEA (EPSG:3035) and the MODIS sinusoidal projection.

**Squares and cells.** The Lambert-93 plane is tiled with 25 km squares
whose corners have coordinates that are multiples of 25 km. A square is
named by its integer indices $(i_x, i_y)$: with $L = 25\,000$ m, the point
$(x, y)$ lies in the square
$(i_x, i_y) = \left(\lfloor x / L \rfloor, \lfloor y / L \rfloor\right)$.
A **cell** is one of the squares kept in [§1](#1-grid). When an object (a
fire, a road piece, a population square...) "goes to the cell holding
point $P$", it is attached to the square containing $P$ if that square is
a cell, and dropped otherwise.

**Corine grid $C$.** The Corine Land Cover 2018 raster (§4) resampled by
nearest neighbour onto a 100 m Lambert-93 grid whose pixel edges are
multiples of 100 m. Each square is then exactly $250 \times 250$ pixels of
0.01 km². A pixel of $C$ holds a Corine level-3 code, or nothing outside
Corine's coverage (the sea beyond the coast, foreign land). A **French land
pixel** has a code in 111-423, i.e. any class but water bodies (5xx).

**Land sample $\Lambda^{(k)}$.** To average a quantity over the French land
of a cell, the land is sampled on a regular sub-grid of $C$, one pixel in
$k \times k$. Concretely, $C$ is cut into blocks of $k \times k$ pixels
starting from its north-west corner (a square corner; 250 is a multiple of
$k$, so no block straddles two squares). In each block, the pixel
$\lfloor k/2 \rfloor$ rows south and $\lfloor k/2 \rfloor$ columns east of
the block's north-west pixel is kept if it is a French land pixel (for
$k = 5$, the central pixel). Its centre is a sample point; it stands for
the $(100\,k)^2$ m² of its block and belongs to the cell holding it.
$\Lambda^{(k)}_i$ denotes the sample points of cell $i$.

**Quantiles.** The $q$-quantile of $n$ values interpolates linearly between
the two values whose ranks surround $q\,(n - 1)$. With the values sorted as
$v_{(0)} \le \dots \le v_{(n-1)}$ and $h = q\,(n - 1)$:

$$
Q_q = v_{(\lfloor h \rfloor)} + \left(h - \lfloor h \rfloor\right)\left(v_{(\lfloor h \rfloor + 1)} - v_{(\lfloor h \rfloor)}\right).
$$

The median is $Q_{0.5}$.

**Labels.** BD Forêt labels are compared after normalisation: lower case,
accents removed, runs of spaces collapsed to one ("Forêt fermée conifères"
→ "foret fermee coniferes").

**Notation.** $\lvert E \rvert$ is the number of elements of a set $E$, and
$\mathbb{1}[\cdot]$ is 1 when the condition holds, else 0.

## 1. Grid

Inputs:

- the SIM2 points (§3): the distinct (LAMBX, LAMBY) pairs of the 2015 SIM2
  file, converted to Lambert-93;
- the Corine grid $C$ (§4);
- the **commune centres**: the `centre` point of every current commune
  and of every delegated or associated commune (merged communes that
  remain as such), from geo.api.gouv.fr. When an INSEE code is in both
  lists, the current commune's centre is used.

Steps:

1. **Candidate squares.** Every square holding at least one SIM2 point is a
   candidate. `cell_id` numbers the candidates $0, 1, 2, \dots$ from north
   to south ($i_y$ decreasing), and from west to east within a row ($i_x$
   increasing). The numbering is done before step 3, so the kept cells
   have gaps in `cell_id`.
2. **Burnable land and communes.** For each candidate, measure its burnable
   area: the number of pixels of $C$ in the square whose Corine code is
   burnable (211-244, 311-324, 333, 334, 411, 412, 421; see §4), times
   0.01 km². Count also the commune centres in the square.
3. **Filter.** Keep the squares with at least 50 km² of burnable land
   **and** at least one commune centre (a fire is located at a commune
   centre, §2, so a square without one could never have a fire). This
   leaves 949 cells.

| Column | Value |
|---|---|
| `cell_id` | number from step 1 |
| `x`, `y` | centre of the square, $\left((i_x + \tfrac12) L,\ (i_y + \tfrac12) L\right)$, in km |
| `lon`, `lat` | the same centre in WGS84 (degrees) |

The centre may lie abroad or at sea.

**SIM2 weights** (used in §3). The weight of a SIM2 point in a cell is the
area of the cell's French land that is closer to this point than to any
other SIM2 point. It is measured on the land sample $\Lambda^{(2)}$: each
sample point (one per 200 m × 200 m of French land) is assigned to its
nearest SIM2 point (Euclidean distance in Lambert-93), searched among
**all** SIM2 points, including those abroad or in dropped squares. Each
sample point adds 0.04 km² to the weight of its SIM2 point in its cell:

$$
w_{k,i} = 0.04\ \mathrm{km^2} \times \text{(number of sample points of cell } i \text{ whose nearest SIM2 point is } k).
$$

A SIM2 point gets a weight in every cell where it is the nearest point to
some of the land, and no weight elsewhere; a SIM2 point abroad thus only
counts for the French land next to it.

## 2. Fire label: BDIFF

Input: the BDIFF export (Base de Données sur les Incendies de Forêts en
France), one row per fire, with its département, the INSEE code of its
commune, the date and time of the first alert and the area burned (m²).

1. Drop the overseas départements (code starting with 97).
2. The **day** of a fire is the calendar date of its first alert, as
   recorded (French local time).
3. Locate the fire at the centre of its commune (same commune centres as
   §1). Fires whose INSEE code has no centre are dropped.
4. The fire goes to the cell holding that centre; fires in no cell
   (dropped squares, small islands) are dropped.

Per cell and day:

| Column | Value |
|---|---|
| `n_fires` | number of fires of the cell that day (the target) |
| `area_m2` | sum of their burned areas, a missing area counting 0 |
| `fire` | 1 if `n_fires` > 0, else 0 |

All three are 0 for a (cell, day) without fire.

## 3. Weather: Météo-France SIM2

Input: SIM2 ("Données changement climatique - SIM quotidienne"), one value
per SIM2 point (8 km grid, which also covers land beyond the borders) and
day, 2014-2025. The files must have no missing value.

| Column | SIM2 variable | Unit |
|---|---|---|
| `t_mean` | `T` | °C |
| `t_min` | `TINF_H` | °C |
| `t_max` | `TSUP_H` | °C |
| `rain` | `PRELIQ` | mm |
| `snow` | `PRENEI` | mm |
| `wind` | `FF` | m/s |
| `rh` | `HU` | % |
| `q` | `Q` | g/kg |
| `sw_rad` | `SSI` | J/cm² |
| `lw_rad` | `DLI` | J/cm² |
| `etp` | `ETP` | mm |
| `evap` | `EVAP` | mm |
| `swi` | `SWI` | - |
| `wg_root` | `WG_RACINE` | - |
| `snow_depth` | `HTEURNEIGE` | m |

**Weather of the day.** The value of a cell is the average over its French
land, where each piece of land takes the value of its nearest SIM2 point.
In practice this is a weighted mean of the SIM2 points, each weighted by
the area of land of the cell nearest to it (its weight $w_{k,i}$ from §1).
Each variable is averaged separately, day by day: for SIM2 point $k$ with
value $v_k(d)$ on day $d$,

$$
v_i(d) = \frac{\sum_k w_{k,i}\, v_k(d)}{\sum_k w_{k,i}} ,
$$

the sums running over the SIM2 points with a weight in cell $i$ (the
denominator is the French land area of the cell, up to the 200 m
sampling). For example, a cell whose land is 70 % nearest to point $a$ and
30 % nearest to point $b$ gets $0.7\, v_a + 0.3\, v_b$.

**Antecedent weather.** Computed from the cell series above (which start
on 2014-01-01), using only the days strictly before the row's day $d$:

| Column | Value |
|---|---|
| `rain_3d`, `rain_7d`, `rain_30d` | total cell `rain` of the 3, 7 or 30 days before $d$, i.e. days $d-n$ to $d-1$ (mm) |
| `days_since_rain` | number of days back to the most recent day before $d$ with a cell `rain` ≥ 1 mm (1 if it was the day before); NaN if there is none since 2014-01-01 |
| `t_max_7d` | mean of the cell `t_max` over days $d-7$ to $d-1$ |
| `rh_7d` | mean of the cell `rh` over days $d-7$ to $d-1$ |
| `swi_prev` | cell `swi` of day $d-1$ |

The 1 mm threshold applies to the cell mean, not to individual SIM2 points.

## 4. Land cover: Corine Land Cover 2018

Input: CORINE Land Cover 2018, raster version V2020_20u1 (100 m,
metropolitan France, in WGS84, distributed by IGN), resampled into the
Corine grid $C$ of §0. Corine covers France only, so every area below is
French.

Each column is the area of the cell covered by a set of Corine codes: the
number of pixels of $C$ in the cell whose code is in the set, times
0.01 km².

| Column | Corine level-3 codes |
|---|---|
| `area_km2` | 111-423 (every class but water bodies 5xx) |
| `burnable_km2` | 211-244, 311-324, 333, 334, 411, 412, 421 |
| `lc_urban` | 111-142 |
| `lc_crops` | 211, 212, 213, 241, 242 |
| `lc_vine_orchard` | 221, 222, 223 |
| `lc_pasture` | 231 |
| `lc_agri_natural` | 243, 244 |
| `lc_forest` | 311, 312, 313 |
| `lc_grassland` | 321 |
| `lc_shrub` | 322, 324 |
| `lc_maquis` | 323 |
| `lc_sparse` | 331-335 |
| `lc_wetland` | 411-423 |
| `lc_water` | 511, 512, 521, 522 (not the sea, 523) |

The `lc_*` columns other than `lc_water` add up to `area_km2`.

## 5. Roads: DGITM national network traffic

Input: "Trafic moyen journalier annuel sur le réseau routier national",
2019 file (the last that covers the whole national network): one record
per road section, with its route name, its annual average daily traffic
(TMJA, vehicles per day, both directions) and its polyline in Lambert-93.

1. **Class.** A section is a motorway when its route name begins with "A".
2. **Missing counts.** A section with TMJA = 0 has no count. It takes the
   median TMJA of the counted sections of the same route; if the route has
   none, the median TMJA of all the counted sections of its class
   (motorway or not).
3. **Pieces.** The polylines are cut into short pieces so that a road
   crossing a cell border is split between the two cells. Each segment
   between two consecutive vertices, of length $\lambda$, is cut into
   $\lceil \lambda / 100\ \mathrm{m} \rceil$ equal pieces (at least one).
   A piece keeps the TMJA of its section and is represented by its
   midpoint. Lengths are measured on the polylines, not read from the
   file.
4. A piece goes to the cell holding its midpoint.

Per cell:

| Column | Value |
|---|---|
| `road_km` | total length of the cell's pieces (km) |
| `motorway_km` | total length of the cell's motorway pieces (km) |
| `road_traffic` | sum over the cell's pieces of length (km) × TMJA, divided by 1000: thousands of vehicle-km driven per day |
| `road_dist` | mean, over the sample points $\Lambda^{(5)}_i$ of the cell's French land (one per 500 m), of the distance (km) from the point to the nearest piece midpoint |

For `road_dist`, the nearest piece is searched among **all** pieces,
including those outside every cell; since pieces are at most 100 m long,
this is the distance to the network within 50 m. A cell without any piece
gets 0 for the three totals.

**Corsica.** Its national roads are not in the file, so the four columns are
set to NaN for the cells whose centre has longitude > 8° and latitude
< 43.5°.

## 6. Population: INSEE Filosofi 1 km grid

Input: INSEE Filosofi 2019, "données carroyées, carreaux de 1 km (y compris
données imputées)", metropolitan file: one row per inhabited 1 km square of
the INSPIRE grid (ETRS89-LAEA), with its number of inhabitants (`ind`,
fractional where imputed). Uninhabited squares are absent from the file.

1. The square identifier (`CRS3035RES1000mN<n>E<e>`) gives its south-west
   corner $(e, n)$ in ETRS89-LAEA; its centre is $(e + 500, n + 500)$.
2. A square goes, whole, to the cell holding its centre.

Per cell:

| Column | Value |
|---|---|
| `population` | total inhabitants of the cell's squares |
| `pop_density` | `population` / `area_km2` (§4) |
| `inhabited_km2` | number of the cell's squares (each is 1 km²) |
| `sparse_km2` | number of the cell's squares with at most 50 inhabitants |

## 7. Forest types and species: IGN BD Forêt v2

Input: BD Forêt version 2.0, one archive per département (96, Corsica
included), layer `FORMATION_VEGETALE`: polygons of 0.5 ha or more, each with
its vegetation type `TFV_G11` and its dominant species `ESSENCE`.

1. Each département is rasterised separately on a 50 m Lambert-93 grid
   aligned on the squares: a 50 m pixel takes the (`TFV_G11`, `ESSENCE`) of
   the polygon containing its centre, if any.
2. The pixels are counted per (cell, `TFV_G11`, `ESSENCE`) and summed over
   the départements; each pixel is 0.0025 km².

A column is the area of the pixels whose labels match it. The 11 values of
`TFV_G11`, and the columns they count in:

| `TFV_G11` | Counts in |
|---|---|
| Forêt fermée feuillus | `forest_broadleaf` |
| Forêt ouverte feuillus | `forest_broadleaf`, `forest_open` |
| Peupleraie | `forest_broadleaf` |
| Forêt fermée conifères | `forest_conifer` |
| Forêt ouverte conifères | `forest_conifer`, `forest_open` |
| Forêt fermée mixte | `forest_mixed` |
| Forêt ouverte mixte | `forest_mixed`, `forest_open` |
| Forêt ouverte sans couvert arboré | `forest_open` |
| Forêt fermée sans couvert arboré | none |
| Lande | `heath` |
| Formation herbacée | none |

The species columns depend on `ESSENCE` only, whatever the `TFV_G11`:

| `ESSENCE` | Column |
|---|---|
| Pin maritime | `sp_pine_maritime` |
| Pin d'Alep | `sp_pine_aleppo` |
| Pin sylvestre | `sp_pine_scots` |
| Pin laricio, pin noir | `sp_pine_black` |
| Pin à crochets, pin cembro | `sp_pine_mountain` |
| Pin autre | `sp_pine_other` |
| Pins mélangés | `sp_pine_mixed` |
| Sapin, épicéa | `sp_fir_spruce` |
| Douglas | `sp_douglas` |
| Mélèze | `sp_larch` |
| Conifères | `sp_conifer_mixed` |
| Chênes sempervirents | `sp_oak_evergreen` |
| Chênes décidus | `sp_oak_deciduous` |
| Hêtre | `sp_beech` |
| Châtaignier | `sp_chestnut` |
| Robinier | `sp_robinia` |
| Peuplier | `sp_poplar` |
| Feuillus | `sp_broadleaf_mixed` |
| Mixte | `sp_mixed` |
| NC (not concerned), NR (not recorded) | none |

## 8. Fuel classes: BD Forêt on the MODIS grid

The vegetation features (§9) are computed per vegetation class on MODIS
pixels. This section assigns a class to the BD Forêt polygons, then
decides which MODIS pixels are pure enough in one class to be used.

Inputs: the BD Forêt polygons of §7; the IGN sylvoecoregions (SER); the
MODIS grid of §9.

**MODIS grid.** The grid of the MOD13Q1 rasters: sinusoidal projection,
square pixels of about 231.7 m (5.37 ha); the rasters are clipped to the
union of the 949 squares grown by 1 km. One MODIS pixel thus holds about
$N_{\mathrm{full}} = 85.9$ squares of 25 m (its area divided by 625 m²).
A MODIS pixel belongs to the cell holding its centre; pixels whose centre
is in no cell are ignored throughout.

**Mediterranean zone**: the union of the sylvoecoregions whose code starts
with J (grande région écologique Méditerranée) or K (Corse).

**Fuel class of a polygon**, from its normalised `TFV_G11`, its normalised
`ESSENCE` and whether the point lies in the Mediterranean zone. The first
matching row applies:

| `TFV_G11` | `ESSENCE` | Zone | Class |
|---|---|---|---|
| foret ouverte (feuillus, coniferes or mixte; not "sans couvert arbore") | any | any | `open_forest` |
| foret fermee feuillus | chenes sempervirents | any | `oak_evergreen` |
| foret fermee feuillus | feuillus | Mediterranean | `broadleaf_med` |
| foret fermee feuillus | any other (including NC, NR, peuplier) | any | `broadleaf_decid` |
| foret fermee coniferes | pin maritime | any | `pine_maritime` |
| foret fermee coniferes | pin d'alep | any | `pine_aleppo` |
| foret fermee coniferes | pin sylvestre; pin laricio, pin noir; pin a crochets, pin cembro; pins melanges; pin autre | any | `pine_mountain` |
| foret fermee coniferes | sapin, epicea; douglas | any | `fir_spruce_douglas` |
| foret fermee coniferes | meleze | any | `larch` |
| foret fermee coniferes | any other (coniferes, NC, NR) | any | `conifer_mixed` |
| foret fermee mixte | any | any | `mixed` |
| lande | any | Mediterranean | `heath_med` |
| lande | any | elsewhere | `heath_other` |
| formation herbacee | any | any | `grass` |
| anything else (peupleraie, forêt sans couvert arboré, no polygon) | | | not fuel |

**Counting.**

1. Each département is rasterised on a 25 m Lambert-93 grid (pixel edges
   multiples of 25 m), each 25 m square taking the labels of the polygon
   containing its centre; the Mediterranean zone is rasterised the same
   way. Each 25 m square gets its fuel class.
2. Each 25 m fuel square goes to the MODIS pixel containing its centre.
   For each MODIS pixel $p$, count $n_c(p)$, its 25 m squares of class
   $c$ (summed over the départements), and $n(p)$, its 25 m squares of any
   fuel class.
3. The **main class** of $p$ is the class with the most squares in it
   (ties broken arbitrarily). $p$ is a **fuel pixel** when its main class
   covers at least 75 % of it, i.e. at least $0.75\, N_{\mathrm{full}}$
   squares of 25 m. Mixed pixels (forest edges, small woods among fields)
   are thus left out. $F_i$ denotes the fuel pixels of cell $i$.

Per cell:

| Column | Value |
|---|---|
| `fuel_<c>` | area of class $c$: number of 25 m squares of the class in the MODIS pixels of the cell, times 0.000625 km² (for each of the 14 classes) |
| `fuel_px` | number of fuel pixels of the cell |
| `fuel_pure_share` | share of the cell's fuel that lies in fuel pixels: the 25 m fuel squares (any class) of its fuel pixels, divided by the 25 m fuel squares of all its MODIS pixels; NaN if the cell has no fuel |

`fuel_<c>` counts every 25 m square of the class, in a fuel pixel or not,
in the cell of its MODIS pixel (so up to ~120 m off its own cell at the
cell borders).

## 9. Vegetation: MODIS MOD13Q1

### 9.1 Composites

Input: MOD13Q1 version 6.1 (Terra, 250 m, 16-day composites), through NASA
AppEEARS, layers NDVI, VI Quality, NIR reflectance and MIR reflectance
(band 7, 2.1 µm), in native projection. NDVI and reflectances are integers
in units of $10^{-4}$, and all the indices below stay on that integer
scale.

There are 23 composites a year, starting on days of the year 1, 17, 33, …,
353; a composite covers the 16 days from its start to its **end**, start +
15 days (the last of a year runs into the next year). The composites used
run from 2014-11-01 to 2025-12-19, numbered $t = 0, 1, \dots$ in time
order, with no gap.

Only the fuel pixels of §8 are read, plus the non-fuel reference pixels of
§9.3.

### 9.2 Observed values

**Quality.** The VI Quality word of a pixel is acceptable when:

| Bits | Field | Required |
|---|---|---|
| 0-1 | MODLAND QA | 0 or 1 (VI produced) |
| 2-5 | VI usefulness | ≤ 11 |
| 6-7 | aerosol quantity | ≠ 3 (not high) |
| 10 | mixed clouds | 0 |
| 14 | possible snow / ice | 0 |
| 15 | possible shadow | 0 |

A pixel is **observed-usable** in a composite when its quality is
acceptable, its NDVI, NIR and MIR are not no-data, and NIR + MIR > 0. Its
**observed NDVI** is the NDVI layer (clipped to $[-1, 1]$) and its
**observed NBR** is

$$
\mathrm{NBR} = \frac{\mathrm{NIR} - \mathrm{MIR}}{\mathrm{NIR} + \mathrm{MIR}},
$$

rounded to the $10^{-4}$ scale. Both are undefined when the pixel is not
observed-usable. Burn detection (§9.4) uses these observed values.

### 9.3 Mixture correction

A fuel pixel is at least 75 % its main class. The rest of it (other fuel
classes, a field, a road...) adds its own signal: a field harvested in July
inside a forest pixel lowers the pixel's NDVI just when fires happen. The
correction estimates the reflectances the main class would have alone,
assuming that the reflectance of a pixel is the area-weighted mean of the
reflectances of its contents, and that each content other than the main
class looks like the typical pixels of that content nearby.

**Reflectances.** The red reflectance is not downloaded; it is recovered
from the NDVI and the NIR, $\rho_R = \rho_N (1 - \mathrm{NDVI}) /
(1 + \mathrm{NDVI})$. A pixel is **usable** in a composite when it is
observed-usable, its NDVI is > $-1$, and this red lies in $[-0.01, 1.6]$.
Its three reflectances are the red $\rho_R$, the NIR $\rho_N$ and the MIR,
written $\rho_S$ (SWIR) below, each rounded to the $10^{-4}$ scale.

**What else is in a fuel pixel (contaminants and their shares).**

- *Other fuel classes.* The share of class $c$ in pixel $p$ is its number
  of 25 m squares divided by the size of the pixel,
  $s_c(p) = n_c(p) / \max\left(N_{\mathrm{full}}, n(p)\right)$ (the max
  keeps the shares summing to at most 1 where the 25 m grid overfills the
  pixel). The share of the main class is written $\mu(p)$; every other
  class present is a contaminant.
- *Non-fuel share.* What the fuel classes leave: $z(p) = \max(0,\ 1 -
  \sum_c s_c(p))$.
- *Corine groups.* The non-fuel share is split according to Corine. The
  pixels of the Corine raster **as distributed** (not the resampled grid
  $C$) whose centre falls in $p$ are counted in 9 groups: crops (211-213,
  241, 242), vine-orchard (221-223), pasture (231), agri-natural (243,
  244), urban (1xx), wetland (4xx), water (5xx, sea included), sparse
  (331-335) and natural vegetation (311-324). $q_g(p)$ is the fraction of
  these Corine pixels in group $g$, and $Q(p)$ the total fraction in the 8
  groups other than natural vegetation.
- Each of these 8 groups is a contaminant of share $q_g(p)$, scaled down
  proportionally if together they exceed the non-fuel share:
  $s_g(p) = q_g(p) \cdot \min\left(1,\ z(p) / Q(p)\right)$.
- *Other non-fuel.* The part of the non-fuel share that these groups do
  not cover is a contaminant of its own, $s_o(p) = \max(0,\ z(p) -
  Q(p))$. It is non-fuel land that Corine maps as natural vegetation
  (Corine ignores patches under 25 ha: a small field inside a forest).
- Shares $\le 10^{-4}$ are ignored.

There are thus 23 kinds of contaminant: 14 fuel classes, 8 Corine groups
and "other non-fuel".

**Reference pixels**, chosen once for all composites, are pixels that show
one kind alone:

- for a fuel class: the fuel pixels of that class at least 95 % pure
  ($\mu(p) \ge 0.95$);
- for the non-fuel kinds: pixels with almost no fuel, i.e. MODIS pixels
  that hold at least one Corine pixel, lie in a cell, and whose 25 m fuel
  squares cover less than 10 % of them. For a Corine group: those at least
  75 % in that group ($q_g(p) \ge 0.75$). For other non-fuel: all of them.
  In each (cell, kind), at most 200 are kept, drawn uniformly at random.

**Reference reflectance of a kind**, per cell, composite and band: the
median reflectance of the reference pixels of that kind in the cell that
are usable in the composite, provided there are at least 10 of them.
Otherwise, the median of the references found that way in the cells of
the $3 \times 3$ block of squares centred on the cell (itself included);
otherwise, the median over all the usable reference pixels of that kind in
France for that composite; otherwise, none. The three bands are treated
separately, on the same pixels. $R_{k,b}$ denotes the reference of kind
$k$ in band $b$ for the pixel's cell and composite.

**Correction.** The observed reflectance of a fuel pixel is taken as the
share-weighted mean of its main class and its contaminants; solving for
the main class gives, for each band $b$ and with $K$ the contaminants of
the pixel that have a reference,

$$
\hat\rho_b = \frac{\rho_b - \sum_{k \in K} s_k\, R_{k,b}}{1 - \sum_{k \in K} s_k} .
$$

A contaminant without a reference is left out of both sums, i.e. assumed
to look like the main class. If the result is implausible (a corrected
reflectance outside $[0, 1]$, or $\hat\rho_N + \hat\rho_R \le 0$, or
$\hat\rho_N + \hat\rho_S \le 0$), the pixel keeps its observed
reflectances. The **corrected NDVI and NBR** are then recomputed from the
corrected reflectances, $(\hat\rho_N - \hat\rho_R) / (\hat\rho_N +
\hat\rho_R)$ and $(\hat\rho_N - \hat\rho_S) / (\hat\rho_N + \hat\rho_S)$,
clipped to $[-1, 1]$ and rounded to the $10^{-4}$ scale. They are
undefined when the pixel is not usable. The reference distributions and
the features (§9.5, §9.6) use these corrected values.

### 9.4 Burn detection

A burn makes the NBR collapse (and the NDVI fall) from one composite to
the next. Leaf fall, the curing of grass, haze or a low sun can do the
same, so a drop only counts when it is unusual for that pixel (against its
recent values), for that time of year (against the same period of the
previous two years) and for its surroundings (against the other pixels of
its cell), and when the next clear composite confirms it. Detection runs
on the **observed** NDVI and NBR of each fuel pixel, composite after
composite in time order. Any comparison involving an undefined value is
false.

**Active composites.** Burns are only searched in the composites starting
on day of the year 49 to 273 (18 February to 30 September; 29 September in
leap years): with a low autumn and winter sun, the NBR of mountain forests
falls far below 0 every year. In the other composites only the snow state
and the seasonal history below are updated; a pending candidate stays
pending.

**State of each pixel**, starting empty:

- **Recent baselines.** The pixel keeps its last (up to) 4 retained NBR
  values and NDVI values. Its recent NBR baseline $B$ is the median of the
  retained NBR values, and its recent NDVI baseline $B'$ that of the NDVI
  values; each is undefined with fewer than 2 values.
- **Pending candidate.** A pixel may have a candidate burn awaiting
  confirmation. It then keeps the composite where the candidate appeared,
  the baselines $\tilde B, \tilde B'$ it was tested against, and its NBR
  and NDVI values in that composite.
- **Last snowy composite.** A pixel is snowy in a composite when its VI
  Quality is readable and either has the snow / ice bit (14) set or a
  MODLAND QA of 2 or 3 (MODIS often takes snow for cloud), **and** the
  mean SIM2 `snow_depth` (§3) of its cell over the 16 days of the
  composite is at least 0.01 m.

**Seasonal baseline** $S$: the lowest observed NBR of the pixel in the
composites 22, 23, 24, 45, 46 and 47 positions earlier (with 23 composites
a year: the same 16-day period one and two years before, and the periods
just before and after), active or not, wherever defined. It is undefined
if none is.

**Cell context.** For any drop measured on every pixel (a baseline minus
the current value), the typical drop of the cell is the median of that
drop over the fuel pixels of the cell where it is defined. When that
median is positive and rests on at least 10 pixels, it is subtracted from
the pixel's drop: the pixel's **excess drop**. A fire is local, while haze
or an early leaf fall lowers a whole region. Below, $c$ denotes the
typical drop of the cell against the recent NBR baseline ($B$ minus the
current NBR), set to 0 if negative or resting on fewer than 10 pixels.

**Tests in an active composite.** With $\nu$ and $\nu'$ the pixel's
observed NBR and NDVI in this composite:

- *Same observation*: the pixel is pending and both values equal those of
  its candidate (the last composite of a year and the first of the next
  overlap by 3 days and can hold the same observation).
- *Valid*: the pixel is observed-usable and not a same observation.
- *Seasonal test*: the pixel is valid and its excess drop below the
  seasonal baseline, $S - \nu$ corrected by the cell context, is at least
  0.27.
- *Candidate test*: the seasonal test passes, $B - \nu - c \ge 0.27$, and
  the NDVI fell too, $B' - \nu' \ge 0.10$.
- *Waiting*: the pixel is pending and its last snowy composite is at most
  4 composites (64 days) ago. After the melt, flattened, still-brown
  vegetation looks burnt for a few weeks; a real scar outlasts it.
- *Confirmation*: the pixel is pending, not waiting, and passes the
  candidate test against the baselines stored with its candidate instead
  of the current ones: seasonal test, $\tilde B - \nu - c \ge 0.27$ and
  $\tilde B' - \nu' \ge 0.10$.

**Updates**, in this order:

1. A confirmation records a **burn** of the pixel. It *started* at the
   start of the candidate's composite and is *known* from the start of the
   confirming composite.
2. A pixel that was not pending and passes the candidate test becomes
   pending, storing its current baselines and values.
3. A pixel that was pending before this composite, is valid and is not
   waiting stops being pending: confirmed in step 1, or dismissed as a
   false alarm (even if it passes the candidate test again).
4. Recent baselines: a confirmed pixel forgets its retained values and
   keeps only the current ones, so that its baselines restart from
   post-fire values. Any other pixel that is valid, did not just become
   pending and is not waiting appends its current values (the oldest
   beyond 4 is dropped). Candidate values thus never enter the baselines.

**Excluded pixels.** In each composite, the features of §9.5-9.6 leave
out two kinds of pixel, whose values would otherwise read as extreme
drought:

- the **flagged** pixels of the composite: in an active composite, those
  that pass the candidate test, confirm, or show a same observation (none
  in an inactive one);
- the **recently burnt** pixels: those with a burn known by the start of
  the composite that started less than 1826 days (5 years) before its end.

The seasonal baseline needs a year of history and the rasters start in
November 2014, so burns are detected from February 2016 on.

### 9.5 Reference distributions and class percentiles

The vegetation features compare each pixel with every state its fuel class
takes over the training years, all of France and all seasons together.

**Reference composites**: those whose start and end both fall in a
training year (2015-2017, 2019-2024); the test years 2018 and 2025 are
never used.

**Reference distribution** of a fuel class, for the NDVI and for the NBR
separately: all the corrected values of all the fuel pixels of that class,
in all the reference composites, except where the value is undefined or
the pixel is excluded (§9.4). Values carried over from a previous
composite (§9.6) are not included.

**Class percentile** of a value $v$ of a pixel of class $c$: the share of
the reference distribution of $c$ that lies below $v$, counting the
reference values equal to $v$ as half below (mid-rank, which matters
because the values are integers on the $10^{-4}$ scale and ties are
common). With $\mathcal{R}$ that distribution:

$$
\mathrm{pct}(v) = \frac{\left\lvert \lbrace r \in \mathcal{R} : r < v \rbrace \right\rvert + \tfrac12 \left\lvert \lbrace r \in \mathcal{R} : r = v \rbrace \right\rvert}{\left\lvert \mathcal{R} \right\rvert} .
$$

### 9.6 Features per (cell, composite)

**Usable pixels of a composite.** A fuel pixel is usable in a composite
when it is not excluded (§9.4) and either:

- it has a corrected value in this composite (§9.3); or
- it has none (cloud, snow, poor quality...), but it had one in the
  previous composite, where it was not excluded. It then takes its
  corrected values of the previous composite. Only values observed in the
  previous composite carry over, never values that were themselves
  carried over, so a value is never used more than one composite later.

The NDVI and NBR of a pixel are usable together. Each usable pixel gets its
NDVI and NBR class percentiles (§9.5), from its class and its values.

Per cell, with $F$ its fuel pixels, $U$ its usable pixels and $P$ those of
$U$ whose values were carried over:

| Column | Value |
|---|---|
| `vi_px` | number of usable pixels $\lvert U \rvert$ |
| `vi_valid_share` | $\lvert U \rvert / \lvert F \rvert$, the share of fuel pixels usable; 0 if the cell has no fuel pixel |
| `vi_prev_share` | $\lvert P \rvert / \lvert U \rvert$, the share of usable pixels carried over; 0 if none is usable |
| `ndvi_pct` | mean NDVI percentile of the usable pixels |
| `ndvi_pct_p10` | 10th percentile ($Q_{0.1}$, §0) of the NDVI percentiles of the usable pixels |
| `ndvi_extreme` | share of the usable pixels whose NDVI percentile is below 0.1 |
| `nbr_pct`, `nbr_pct_p10`, `nbr_extreme` | the same with the NBR percentiles |
| `dry_gap` | `nbr_pct` − `ndvi_pct` |
| `burnt_1y` | share of the fuel pixels (of $F$, usable or not) with a burn known by the start of the composite that started less than 365 days before its end; NaN if the cell has no fuel pixel |
| `burnt_5y` | the same with 1826 days |

The seven percentile columns (`ndvi_pct` to `dry_gap`) are NaN when the
cell has fewer than 10 usable pixels.

### 9.7 From composites to days

A composite is only used once all its 16 days have passed, so that a fire
of the day (or of the following days) never shows in it. Each day takes
the features of the most recent composite whose end is before the day,
i.e. the latest composite with start + 16 days ≤ day. `vi_age` is the
number of days from that composite's end to the day (1 to 16).

## 10. Calendar: school and public holidays

These columns depend on the day only, the same for every cell.

Inputs:

- the Ministry of Education calendar ("Calendrier scolaire",
  data.education.gouv.fr): start and end of each holiday per académie;
- A. Augusti's "vacances-scolaires" compilation: per day, whether zone A,
  B or C is on holiday, and the name of the holiday;
- the Filosofi squares of §6, with the INSEE codes of the communes each
  square covers (`lcog_geo`).

**Académies and zones.** Each académie is a set of départements:

| Académie | Départements |
|---|---|
| Aix-Marseille | 04, 05, 13, 84 |
| Amiens | 02, 60, 80 |
| Besançon | 25, 39, 70, 90 |
| Bordeaux | 24, 33, 40, 47, 64 |
| Caen | 14, 50, 61 |
| Clermont-Ferrand | 03, 15, 43, 63 |
| Corse | 2A, 2B |
| Créteil | 77, 93, 94 |
| Dijon | 21, 58, 71, 89 |
| Grenoble | 07, 26, 38, 73, 74 |
| Lille | 59, 62 |
| Limoges | 19, 23, 87 |
| Lyon | 01, 42, 69 |
| Montpellier | 11, 30, 34, 48, 66 |
| Nancy-Metz | 54, 55, 57, 88 |
| Nantes | 44, 49, 53, 72, 85 |
| Nice | 06, 83 |
| Orléans-Tours | 18, 28, 36, 37, 41, 45 |
| Paris | 75 |
| Poitiers | 16, 17, 79, 86 |
| Reims | 08, 10, 51, 52 |
| Rennes | 22, 29, 35, 56 |
| Rouen | 27, 76 |
| Strasbourg | 67, 68 |
| Toulouse | 09, 12, 31, 32, 46, 65, 81, 82 |
| Versailles | 78, 91, 92, 95 |

The zone of an académie depends on the day, as the zones were redrawn on
2015-09-01:

| Zone | Before 2015-09-01 | From 2015-09-01 |
|---|---|---|
| A | Caen, Clermont-Ferrand, Grenoble, Lyon, Montpellier, Nancy-Metz, Nantes, Rennes, Toulouse | Besançon, Bordeaux, Clermont-Ferrand, Dijon, Grenoble, Limoges, Lyon, Poitiers |
| B | Aix-Marseille, Amiens, Besançon, Dijon, Lille, Limoges, Nice, Orléans-Tours, Poitiers, Reims, Rouen, Strasbourg | Aix-Marseille, Amiens, Caen, Lille, Nancy-Metz, Nantes, Nice, Orléans-Tours, Reims, Rennes, Rouen, Strasbourg |
| C | Bordeaux, Créteil, Paris, Versailles | Créteil, Montpellier, Paris, Toulouse, Versailles |

Corse is in no zone.

**School days off of each académie**, and whether they are summer
holidays:

- From 2017-09-01, and for Corse on every day: from the ministry calendar.
  Keep the rows for pupils (population "-" or starting with "Élèves") whose
  location is an académie, or "Normandie" (which then applies to both Caen
  and Rouen). Convert each row's start and end timestamps to dates in the
  Europe/Paris time zone. The days off run from the start date included to
  the end date excluded (the end is the day classes resume); if the end is
  not after the start, the start day alone. They are summer holidays when
  the row's description contains "été".
- Before 2017-09-01 (except Corse): from the zone compilation. An académie
  is off on the days its zone (by the map of that day) is off; these are
  summer holidays when the holiday name contains "été" (case ignored).

**Population of an académie.** Each Filosofi square splits its inhabitants
equally among the communes it covers; a commune's département is the first
two characters of its INSEE code. The population of an académie is the
total of its départements.

**Days off.** The public holidays of a year are 1 January, 1 May, 8 May,
14 July, 15 August, 1 November, 11 November, 25 December, and, from Easter
Sunday (Gregorian), Easter Monday (+1 day), Ascension (+39) and Whit Monday
(+50). A day is *off* when it is a Saturday, a Sunday or a public holiday.

| Column | Value on a day |
|---|---|
| `holiday_pop_share` | share of the population of the 26 académies that lives in an académie on school holiday that day |
| `holiday_zone_a`, `_b`, `_c` | 1 when more than half of the académies of the zone (by the map of that day) are on school holiday |
| `summer_holiday` | 1 when at least one académie of zones A, B, C is on summer holiday |
| `short_holiday` | 1 when at least one académie of zones A, B, C is on a school holiday other than summer |
| `public_holiday` | 1 on a public holiday (the two extra days of Alsace-Moselle are not included) |
| `bridge_day` | 1 on a day that is not off while the day before and the day after both are |
| `long_weekend` | 1 on a day that is off or a bridge day and belongs to a run of at least 3 consecutive such days |

## 11. Assembly and splits

The table joins the weather and antecedent weather (§3), the label (§2, 0
where no fire) and the vegetation of the day (§9.7) on (`cell_id`,
`date`); the static columns (§1, §4-§8) on `cell_id`; the calendar (§10) on
`date`. It has $949 \times 4018$ rows: every cell, every day of 2015-2025.

The competition splits by calendar year of `date`: train = 2015-2017 and
2019-2024, public test = 2018, private test = 2025 (without `n_fires`,
`fire`, `area_m2`).

## Parameters

| Parameter | Value | Where |
|---|---|---|
| Cell size $L$ | 25 km | [pipeline/common.py:49](pipeline/common.py#L49) |
| Test years (excluded from the reference distributions) | 2018, 2025 | [pipeline/common.py:46](pipeline/common.py#L46) |
| Minimum burnable land of a cell | 50 km² | [pipeline/build_grid.py:38](pipeline/build_grid.py#L38) |
| Land sample for the SIM2 weights $k$ | 2 (200 m) | [pipeline/build_grid.py:39](pipeline/build_grid.py#L39) |
| Corine pixel | 100 m | [pipeline/build_landcover.py:63](pipeline/build_landcover.py#L63) |
| Road piece length (max) | 100 m | [pipeline/build_roads.py:46](pipeline/build_roads.py#L46) |
| Land sample for `road_dist` $k$ | 5 (500 m) | [pipeline/build_roads.py:47](pipeline/build_roads.py#L47) |
| Corsica box (roads NaN) | lon > 8°, lat < 43.5° | [pipeline/build_roads.py:49](pipeline/build_roads.py#L49) |
| Sparse housing, inhabitants of a 1 km square | ≤ 50 | [pipeline/build_population.py:41](pipeline/build_population.py#L41) |
| BD Forêt pixel (forest types, species) | 50 m | [pipeline/build_forest.py:58](pipeline/build_forest.py#L58) |
| BD Forêt pixel (fuel classes) | 25 m | [pipeline/build_vegetation.py:79](pipeline/build_vegetation.py#L79) |
| Fuel pixel purity | 0.75 | [pipeline/build_vegetation.py:80](pipeline/build_vegetation.py#L80) |
| Minimum usable pixels (features, cell context) | 10 | [pipeline/build_vegetation.py:81](pipeline/build_vegetation.py#L81) |
| Extreme percentile | 0.1 | [pipeline/build_vegetation.py:82](pipeline/build_vegetation.py#L82) |
| Burn: NBR drop | 0.27 (2700 × 10⁻⁴) | [pipeline/build_vegetation.py:83](pipeline/build_vegetation.py#L83) |
| Burn: NDVI drop | 0.10 (1000 × 10⁻⁴) | [pipeline/build_vegetation.py:84](pipeline/build_vegetation.py#L84) |
| Burn: active composites (start day of year) | 49-273 | [pipeline/build_vegetation.py:88](pipeline/build_vegetation.py#L88) |
| Burn: snow depth of a snowy composite | 0.01 m | [pipeline/build_vegetation.py:96](pipeline/build_vegetation.py#L96) |
| Burn: composites waited after snow | 4 | [pipeline/build_vegetation.py:97](pipeline/build_vegetation.py#L97) |
| Burn: recent baseline length | 4 values | [pipeline/build_vegetation.py:98](pipeline/build_vegetation.py#L98) |
| Composites per year | 23 | [pipeline/build_vegetation.py:99](pipeline/build_vegetation.py#L99) |
| `burnt_1y`, `burnt_5y` spans; burn exclusion span | 365, 1826 days | [pipeline/build_vegetation.py:100](pipeline/build_vegetation.py#L100) |
| Composite length | 16 days | [pipeline/build_vegetation.py:101](pipeline/build_vegetation.py#L101) |
| Mixture: purity of a fuel class reference | 0.95 | [pipeline/mixture.py:58](pipeline/mixture.py#L58) |
| Mixture: maximum fuel share of a non-fuel reference | 0.10 | [pipeline/mixture.py:59](pipeline/mixture.py#L59) |
| Mixture: reference pixels per (cell, non-fuel kind) | 200 | [pipeline/mixture.py:60](pipeline/mixture.py#L60) |
| Mixture: pixels a reference needs | 10 | [pipeline/mixture.py:61](pipeline/mixture.py#L61) |
| Official school calendar from | 2017-09-01 | [pipeline/build_calendar.py:62](pipeline/build_calendar.py#L62) |
| New school zones from | 2015-09-01 | [pipeline/build_calendar.py:64](pipeline/build_calendar.py#L64) |
