# Data dictionary

**One row = one (25 km cell, day)** over metropolitan France (949 cells,
Corsica included), 2015-2025. A cell is the **French land** of a 25 km
square: fires are only recorded in France, so no column reads foreign land
or the sea, and the land columns are areas in km², not shares of the
square (fire risk adds up over the land of a cell; see
[Cells](#cells)). Built by `pipeline/` into
`data/processed/firegrid.parquet`, then split by `benchmark/datasets/real.py`.
Download: [GitHub release data-v2](https://github.com/charleliec/forest-fire-prediction/releases/tag/data-v2)
(setup steps in [CONTRIBUTING.md](CONTRIBUTING.md#2-data)).

| Split | Years | Label | File |
|---|---|---|---|
| train | 2015-2017, 2019-2024 | yes | `train.parquet` |
| public test | 2018 | yes | `public.parquet` |
| private test | 2025 | hidden | `private.parquet` (features only) |

Files live in `$BENCHOPT_DATA_HOME/real/` (default `benchmark/data/real/`).
About 0.6% of rows have a fire.

`train.parquet` and `public.parquet` hold every column below, in this
order. `private.parquet` holds the same columns minus `n_fires`, `fire` and
`area_m2`, which are hidden in `reference/private.csv` (`target` =
`n_fires`, `fire`, `area_m2`, `date`) for the scoring program. `get_data`
(Real and Simulated) returns `n_fires` as `y` and the outcomes `fire`,
`area_m2` apart from `X`, as `outcomes` / `outcomes_public` (split per fold with `y`
under local CV).

**Static** columns are constant over the days of a cell. Words in *italics*
(fuel pixel, usable pixel, class percentile...) are defined in
[Details](#details).

## Columns

### Cell (static)

| Column | Description |
|---|---|
| `cell_id` | Cell identifier (integer, with gaps) |
| `date` | Day of the row (datetime). Also the grouping key of the metric |
| `x`, `y` | Cell centre, Lambert-93 (km) |
| `lon`, `lat` | Cell centre, WGS84 (degrees) |

### Roads (static, DGITM 2019 national network; NaN in Corsica)

| Column | Description |
|---|---|
| `road_km` | Length of national roads and motorways in the cell (km) |
| `motorway_km` | Of which motorways (km) |
| `road_traffic` | Traffic on them, thousands of vehicle-km per day |
| `road_dist` | Mean distance from the cell's French land to the nearest national road or motorway (km) |

### Population (static, INSEE 1 km grid, 2019)

| Column | Description |
|---|---|
| `population` | Inhabitants of the cell |
| `pop_density` | Inhabitants per km² of the cell's French land (`area_km2`) |
| `inhabited_km2` | Number of the cell's 1 km squares with ≥ 1 inhabitant (km²) |
| `sparse_km2` | Number of the cell's 1 km squares with 1-50 inhabitants (km²): scattered housing, a proxy of the wildland-urban interface |

### Land cover (static, Corine Land Cover 2018)

Areas in km² of French land (Corine covers France only). The Corine
classes of each group: [Land cover groups](#land-cover-groups).

| Column | Description |
|---|---|
| `area_km2` | French land of the cell: everything but water bodies (rivers, lakes, lagoons, estuaries, sea) and foreign land; 625 for a square fully in France, less on coasts and borders |
| `burnable_km2` | Of which land that can burn: farmland, forest, grassland, heath, shrub, maquis, sparse vegetation, burnt areas, marshes and peat bogs; not urban areas, beaches, bare rock, glaciers, salines, tidal flats |
| `lc_urban` | Artificial surfaces: urban, industrial, roads, mines, green urban areas |
| `lc_crops` | Arable land and annual crops |
| `lc_vine_orchard` | Vineyards, orchards, olive groves |
| `lc_pasture` | Pastures |
| `lc_agri_natural` | Agriculture mixed with natural vegetation, agro-forestry |
| `lc_forest` | Broadleaf, coniferous and mixed forest |
| `lc_grassland` | Natural grassland |
| `lc_shrub` | Moors, heathland, transitional woodland-shrub |
| `lc_maquis` | Sclerophyllous vegetation (maquis, garrigue) |
| `lc_sparse` | Beaches, rocks, sparse vegetation, burnt areas, glaciers |
| `lc_wetland` | Inland and coastal wetlands (marshes, peat bogs, salt marshes, salines, tidal flats) |
| `lc_water` | Inland water bodies: rivers, lakes, lagoons, estuaries (not part of `area_km2`) |

### Forest types (static, BD Forêt v2)

Areas (km²) of the cell covered by BD Forêt polygons of that type: [BD Forêt](#bd-forêt).

| Column | Description |
|---|---|
| `forest_broadleaf` | Broadleaf forest, closed or open, and poplar plantations |
| `forest_conifer` | Conifer forest, closed or open |
| `forest_mixed` | Mixed broadleaf-conifer forest, closed or open |
| `forest_open` | Open forest (tree cover 10-40 %), any composition (also counted in the three above) |
| `heath` | Heath (lande) |

### Dominant species (static, BD Forêt v2)

Areas (km²) of the cell covered by BD Forêt polygons of that dominant
species (a polygon with no species recorded counts in none). The most
fire-prone are the Mediterranean and Atlantic pines and the evergreen oaks.

| Column | Description |
|---|---|
| `sp_pine_maritime` | Maritime pine |
| `sp_pine_aleppo` | Aleppo pine |
| `sp_pine_scots` | Scots pine |
| `sp_pine_black` | Laricio and black pine |
| `sp_pine_mountain` | Mountain pine and Swiss stone pine |
| `sp_pine_other` | Other pines |
| `sp_pine_mixed` | Mixed pines |
| `sp_fir_spruce` | Fir, spruce |
| `sp_douglas` | Douglas fir |
| `sp_larch` | Larch |
| `sp_conifer_mixed` | Conifers with no dominant species |
| `sp_oak_evergreen` | Holm and cork oak |
| `sp_oak_deciduous` | Deciduous oaks |
| `sp_beech` | Beech |
| `sp_chestnut` | Chestnut |
| `sp_robinia` | Robinia (black locust) |
| `sp_poplar` | Poplar |
| `sp_broadleaf_mixed` | Broadleaves with no dominant species |
| `sp_mixed` | Broadleaves and conifers mixed |

### Fuel classes (static, BD Forêt v2)

The 14 vegetation classes on which the vegetation features are computed
(same phenology within a class): an alternative to the forest types and
species above. Areas (km²) of the cell covered by BD Forêt polygons of
that class: [Fuel classes](#fuel-classes).

| Column | Description |
|---|---|
| `fuel_broadleaf_decid` | Closed deciduous broadleaf forest (oaks, beech, chestnut...) |
| `fuel_broadleaf_med` | Closed broadleaf forest with no dominant species, Mediterranean zone |
| `fuel_oak_evergreen` | Closed holm and cork oak forest |
| `fuel_pine_maritime` | Closed maritime pine forest |
| `fuel_pine_aleppo` | Closed Aleppo pine forest |
| `fuel_pine_mountain` | Closed forest of other pines (Scots, black, mountain...) |
| `fuel_fir_spruce_douglas` | Closed fir, spruce and Douglas fir forest |
| `fuel_larch` | Closed larch forest |
| `fuel_conifer_mixed` | Closed conifer forest with no dominant species |
| `fuel_mixed` | Closed mixed broadleaf-conifer forest |
| `fuel_open_forest` | Open forest (tree cover 10-40 %) |
| `fuel_heath_med` | Heath in the Mediterranean zone (garrigue, maquis) |
| `fuel_heath_other` | Heath elsewhere (gorse, heather, broom, fern) |
| `fuel_grass` | Herbaceous formations |
| `fuel_px` | Number of *fuel pixels* of the cell, the 250 m pixels the vegetation features use (a cell holds about 11 600 pixels) |
| `fuel_pure_share` | Share of the cell's fuel area that lies in fuel pixels: low in fragmented landscapes, where the vegetation features rest on few pixels |

### Calendar (school and public holidays of the day)

People start most fires, and they are out more on days off. School
holidays come from the Ministry of Education calendar per académie
(data.education.gouv.fr) from September 2017, and from the zone A / B / C
compilation of A. Augusti before (zones were redrawn in September 2015;
Corsica has its own calendar, in no zone). Holidays run from the first
day off to the Sunday before school resumes. These columns are the same
for every cell on a given day.

| Column | Description |
|---|---|
| `holiday_pop_share` | Share of the inhabitants of metropolitan France whose académie is on school holiday (INSEE 1 km grid, 2019) |
| `holiday_zone_a`, `holiday_zone_b`, `holiday_zone_c` | 1 if zone A / B / C is on school holiday |
| `summer_holiday` | 1 during the summer school holidays (zones A / B / C) |
| `short_holiday` | 1 during any other school holiday (Toussaint, Christmas, winter, spring, Ascension bridge) of at least one zone |
| `public_holiday` | 1 on a national public holiday (the two extra days of Alsace-Moselle are not counted) |
| `bridge_day` | 1 on a working day between two days off ("pont", e.g. the Friday after Ascension) |
| `long_weekend` | 1 on a day of a run of 3 or more days off (weekends, public holidays, bridge days) |

### Weather of the day (Météo-France SIM2, averaged over the cell's French land)

SIM2 gives the daily weather on an 8 km grid, which also covers land
beyond the borders. Each point of the cell's French land takes the nearest
SIM2 point; the cell gets the mean of the SIM2 points weighted by the land
area nearest to each, so a foreign SIM2 point only counts for the French
land next to it.

| Column | Description |
|---|---|
| `t_mean` | Mean air temperature 2 m above the ground (°C) |
| `t_min` | Minimum air temperature 2 m above the ground (°C) |
| `t_max` | Maximum air temperature 2 m above the ground (°C) |
| `rain` | Liquid precipitation (mm) |
| `snow` | Solid precipitation (mm) |
| `wind` | Wind speed 10 m above the ground (m/s) |
| `rh` | Relative humidity (%) |
| `q` | Specific humidity (g/kg) |
| `sw_rad` | Shortwave (solar) radiation (J/cm²) |
| `lw_rad` | Longwave radiation (J/cm²) |
| `etp` | Potential evapotranspiration, Penman (mm) |
| `evap` | Actual evapotranspiration (mm) |
| `swi` | Soil wetness index |
| `wg_root` | Root-zone soil water content |
| `snow_depth` | Snow depth (m) |

### Antecedent weather (days strictly **before** the row's day)

| Column | Description |
|---|---|
| `rain_3d` | Rain sum over the previous 3 days (mm) |
| `rain_7d` | Rain sum over the previous 7 days (mm) |
| `rain_30d` | Rain sum over the previous 30 days (mm) |
| `days_since_rain` | Days since the last day with rain ≥ 1 mm |
| `t_max_7d` | Mean `t_max` over the previous 7 days (°C) |
| `rh_7d` | Mean `rh` over the previous 7 days (%) |
| `swi_prev` | `swi` of the previous day |

### Vegetation (MODIS, last 16-day composite completed before the day)

Computed on the cell's *usable* *fuel pixels* only. A *class percentile*
compares a pixel with every state its fuel class takes over the training
years, all seasons together: 0 = the lowest value seen for the class, 1 =
the highest. For most classes the lowest values come in late winter
(leafless or dormant vegetation), not in summer: read them with the date.
Formulas: [Vegetation columns](#vegetation-columns).

| Column | Description |
|---|---|
| `vi_px` | Number of usable fuel pixels behind the vegetation features of the row (they are NaN below 10) |
| `vi_valid_share` | `vi_px` / `fuel_px`: share of the fuel pixels with a usable value, in that composite or the previous one (not cloudy, snowy, of poor quality or recently burnt) |
| `vi_prev_share` | Share of the `vi_px` pixels whose value comes from the previous composite (16 days earlier), because it had no usable value in this one (cloud, snow...) |
| `ndvi_pct` | Mean NDVI (greenness) class percentile of the usable fuel pixels |
| `ndvi_pct_p10` | 10th percentile of those pixel percentiles: the lowest tenth of the cell's fuel |
| `ndvi_extreme` | Share of the usable fuel pixels with an NDVI percentile < 0.1 |
| `nbr_pct` | Mean NBR (water content) class percentile of the usable fuel pixels |
| `nbr_pct_p10` | 10th percentile of those pixel percentiles |
| `nbr_extreme` | Share of the usable fuel pixels with an NBR percentile < 0.1 |
| `dry_gap` | `nbr_pct` − `ndvi_pct`: negative when the vegetation dries faster than it browns |
| `burnt_1y` | Share of the fuel pixels detected as burnt (or cleared) in the year before the end of the composite |
| `burnt_5y` | Same over 5 years |
| `vi_age` | Days from the last day of the composite to the row's day (1 to 16) |

`vi_px`, `vi_valid_share`, `vi_prev_share`, `vi_age`, `fuel_px` and
`fuel_pure_share` are
not meant as predictors (nothing forbids it): they tell how much data the
vegetation features rest on.

### Target and fire outcomes

| Column | Description |
|---|---|
| `n_fires` | Target: number of wildfire alerts that started in the cell that day |
| `fire` | 1 if at least one wildfire alert started in the cell that day, else 0 (`n_fires` > 0) |
| `area_m2` | Total burned area of those fires (m²), 0 when no fire |

`fire` and `area_m2` are kept with the label so that the objective can
use them (area weighting...). They are outcomes of the
fire, not known beforehand: **never features**.

## Details

### Cells

The grid is the 25 km squares of the Lambert-93 projection (EPSG:2154).
A square is a cell when it holds at least one SIM2 point, at least
50 km² of burnable French land (`burnable_km2`) and at least one French
commune centroid (a fire is located at its commune centroid, so a square
without any could never have a fire). This drops 28 slivers of France on
the borders and the coast (1,002 km² of burnable land, 0.2 % of France).
`x`, `y`, `lon`, `lat` are the centre of the square, which may be abroad or
at sea.

Every column reads French land only: the land columns are areas of French
land, `pop_density` and `road_dist` refer to it, and the weather is that
of the French land (see the weather section). The land columns are areas,
not shares, so that a model can add up the risk of each kind of land:
a cell with half its square at sea has half the land, and about half the
fires, of a full one with the same land cover.

### Fire label

From the BDIFF, the French forest-fire database: every wildfire alert of
10 m² or more. A fire
is located at the centroid of its commune (the BDIFF gives no coordinates)
and goes to the cell holding that centroid. Fires whose centroid falls
outside the grid (dropped slivers, small islands) are left out: 219 of
27,600 (0.8 %).

### Land cover groups

Corine Land Cover 2018 (100 m), level-3 codes of each `lc_*` group:

| Column | Corine codes |
|---|---|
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
| `lc_water` | 511, 512, 521, 522 |
| `area_km2` | 111-423: every code but water bodies (5xx) |
| `burnable_km2` | 211-244, 311-324, 333, 334, 411, 412, 421 |

The `lc_*` groups but `lc_water` sum to `area_km2`. Corine also maps the
Swiss half of Lake Geneva, which only enters `lc_water`.

### BD Forêt

The BD Forêt v2 (IGN) maps the forests and semi-natural vegetation of
France as polygons of 0.5 ha or more, photo-interpreted between 2007 and
2018 depending on the département. Each polygon has a vegetation type
(closed forest, tree cover ≥ 40 %, or open forest, 10-40 %, of broadleaves,
conifers or both; poplar plantation; heath; herbaceous formation; forest
without tree cover, i.e. clear-cut, storm-felled or burnt when mapped) and,
for forests, a dominant species when one covers at least 75 % of the
canopy. It is rasterised at 50 m (forest types and species) or 25 m (fuel
classes) to compute the areas of the cells. It covers France only.

### Fuel classes

The BD Forêt polygons grouped into 14 classes of similar phenology (how
the greenness and water content of the vegetation vary over the year):

| Class | BD Forêt polygons |
|---|---|
| `broadleaf_decid` | Closed broadleaf forest of deciduous oaks, beech, chestnut or robinia, or with no dominant species outside the Mediterranean zone |
| `broadleaf_med` | Closed broadleaf forest with no dominant species in the Mediterranean zone (mixed holm and downy oak...) |
| `oak_evergreen` | Closed forest of holm or cork oak |
| `pine_maritime` | Closed forest of maritime pine |
| `pine_aleppo` | Closed forest of Aleppo pine |
| `pine_mountain` | Closed forest of Scots, laricio / black, mountain or Swiss stone pine, other or mixed pines |
| `fir_spruce_douglas` | Closed forest of fir, spruce or Douglas fir |
| `larch` | Closed forest of larch (a conifer that sheds its needles) |
| `conifer_mixed` | Closed conifer forest with no dominant species |
| `mixed` | Closed forest mixing broadleaves and conifers |
| `open_forest` | Open forest, any composition |
| `heath_med` | Heath in the Mediterranean zone: garrigue, maquis |
| `heath_other` | Heath outside the Mediterranean zone: gorse, heather, broom, fern |
| `grass` | Herbaceous formation |

The **Mediterranean zone** is the union of the IGN sylvoecoregions of the
grandes régions écologiques J (Méditerranée) and K (Corse).

**Not fuel**: poplar plantations, forest without tree cover, and
everything the BD Forêt does not map (crops, pastures, vineyards, urban
areas, water, rocks...).

`fuel_<class>` is the area (km²) of the cell covered by the class: the BD
Forêt is rasterised at 25 m, and each 25 m square of the class counts in
the cell that holds the centre of its MODIS pixel (see below), i.e. in its
own cell up to ~120 m at the cell borders.

### NDVI and NBR

Both are normalised differences of two reflectances measured by the MODIS
sensor (satellite Terra), between -1 and 1:

- **NDVI** = (NIR − Red) / (NIR + Red), near infrared (0.86 µm) against
  red (0.65 µm). Chlorophyll absorbs red light and leaf tissue reflects
  near infrared, so the NDVI measures the amount of *green* vegetation:
  about 0.8-0.9 for a dense green canopy, 0.2-0.4 for dry grass or sparse
  shrubs, about 0 for bare soil, below 0 for water and snow. It falls when
  vegetation browns (senescence, leaf fall, curing of grass).
- **NBR** (normalised burn ratio) = (NIR − SWIR) / (NIR + SWIR), with the
  short-wave infrared at 2.1 µm (MODIS band 7), which leaf water absorbs.
  The NBR falls when leaves lose water and collapses on burnt ground (char
  and ash reflect SWIR, not NIR).

Lower means drier for both. They complement each other: evergreen shrubs
and conifers (maquis, holm oak, pines) lose water while staying green, so
their NBR falls before or without their NDVI.

The values come from the MODIS product MOD13Q1 version 6.1: one image
every 16 days (a **composite**: for each pixel, the best-quality
observation of the 16 days), on a 231.7 m sinusoidal grid (5.4 ha per
pixel), with a quality flag per pixel (VI Quality). NDVI, NIR and SWIR
(MIR) are distributed in units of 0.0001.

### Composite of a row

A composite covers 16 days, from its start date to start + 15 days. A row
uses the last composite whose 16 days all fall *before* the row's day, so
that a fire of the day (or of the following days) never shows in it;
`vi_age` = row's day − last day of that composite.

### Fuel pixels

A MODIS pixel is a **fuel pixel** of class *c* when *c* covers at least
75 % of its area (estimated from the 25 m squares whose centre falls in the
pixel). Pixels mixing classes, or fuel and non-fuel (forest edges, small
woods among fields), are left out; the rest of a fuel pixel (up to 25 %)
is corrected for ([Mixture correction](#mixture-correction)). A fuel
pixel belongs to the cell that holds its centre. France has about 1.73
million fuel pixels.

### Usable pixels

A fuel pixel is **usable** in a composite when:

1. its VI Quality flag says the value was produced (MODLAND QA 0 or 1),
   its usefulness index is not one of the four lowest (≤ 11), the aerosol
   load is not high, and there are no mixed clouds, no snow or ice and no
   shadow;
2. its NDVI, NIR and SWIR values are present;
3. it is not a *burn candidate* in that composite, and no burn of that
   pixel known by that composite started in the 5 years (1826 days) before
   the composite's last day (see [Burn detection](#burn-detection)): burn
   scars would otherwise read as extreme drought.

A fuel pixel that fails 1 or 2 in a composite (cloud, snow, poor quality,
missing value), but not 3, takes the value it had in the **previous
composite** (16 days earlier), if it was usable there: it then counts as
usable, and `vi_prev_share` counts it. Only values observed in the previous
composite carry over, so a value is never used more than 16 days after its
own composite. The reference distributions and the burn detection use
the values of each composite itself only, never carried-over ones.

The NDVI and NBR features of a composite use the same usable pixels.

### Mixture correction

A fuel pixel is at least 75 % its main class; the rest of it (8.7 % on
average: 5 % non-fuel land, 3.7 % other fuel classes) adds its own signal.
A field harvested in July inside a forest pixel, for instance, lowers the
pixel's NDVI just when fires happen. Before the percentiles, the values of
every usable fuel pixel are corrected to those its main class would have
alone:

1. **What else is in the pixel.** The 25 m BD Forêt squares give the
   share of each other fuel class. The rest of the pixel is non-fuel,
   split between the Corine Land Cover groups found in the pixel:
   cropland, vineyards and orchards, pastures, agriculture mixed with
   natural vegetation, urban, wetlands, open water, sparse vegetation and
   rock. The part that Corine maps as forest or natural vegetation there
   (Corine ignores patches under 25 ha) is **other non-fuel**.
2. **Local references**, per cell and composite: the median reflectance
   (red, NIR, SWIR) of
   - another fuel class: its usable fuel pixels at least 95 % pure in the
     cell;
   - a Corine group: up to 200 pixels of the cell (drawn once) with less
     than 10 % BD Forêt fuel and at least 75 % of that group;
   - other non-fuel: up to 200 pixels of the cell with less than 10 % BD
     Forêt fuel, any group.

   A reference needs 10 usable pixels; otherwise it is the median of the
   references of the 3 × 3 cells around, otherwise the national median of
   that composite.
3. **Correction**, band by band, on the reflectances (light mixes
   linearly within a pixel, NDVI and NBR do not; the red is recovered as
   NIR × (1 − NDVI) / (1 + NDVI)):

   ```
   main = (observed − Σ_k share_k × reference_k) / (1 − Σ_k share_k)
   ```

   over the other contents *k* of the pixel, then NDVI and NBR are
   recomputed from the corrected reflectances. A content with no reference
   at all is assumed to look like the main class (it stays in the
   denominator). If a corrected reflectance falls outside 0-1, the pixel
   keeps its observed values.

The reference distributions and the features use the corrected values; the
burn detection uses the observed ones.

77 % of the usable values are corrected (the others belong to pixels made
of their main class only), 0.5 % give an implausible reflectance and are
kept as observed. 90 % of the contaminant share has a reference from its
own cell, 7 % from the cells around, 3 % national.

**Effect** (2019-2023). Before the correction, the fuel pixels 75-90 %
pure read lower than the ≥ 95 % pure ones of the same cell and class,
most in July-August (NDVI −0.019, NBR −0.027): this lowered the
July-August `ndvi_pct` of a typical cell by 0.035, most in cropland cells
(correlation −0.53 with `lc_crops`). After it the gap is 0.000 for the
NDVI and −0.007 for the NBR, the median cell shift +0.002 (correlation
−0.20). The price is noise at pixel level: a pixel's own neighbours (a
wheat or a maize field) differ from the cell's median, which widens the
spread of the corrected pixels around their class reference by about 10 %
in summer and 25 % in winter; averages over the cell's pixels smooth it
out.

### Class percentiles

For each fuel class *c* and each index (NDVI or NBR), the **reference
distribution** is the set of all the (corrected) values of the usable
pixels of class *c* in all the **reference composites**: those whose 16 days all fall in
the training years 2015-2017 and 2019-2024 (the test years 2018 and 2025
are never used). It pools the pixels of the class all over France and all
the composites of the year, so it spans every state the class goes
through, from its leafless or dormant winter and its driest summer to its
greenest spring.

The **class percentile** of a usable pixel *p* of class *c* in a
composite, of value *v* (NDVI or NBR, in units of 0.0001), is its mid-rank
in that distribution:

```
pct(p) = ( #{reference values of c < v} + ½ · #{reference values of c = v} )
         / #{reference values of c}
```

pct = 0.1 means that 10 % of all the observations of that vegetation class
were lower (less green for the NDVI, less leaf water for the NBR). The
percentile is relative to the class, not to the pixel's own history: a
pixel that is drier than the rest of its class every summer (south-facing
slope, shallow soil, hotter region) reads low every summer, and a class
whose index barely moves (pines) gets percentiles as spread as one whose
index swings (deciduous oaks).

The reference mixes all seasons, so the percentile follows the yearly
cycle of each class: leaf fall, cured grass and the low winter sun give
most classes their lowest values in February-March, and their highest in
May-June (deciduous broadleaves: about 0.15 in February-March, 0.70 in
July-August). Only the Mediterranean classes (Aleppo pine, Mediterranean
heath) reach their lowest values in summer. A low percentile thus means
"dry" in summer but "leafless" in winter: the date tells which.

### Burn detection

A burn makes the NBR collapse (and the NDVI fall) from one composite to
the next, and the scar lasts for months. Leaf fall, the curing of grass and
image artefacts can also lower the NBR quickly, so a drop only counts as a
burn when it is unusual for that pixel, for that time of year and for its
surroundings. Composite after composite, on the observed (uncorrected)
series of each fuel pixel:

- **recent baselines**: the median of the pixel's last 4 usable NBR values
  that were not burn candidates (at least 2 needed), and the same for the
  NDVI;
- **seasonal baseline**: the lowest usable NBR value of the pixel at the
  same time of year in the two previous years (same 16-day period, or the
  one before or after);
- **cell context**: for each NBR baseline, the median NBR drop of all the
  usable fuel pixels of the cell. When it is positive (and rests on at
  least 10 pixels), it is subtracted from the pixel's drop: a fire is
  local, while haze or an early leaf fall lowers a whole region;
- the pixel is a **burn candidate** in a composite where its NBR is at
  least 0.27 below both its recent and its seasonal baseline (after the
  cell context), and its NDVI at least 0.1 below its recent NDVI baseline;
- the burn is **confirmed** by the pixel's next usable composite if it
  passes the same tests (against the candidate's recent baselines and its
  own seasonal baseline); otherwise it was a false alarm (e.g. an
  undetected cloud). A composite whose NDVI and NBR equal the candidate's
  is skipped: the last composite of a year and the first of the next share
  3 days and can hold the same observation. The burn *starts* in the
  candidate composite and is *known* from the confirming one. After a
  confirmed burn the recent baselines restart from post-fire values.

Burns are only searched in composites starting between 18 February and 30
September (day of year 49 to 273), which also feed the baselines: with a
low autumn and winter sun, the NBR of mountain forests falls far below 0
every year while their NDVI stays high. A burn of late autumn or winter
(pastoral burning in the Pyrenees...) is detected, and dated, at the first
composite from 18 February where its scar still shows.

**After snow.** When the snow melts, the flattened, still-brown vegetation
underneath has a low NBR and NDVI for a few weeks, as if burnt, and the
seasonal baseline does not catch it because the melt comes weeks earlier
or later from one year to the next. A pixel is *snowy* in a composite when
its VI Quality has the snow / ice bit or says cloudy (MODIS often takes
snow for cloud), while SIM2 has at least 1 cm of snow on average over its
cell during the composite (the snow / ice bit alone also flags summer
clouds, on the Channel coast for instance). In the 4 composites (64 days) after a pixel's
last snowy one, a burn candidate of that pixel waits: it can be neither
confirmed nor dismissed, and the values the pixel shows meanwhile stay out
of its recent baselines. The first usable composite after that decides: a
real scar is still there, while the after-melt browning is gone. Such a
burn keeps its start; it is only known later. This removes about 50 km²
of false burns (2016-2025), mostly in the Alps and Pyrenees from February
to May. Its cost: of the BDIFF fires of 5 ha or more with a burn detected
within 6 km and 32 days without this rule (248), 14 lose it, all
late-winter pastoral burns in snowy mountain cells (Lozère, Corsica,
Pyrenees, Alpes-Maritimes) whose grass or heath scar fades within the 64
days.

The seasonal baseline needs a year of data, and the rasters start in
November 2014: burns are detected from February 2016 on. 0.27 is the usual
lower bound of moderate burn severity for the NBR drop (Key & Benson,
2006). Fires much smaller than a pixel (5.4 ha) go unseen, and a clear-cut
or a storm can be detected as a burn: all remove fuel.

### Vegetation columns

For a cell *i* and the composite *t* of the row: *F* = the fuel pixels of
*i*; *U* = the pixels of *F* usable in *t* (with their value of *t*, or of
the previous composite, see [Usable pixels](#usable-pixels)); *P* = the
pixels of *U* whose value comes from the previous composite; pct = class
percentiles. The columns marked (NaN < 10) are NaN when |*U*| < 10.

| Column | Definition |
|---|---|
| `fuel_px` | \|*F*\| |
| `fuel_pure_share` | Area of the 25 m fuel squares (any class) lying in the fuel pixels of *i*, divided by the area of all the 25 m fuel squares lying in MODIS pixels whose centre is in *i* (NaN if that area is 0) |
| `vi_px` | \|*U*\| |
| `vi_valid_share` | \|*U*\| / \|*F*\|; 0 if \|*F*\| = 0 |
| `vi_prev_share` | \|*P*\| / \|*U*\|; 0 if \|*U*\| = 0 |
| `ndvi_pct` | Mean of the NDVI pct of the pixels of *U* (NaN < 10) |
| `ndvi_pct_p10` | 10th percentile (linear interpolation) of the NDVI pct of the pixels of *U* (NaN < 10) |
| `ndvi_extreme` | Share of the pixels of *U* with NDVI pct < 0.1 (NaN < 10) |
| `nbr_pct`, `nbr_pct_p10`, `nbr_extreme` | Same with the NBR pct (NaN < 10) |
| `dry_gap` | `nbr_pct` − `ndvi_pct` (NaN < 10) |
| `burnt_1y` | Number of pixels of *F* with a burn known by *t* that started within the 365 days before the last day of *t*, divided by \|*F*\| (NaN if \|*F*\| = 0) |
| `burnt_5y` | Same over 1826 days |
| `vi_age` | Row's day − (start of *t* + 15 days), in days |

Burns are detected from February 2016 only: `burnt_1y` and `burnt_5y` are
0 before, and `burnt_5y` covers less than 5 years until early 2021.

How each column is computed, step by step: [METHODS.md](METHODS.md).
Sources, licenses and build details: the docstrings of `pipeline/build_*.py`.


## Sample rows

Twelve rows of `train.parquet`, one column per row: 1-10 drawn at random
(`DataFrame.sample(10, random_state=0)`), all with `fire` = 0 as 99.3% of
the rows; 11-12 drawn at random among the rows with `fire` = 1
(`sample(2, random_state=0)`). Each group is sorted by date. Sample 1
gives the unit of each value that has one.

| Column | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `cell_id` | 948 | 538 | 581 | 1012 | 1046 | 422 | 510 | 194 | 80 | 664 | 805 | 999 |
| `date` | 2015-06-28 | 2015-08-31 | 2017-04-20 | 2017-11-02 | 2019-10-17 | 2019-10-19 | 2021-02-09 | 2021-07-06 | 2024-06-25 | 2024-08-17 | 2017-07-17 | 2022-07-26 |
| `x` | 387.5 km | 562.5 | 712.5 | 487.5 | 637.5 | 537.5 | 837.5 | 1012.5 | 662.5 | 362.5 | 437.5 | 887.5 |
| `y` | 6287.5 km | 6637.5 | 6612.5 | 6237.5 | 6212.5 | 6712.5 | 6662.5 | 6862.5 | 6937.5 | 6537.5 | 6412.5 | 6262.5 |
| `lon` | -0.8718° | 1.196 | 3.163 | 0.3866 | 2.234 | 0.8415 | 4.811 | 7.255 | 2.482 | -1.351 | -0.3181 | 5.315 |
| `lat` | 43.62° | 46.82 | 46.61 | 43.21 | 43.01 | 47.49 | 47.05 | 48.79 | 49.54 | 45.85 | 44.76 | 43.44 |
| `road_km` | 15.68 km | 0 | 16.11 | 26.78 | 0 | 49.7 | 56.18 | 46.22 | 0 | 0 | 9.909 | 69.52 |
| `motorway_km` | 15.68 km | 0 | 0 | 26.78 | 0 | 40.16 | 56.18 | 33.33 | 0 | 0 | 5.116 | 69.52 |
| `road_traffic` | 301.6 10³ veh·km/day | 0 | 244.2 | 603.4 | 0 | 1312.0 | 2146.0 | 984.5 | 0 | 0 | 504 | 5026.4 |
| `road_dist` | 12.13 km | 31.59 | 7.887 | 8.598 | 21.65 | 4.696 | 4.061 | 4.527 | 10.75 | 23.35 | 8.444 | 2.402 |
| `population` | 37426.5 inhab. | 6858.0 | 25013.5 | 21311.5 | 26606.0 | 173369.0 | 51006.0 | 63276.0 | 43029.5 | 17542.0 | 96003.0 | 563569.5 |
| `pop_density` | 60 inhab./km² | 11.97 | 40.46 | 34.29 | 42.57 | 281.7 | 81.88 | 101.2 | 68.85 | 122.3 | 155.7 | 1000.4 |
| `inhabited_km2` | 578 km² | 376 | 514 | 544 | 406 | 544 | 323 | 352 | 280 | 106 | 592 | 478 |
| `sparse_km2` | 380 km² | 350 | 443 | 455 | 310 | 322 | 160 | 149 | 122 | 43 | 228 | 100 |
| `area_km2` | 623.7 km² | 572.9 | 618.2 | 621.5 | 625 | 615.5 | 622.9 | 625 | 625 | 143.4 | 616.5 | 563.4 |
| `burnable_km2` | 600.5 km² | 566.3 | 600.1 | 601.7 | 609.3 | 538.2 | 577 | 569.9 | 593.4 | 116.7 | 565.3 | 336.1 |
| `lc_urban` | 23.27 km² | 6.63 | 18.06 | 19.81 | 15.68 | 76.61 | 45.87 | 55.1 | 31.57 | 22.37 | 51.2 | 226.3 |
| `lc_crops` | 411.6 km² | 215.6 | 150.7 | 334.8 | 71.94 | 319.8 | 200.4 | 146.5 | 540.9 | 18.45 | 97.52 | 80.57 |
| `lc_vine_orchard` | 2.05 km² | 0.88 | 0.25 | 0 | 145.2 | 31.24 | 71.47 | 12.44 | 0.24 | 8.46 | 273.5 | 13.53 |
| `lc_pasture` | 9.44 km² | 178.4 | 340.6 | 53.28 | 14.44 | 33.64 | 64.39 | 117.1 | 2.54 | 7.19 | 44.52 | 2.39 |
| `lc_agri_natural` | 47.89 km² | 31.27 | 8.5 | 33.28 | 44.02 | 16.1 | 12.35 | 5.7 | 9.83 | 6.52 | 13.94 | 12.58 |
| `lc_forest` | 125.1 km² | 120.9 | 93.76 | 180.3 | 246.3 | 133.3 | 206.7 | 286.7 | 39.29 | 44.72 | 133.6 | 72.91 |
| `lc_grassland` | 0 km² | 0 | 0 | 0 | 16.97 | 0 | 5.04 | 0 | 0 | 0 | 0 | 0 |
| `lc_shrub` | 4.44 km² | 15.01 | 6.25 | 0 | 48.57 | 4.17 | 16.68 | 1.54 | 0.07 | 6.16 | 2.14 | 7.2 |
| `lc_maquis` | 0 km² | 0 | 0 | 0 | 18.78 | 0 | 0 | 0 | 0 | 0 | 0 | 119 |
| `lc_sparse` | 0 km² | 0 | 0 | 0 | 3.04 | 0.75 | 0 | 0 | 0 | 3.34 | 0 | 27.49 |
| `lc_wetland` | 0 km² | 4.27 | 0 | 0 | 0 | 0 | 0 | 0 | 0.55 | 26.19 | 0 | 1.33 |
| `lc_water` | 1.27 km² | 52.1 | 6.82 | 3.48 | 0 | 9.46 | 2.09 | 0 | 0 | 0 | 8.52 | 34.78 |
| `forest_broadleaf` | 135 km² | 147.6 | 114.9 | 168.8 | 217.4 | 136.9 | 195.2 | 132.1 | 48.17 | 17.58 | 151.1 | 16.16 |
| `forest_conifer` | 14.63 km² | 15.3 | 5.765 | 8.65 | 67 | 7.065 | 20.62 | 74.82 | 0.3975 | 25.45 | 7.135 | 107.7 |
| `forest_mixed` | 17.1 km² | 10.53 | 2.015 | 21.53 | 67.94 | 3.092 | 27.93 | 66.22 | 0.37 | 7.965 | 13.73 | 43.18 |
| `forest_open` | 3.6 km² | 14.8 | 0.8775 | 1.02 | 44.59 | 1.352 | 12.13 | 0.5375 | 0.015 | 1.735 | 3.805 | 62.03 |
| `heath` | 3.81 km² | 19.58 | 1.06 | 3.602 | 39.33 | 3.223 | 1.883 | 0.345 | 0.275 | 4.733 | 7.84 | 94.58 |
| `sp_pine_maritime` | 12.62 km² | 5.635 | 0 | 0 | 2.352 | 2.76 | 0 | 0 | 0 | 24.4 | 6.73 | 0 |
| `sp_pine_aleppo` | 0 km² | 0 | 0.07 | 0 | 2.473 | 0 | 0 | 0 | 0 | 0 | 0 | 77.83 |
| `sp_pine_scots` | 0 km² | 2.898 | 0.705 | 0.3725 | 2.953 | 0.3625 | 0.365 | 22.66 | 0 | 0 | 0 | 0 |
| `sp_pine_black` | 0.26 km² | 5.177 | 2.55 | 2.795 | 35.38 | 3.42 | 14.52 | 0 | 0.165 | 0 | 0.145 | 0 |
| `sp_pine_mountain` | 0 km² | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `sp_pine_other` | 0.9975 km² | 0 | 0.025 | 0.595 | 0.59 | 0 | 0 | 0 | 0 | 0 | 0 | 0.205 |
| `sp_pine_mixed` | 0 km² | 0.8175 | 0.3675 | 0.21 | 4.773 | 0.1775 | 1.11 | 0 | 0 | 0.025 | 0.075 | 0.995 |
| `sp_fir_spruce` | 0 km² | 0 | 0.0275 | 0.04 | 1.893 | 0 | 1.675 | 26.17 | 0 | 0 | 0 | 0 |
| `sp_douglas` | 0 km² | 0.2325 | 1.62 | 3.2 | 2.915 | 0.175 | 0.5825 | 5.14 | 0.1675 | 0 | 0 | 0 |
| `sp_larch` | 0 km² | 0 | 0 | 0 | 0 | 0 | 0.0625 | 1.105 | 0 | 0 | 0 | 0 |
| `sp_conifer_mixed` | 0.755 km² | 0.5425 | 0.4 | 1.438 | 13.68 | 0.17 | 2.3 | 19.74 | 0.065 | 1.033 | 0.185 | 28.68 |
| `sp_oak_evergreen` | 0 km² | 0 | 0 | 0 | 26.51 | 0 | 0 | 0 | 0 | 0 | 0 | 0.155 |
| `sp_oak_deciduous` | 48.78 km² | 63.81 | 80.31 | 34.26 | 78.9 | 25.18 | 51.78 | 15.31 | 4.645 | 0.1375 | 38.27 | 0.965 |
| `sp_beech` | 0 km² | 0 | 0 | 0.61 | 10.19 | 0 | 7.657 | 54.35 | 0 | 0 | 0 | 0 |
| `sp_chestnut` | 0.1025 km² | 0.195 | 0 | 3.18 | 0.7 | 0.395 | 0 | 0 | 0 | 0 | 1.405 | 0 |
| `sp_robinia` | 1.327 km² | 0.6025 | 0.1025 | 0.0875 | 0 | 0.37 | 0.6275 | 0.1075 | 0.3175 | 0.03 | 4.883 | 0 |
| `sp_poplar` | 9.195 km² | 1.58 | 1.38 | 0.0225 | 0.3975 | 3.023 | 0.8 | 0.1675 | 4.15 | 0.44 | 5.535 | 0.0075 |
| `sp_broadleaf_mixed` | 75.57 km² | 81.38 | 33.15 | 130.6 | 100.6 | 107.9 | 134.3 | 62.14 | 39.06 | 16.97 | 101 | 15.03 |
| `sp_mixed` | 17.1 km² | 10.53 | 2.015 | 21.53 | 67.94 | 3.092 | 27.93 | 66.22 | 0.37 | 7.965 | 13.73 | 43.18 |
| `fuel_broadleaf_decid` | 123.9 km² | 132.1 | 112.7 | 167.6 | 152.2 | 132.3 | 186 | 131 | 44.04 | 16.76 | 141.8 | 0.9669 |
| `fuel_broadleaf_med` | 0 km² | 0 | 0 | 0 | 16.74 | 0 | 0 | 0 | 0 | 0 | 0 | 7.111 |
| `fuel_oak_evergreen` | 0 km² | 0 | 0 | 0 | 26.45 | 0 | 0 | 0 | 0 | 0 | 0 | 0.1538 |
| `fuel_pine_maritime` | 12.68 km² | 5.664 | 0 | 0 | 2.333 | 2.751 | 0 | 0 | 0 | 24.4 | 6.811 | 0 |
| `fuel_pine_aleppo` | 0 km² | 0 | 0.07563 | 0 | 2.517 | 0 | 0 | 0 | 0 | 0 | 0 | 77.98 |
| `fuel_pine_mountain` | 1.264 km² | 8.788 | 3.662 | 3.962 | 43.59 | 3.995 | 15.94 | 22.66 | 0.1719 | 0.02625 | 0.235 | 1.199 |
| `fuel_fir_spruce_douglas` | 0 km² | 0.2331 | 1.697 | 3.267 | 4.724 | 0.1769 | 2.306 | 31.32 | 0.1688 | 0 | 0 | 0 |
| `fuel_larch` | 0 km² | 0 | 0 | 0 | 0 | 0 | 0.05875 | 1.102 | 0 | 0 | 0 | 0 |
| `fuel_conifer_mixed` | 0.3938 km² | 0.3769 | 0.405 | 1.438 | 7.153 | 0.1625 | 1.691 | 19.68 | 0.05438 | 0.105 | 0.07688 | 2.792 |
| `fuel_mixed` | 16.05 km² | 9.903 | 1.99 | 21.56 | 51.08 | 3.176 | 24.94 | 66.05 | 0.3781 | 7.569 | 13.29 | 20.4 |
| `fuel_open_forest` | 3.521 km² | 14.68 | 0.8694 | 0.995 | 44.6 | 1.336 | 12.1 | 0.5269 | 0.01625 | 1.678 | 3.893 | 56.67 |
| `fuel_heath_med` | 0 km² | 0 | 0 | 0 | 18.41 | 0 | 0 | 0 | 0 | 0 | 0 | 94.39 |
| `fuel_heath_other` | 3.814 km² | 19.53 | 1.029 | 3.683 | 20.72 | 3.245 | 1.86 | 0.3663 | 0.2862 | 4.754 | 7.903 | 0.006875 |
| `fuel_grass` | 0 km² | 6.661 | 0.3825 | 0.03312 | 0.4306 | 0 | 0.3562 | 0.7912 | 0 | 1.942 | 0 | 0.905 |
| `fuel_px` | 629 px | 1195 | 1369 | 1776 | 2008 | 1316 | 2670 | 2416 | 420 | 509 | 909 | 2055 |
| `fuel_pure_share` | 0.1987 | 0.3061 | 0.5763 | 0.4399 | 0.2697 | 0.454 | 0.5654 | 0.4688 | 0.4757 | 0.4609 | 0.2548 | 0.4079 |
| `holiday_pop_share` | 0 | 1 | 0.7192 | 1 | 0 | 1 | 0.258 | 0.9959 | 0 | 1 | 1 | 1 |
| `holiday_zone_a` | 0 | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 0 | 1 | 1 | 1 |
| `holiday_zone_b` | 0 | 1 | 1 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 1 | 1 |
| `holiday_zone_c` | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 1 | 1 |
| `summer_holiday` | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 1 | 1 |
| `short_holiday` | 0 | 0 | 1 | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| `public_holiday` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `bridge_day` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `long_weekend` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| `t_mean` | 21.91 °C | 23.53 | 5.405 | 11.69 | 12.87 | 12.87 | 0.1182 | 16.31 | 22.4 | 19.95 | 27.04 | 27.31 |
| `t_min` | 17.17 °C | 18.87 | -0.221 | 7.494 | 8.856 | 12.5 | -0.9777 | 15.75 | 17.1 | 19.33 | 21.75 | 23.61 |
| `t_max` | 28.14 °C | 29.64 | 10.61 | 18 | 17.86 | 14.28 | 1.25 | 17.92 | 27.65 | 21.02 | 31.91 | 30.86 |
| `rain` | 0 mm | 46.53 | 0 | 0 | 0.1206 | 18.16 | 0.6448 | 8.854 | 0 | 12.5 | 0 | 0 |
| `snow` | 0 mm | 0 | 0 | 0 | 0 | 0 | 3.475 | 0 | 0 | 0 | 0 | 0 |
| `wind` | 1.588 m/s | 2.382 | 2.514 | 1.587 | 1.238 | 2.783 | 2.146 | 2.753 | 2.386 | 2.6 | 3.042 | 6.592 |
| `rh` | 76.1 % | 70.97 | 54.73 | 70.76 | 82.58 | 92.94 | 91.21 | 89.87 | 70.81 | 89.19 | 51.88 | 44.39 |
| `q` | 12.27 g/kg | 12.84 | 3.006 | 6.2 | 7.902 | 8.623 | 3.607 | 10.71 | 11.76 | 12.89 | 11.22 | 9.971 |
| `sw_rad` | 2627.4 J/cm² | 922.8 | 2745.2 | 347.4 | 868.3 | 401.9 | 300.4 | 988.1 | 2418.3 | 869.7 | 3138.7 | 2827.1 |
| `lw_rad` | 3436.8 J/cm² | 3335.1 | 1973.6 | 2741.5 | 2964.7 | 3126.5 | 2600.0 | 3219.3 | 3152.4 | 3491.7 | 3230.9 | 3178.7 |
| `etp` | 5.049 mm | 3.048 | 3.279 | 1.333 | 1.295 | 0.7965 | 0.4195 | 1.941 | 5.074 | 1.8 | 7.353 | 8.595 |
| `evap` | 3.693 mm | 2.402 | 2.745 | 0.1 | 0.7775 | 0.8095 | 0.309 | 2.661 | 4.429 | 2.112 | 3.348 | 0.411 |
| `swi` | 0.5619 | 0.2311 | 0.594 | 0.3651 | 0.2136 | 0.3408 | 1.006 | 0.7202 | 0.7326 | 0.3946 | 0.4219 | 0.0714 |
| `wg_root` | 0.2644 | 0.1904 | 0.2762 | 0.2367 | 0.1944 | 0.2241 | 0.3406 | 0.2792 | 0.2939 | 0.2317 | 0.2573 | 0.187 |
| `snow_depth` | 0 m | 0 | 0 | 0 | 0 | 0 | 0.00254 | 0 | 0 | 0 | 0 | 0 |
| `rain_3d` | 0.0168 mm | 0 | 0 | 1.27 | 7.642 | 13.21 | 7.512 | 15.88 | 0.8485 | 6.7 | 0 | 0 |
| `rain_7d` | 0.03225 mm | 4.755 | 0.2851 | 2.084 | 7.902 | 20.35 | 21.02 | 44.17 | 24.77 | 8.5 | 3.138 | 0 |
| `rain_30d` | 89.62 mm | 61.26 | 41.38 | 17.96 | 41.8 | 68.96 | 94.31 | 113 | 76.27 | 16.11 | 69 | 0.1717 |
| `days_since_rain` | 12 days | 4 | 19 | 3 | 3 | 1 | 2 | 1 | 4 | 1 | 7 | 33 |
| `t_max_7d` | 26.85 °C | 25.8 | 13.71 | 16.8 | 19.81 | 18.5 | 8.159 | 20.35 | 20.89 | 25.42 | 24.85 | 33.59 |
| `rh_7d` | 71.8 % | 71.76 | 71.67 | 80.14 | 78.22 | 85.52 | 91.31 | 83.45 | 82.81 | 75.99 | 75.58 | 57.42 |
| `swi_prev` | 0.5785 | 0.1475 | 0.6057 | 0.3669 | 0.217 | 0.3072 | 1.015 | 0.7059 | 0.7534 | 0.3335 | 0.4355 | 0.07316 |
| `vi_px` | 629 px | 1195 | 1369 | 1775 | 2008 | 1310 | 2562 | 2415 | 420 | 507 | 909 | 2040 |
| `vi_valid_share` | 1 | 1 | 1 | 0.9994 | 1 | 0.9954 | 0.9596 | 0.9996 | 1 | 0.9961 | 1 | 0.9927 |
| `vi_prev_share` | 0 | 0 | 0 | 0 | 0 | 0.02824 | 0.03747 | 0 | 0.2619 | 0.04339 | 0 | 0.002451 |
| `ndvi_pct` | 0.7223 | 0.6115 | 0.2697 | 0.6133 | 0.6369 | 0.5768 | 0.1931 | 0.8213 | 0.7516 | 0.755 | 0.789 | 0.2705 |
| `ndvi_pct_p10` | 0.4559 | 0.4044 | 0.1044 | 0.5091 | 0.4278 | 0.3596 | 0.05145 | 0.6237 | 0.5209 | 0.4758 | 0.5487 | 0.02393 |
| `ndvi_extreme` | 0.004769 | 0.009205 | 0.08619 | 0.002817 | 0.006474 | 0.02137 | 0.283 | 0.0008282 | 0.002381 | 0.02959 | 0.006601 | 0.2873 |
| `nbr_pct` | 0.6393 | 0.5683 | 0.2229 | 0.5644 | 0.6397 | 0.5619 | 0.238 | 0.7567 | 0.7931 | 0.7078 | 0.6673 | 0.2834 |
| `nbr_pct_p10` | 0.4039 | 0.3001 | 0.07947 | 0.3116 | 0.3223 | 0.2661 | 0.07857 | 0.5352 | 0.5602 | 0.4288 | 0.4566 | 0.04314 |
| `nbr_extreme` | 0.004769 | 0.01339 | 0.1841 | 0.01521 | 0.01444 | 0.01908 | 0.1409 | 0.0004141 | 0 | 0.01578 | 0.0022 | 0.2402 |
| `dry_gap` | -0.08299 | -0.04321 | -0.04677 | -0.04892 | 0.002805 | -0.01492 | 0.04482 | -0.06464 | 0.04152 | -0.04727 | -0.1217 | 0.01291 |
| `burnt_1y` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `burnt_5y` | 0 | 0 | 0 | 0.0005631 | 0 | 0 | 0 | 0.0004139 | 0 | 0 | 0 | 0 |
| `vi_age` | 3 days | 3 | 14 | 2 | 2 | 4 | 8 | 11 | 1 | 6 | 6 | 15 |
| `fire` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 |
| `n_fires` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 2 |
| `area_m2` | 0 m² | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 700 | 600 |
