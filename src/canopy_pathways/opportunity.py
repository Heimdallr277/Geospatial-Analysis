"""Planting-opportunity screening for individual neighborhoods.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, replace

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from affine import Affine
from rasterio import features
from shapely.geometry import shape
from shapely.ops import unary_union

from . import focal
from .config import CELL_M, CRS


@dataclass(frozen=True)
class Rules:
    """Screening parameters. Every value is a judgment, so each one has a sensitivity run."""

    tree_clearance_m: float = 5.0   # ground this close to an inventoried tree counts as occupied
    closed_canopy_pct: float = 50.0  # 10 m cells at or above this cover count as canopied
    min_width_m: float = 4.0        # strips narrower than this are removed
    min_patch_m2: float = 50.0      # smallest patch kept on the shortlist
    focal_radius_m: float = 100.0   # neighborhood used to describe the surroundings
    poor_focal_pct: float = 10.0    # surroundings below this mean cover are "canopy-poor"
    benchmark_pct: float = 30.0     # surroundings below the citywide benchmark still need canopy
    low_woodland_pct: float = 30.0  # registered woodland below this mapped cover is listed for a check
    roomy_radius_m: float = 5.0     # inscribed radius that leaves room for a large-crowned tree
    tree_margin_m: float = 25.0     # trees this far outside the boundary still occupy ground
    owner_prefix: str = "BOR"       # recorded owner must be the municipal public-space department
    shortlist_n: int = 5            # patches per neighborhood put forward for a first visit


DEFAULT_RULES = Rules()  # frozen, so one shared default is safe

SENSITIVITY = {
    "tree_clearance_m": (3.0, 8.0),
    "closed_canopy_pct": (30.0, 70.0),
    "min_width_m": (3.0, 6.0),
    "min_patch_m2": (25.0, 100.0),
}

MAIN_CLASS = {
    "gazon": "open", "schraal gras": "open", "schraal gras - natuurlijk": "open",
    "sierplantsoen": "shrub", "bos": "woody", "bosplantsoen": "woody", "riet": "reserved",
    "braak": "other", "onbeplant": "other", "overig": "other", "verharding": "other", "zand": "other",
}
RESERVED_PATTERN = (r"speelveld|sportveld|trapveld|honden|dierenweide|begrazing|weiland|akker|volkstuin|"
                    r"hooiland|bloemenweide|verkeerskop|grasweg|landbouwweg|kunstgras|speelondergrond|heide|"
                    r"vochtig|natte ruigte|oeverrand|riet")
# Fallback for labels outside the known main categories; first match wins.
CLASS_PATTERNS: tuple[tuple[str, str], ...] = (
    ("woody", r"bos|boom|houtwal|houtsingel|singel|struweel"),
    ("shrub", r"heester|haag|hagen|bodembedekk|vaste plant|rozen|roos|plantvak|sierbeplant|struik|perk|beplanting"),
    ("open", r"gazon|gras|berm|kruid"),
    ("other", r"water|verhard|zand|braak|onbeplant|mulch"),
)

GREEN_FIELDS = ("objectid", "buurt", "straat", "eigenaar", "beheerder", "hoofd_categorie",
                "categorie", "aanleg_jaar", "terrein_helling", "maatregel", "oppervlakte")
TREE_FIELDS = {
    "tree_id": ("boomnummer", "objectid", "id", "boom_id", "nummer"),
    "species": ("boomsoort", "latijnse_naam", "soortnaam", "wetenschappelijke_naam"),
    "species_nl": ("boomsoort_nederlands", "nederlandse_naam", "soortnaam_nl"),
    "plant_year": ("plantjaar", "aanleg_jaar", "aanlegjaar", "plant_jaar"),
    "status": ("status_ter_indicatie", "status", "boomstatus"),
    "height": ("boomhoogte", "hoogte", "hoogteklasse"),
    "crown": ("kroondiameter", "kroon_diameter", "kroondiameterklasse"),
    "owner": ("eigenaar",),
    "manager": ("beheerder",),
    "target_form": ("eindbeeld",),
    "aftercare": ("nazorgboom",),
}

ON_SITE_CHECKS = (
    ("Use", "Is the ground a play, sports, event or dog-walking lawn, a market or terrace "
            "edge, or a route people cut across?"),
    ("Below ground", "Cables, pipes, sewers and district-heating lines (KLIC request), "
                     "foundations, parking decks and other structures under the surface."),
    ("Water", "Does the lawn store or infiltrate rainwater (wadi, swale, overflow zone)? "
              "Seasonal wetness and compaction."),
    ("Rooting space", "Soil depth and quality, the rootable volume a tree could reach, and "
                      "whether pavement nearby would have to be opened."),
    ("Clearances", "Distance to facades and windows, street lights, signs, cameras, "
                   "overhead lines, fire-service access and sight lines at junctions."),
    ("Existing trees", "Trees planted or removed since the inventory date, private trees on "
                       "the edge, and the crown spread of neighbors measured on site."),
    ("Ownership", "Whether the mapped owner and manager are current and whether leases or "
                  "building plans apply."),
    ("Ecology and design", "Flower-rich or extensively mown grass, protected species, "
                           "heritage setting and the design intent of the space."),
)


def _year(value) -> float:
    m = re.search(r"(1[89]\d{2}|20\d{2})", "" if value is None else str(value))
    return float(m.group(1)) if m else np.nan


def _upper_number(value) -> float:
    """Largest number in a value such as ``8``, ``'5-10 m'`` or ``'> 15'``; NaN if none."""
    numbers = re.findall(r"\d+(?:[.,]\d+)?", "" if value is None else str(value))
    return max(float(n.replace(",", ".")) for n in numbers) if numbers else np.nan


def _text(value) -> str:
    return "" if value is None or (isinstance(value, float) and np.isnan(value)) else str(value).strip().lower()


def classify(categorie, hoofd_categorie=None) -> str:
    """Map the municipal vegetation labels to a screening class (see MAIN_CLASS)."""
    cat, main = _text(categorie), _text(hoofd_categorie)
    if not cat and not main:
        return "unclassified"
    if cat and re.search(RESERVED_PATTERN, cat):
        return "reserved"
    if main in MAIN_CLASS:
        return MAIN_CLASS[main]
    for text in (cat, main):
        for name, pattern in CLASS_PATTERNS:
            if text and re.search(pattern, text):
                return name
    return "unclassified"


def normalize_green(gdf: gpd.GeoDataFrame, owner_prefix: str = Rules.owner_prefix) -> gpd.GeoDataFrame:
    """Lower-case the field names, reproject, repair and keep polygon parts only."""
    if gdf.crs is None:
        raise ValueError("Public green layer has no coordinate reference system")
    gdf = gdf.rename(columns={c: c.lower().replace(".", "_") for c in gdf.columns}).to_crs(CRS)
    keep = [c for c in GREEN_FIELDS if c in gdf.columns]
    out = gdf[keep + ["geometry"]].copy()
    out["geometry"] = shapely.make_valid(out.geometry.values)
    out = out.explode(index_parts=False)
    out = out[out.geom_type == "Polygon"].reset_index(drop=True)
    out["green_class"] = [classify(c, h) for c, h in zip(
        out.get("categorie", pd.Series(index=out.index, dtype=object)),
        out.get("hoofd_categorie", pd.Series(index=out.index, dtype=object)), strict=True)]
    if "eigenaar" in out and owner_prefix:      # open ground held by another party is set apart
        ours = out["eigenaar"].map(_text).str.startswith(owner_prefix.lower())
        out.loc[(out["green_class"] == "open") & ~ours, "green_class"] = "open_other_owner"
    if "aanleg_jaar" in out:
        out["aanleg_jaar"] = out["aanleg_jaar"].map(_year)
    return out


def normalize_trees(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """One point per inventoried tree with whichever of the optional fields exist."""
    if gdf.crs is None:
        raise ValueError("Tree inventory has no coordinate reference system")
    gdf = gdf.rename(columns={c: c.lower().replace(".", "_") for c in gdf.columns}).to_crs(CRS)
    out = gpd.GeoDataFrame(geometry=gdf.geometry.representative_point(), crs=CRS)
    for name, candidates in TREE_FIELDS.items():
        source = next((c for c in candidates if c in gdf.columns), None)
        if source is not None:
            out[name] = gdf[source].values
    if "plant_year" in out:
        out["plant_year"] = out["plant_year"].map(_year)
    for name in ("height", "crown"):
        if name in out:
            out[f"{name}_m"] = out[name].map(_upper_number)
            out[name] = out[name].astype(str)
    return out[~out.geometry.is_empty].reset_index(drop=True)


def focus_buurten(city: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """The two screening extremes: lowest cover, and largest crown-area shortfall to 30%."""
    ranked = city[city["group"] == "ranked"]
    picks = [(ranked["cover_pct"].idxmin(), "Lowest canopy cover"),
             (ranked["ha_30"].idxmax(), "Largest crown area needed for 30%")]
    cols = ["buurtcode", "buurtnaam", "residents", "area_ha", "cover_pct", "crown_ha", "ha_30",
            "residents_per_ha", "geometry"]
    out = city.loc[[i for i, _ in picks], cols].copy()
    out["selected_for"] = [why for _, why in picks]
    return out.reset_index(drop=True)


@dataclass
class Window:
    """The part of the 10 m raster around one neighborhood, with a 1 m working grid."""

    cover: np.ndarray
    focal_pct: np.ndarray
    transform: Affine
    fine: Affine
    fine_shape: tuple[int, int]


def window(cover: np.ndarray, focal_pct: np.ndarray, transform: Affine, geom, margin_m: float = 50.0) -> Window:
    x0, y0, x1, y1 = geom.bounds
    c0 = max(int(math.floor((x0 - margin_m - transform.c) / CELL_M)), 0)
    c1 = min(int(math.ceil((x1 + margin_m - transform.c) / CELL_M)), cover.shape[1])
    r0 = max(int(math.floor((transform.f - (y1 + margin_m)) / CELL_M)), 0)
    r1 = min(int(math.ceil((transform.f - (y0 - margin_m)) / CELL_M)), cover.shape[0])
    origin = (transform.c + c0 * CELL_M, transform.f - r0 * CELL_M)
    step = int(CELL_M)
    return Window(cover[r0:r1, c0:c1], focal_pct[r0:r1, c0:c1],
                  Affine(CELL_M, 0, origin[0], 0, -CELL_M, origin[1]),
                  Affine(1, 0, origin[0], 0, -1, origin[1]), ((r1 - r0) * step, (c1 - c0) * step))


def canopy_summary(win: Window, geom, rules: Rules = DEFAULT_RULES) -> dict:
    """What the 10 m map alone says about one neighborhood (cell-center rule)."""
    inside = features.rasterize([(geom, 1)], out_shape=win.cover.shape, transform=win.transform,
                                fill=0, dtype="uint8").astype(bool)
    cover, near = win.cover[inside], win.focal_pct[inside]
    cell_ha = CELL_M * CELL_M / 1e4
    return {
        "cells": int(inside.sum()),
        "cover_pct": float(cover.mean()),
        "crown_ha": float(cover.sum() / 100 * cell_ha),
        "blank_cell_share_pct": float((cover == 0).mean() * 100),
        "closed_canopy_ha": float((cover >= rules.closed_canopy_pct).sum() * cell_ha),
        "canopy_poor_ground_ha": float((near < rules.poor_focal_pct).sum() * cell_ha),
        "canopy_poor_ground_pct": float((near < rules.poor_focal_pct).mean() * 100),
        "median_cover_within_radius_pct": float(np.median(near)),
    }


def closed_canopy(win: Window, threshold_pct: float):
    """Union of the 10 m cells at or above the threshold, as a polygon."""
    mask = win.cover >= threshold_pct
    if not mask.any():
        return shapely.Polygon()
    parts = [shape(g) for g, _ in features.shapes(mask.astype("uint8"), mask=mask, transform=win.transform)]
    return unary_union(parts)


def tree_zones(trees: gpd.GeoDataFrame, rules: Rules):
    """Ground treated as occupied by inventoried trees: clearance or half the recorded crown."""
    if trees.empty:
        return shapely.Polygon()
    radius = np.full(len(trees), rules.tree_clearance_m)
    if "crown_m" in trees:
        radius = np.fmax(radius, trees["crown_m"].to_numpy(float) / 2)
    return unary_union(shapely.buffer(trees.geometry.values, radius, quad_segs=16))


def _opened(geom, width_m: float):
    """Remove parts narrower than ``width_m``: erode, grow back with square corners, clip."""
    r = width_m / 2
    return geom.buffer(-r).buffer(r, join_style="mitre").intersection(geom)


def _zonal_mean(win: Window, geoms, values: np.ndarray) -> np.ndarray:
    """Area-weighted mean of a 10 m surface over each geometry, on the 1 m working grid."""
    labels = features.rasterize([(g, i + 1) for i, g in enumerate(geoms)], out_shape=win.fine_shape,
                                transform=win.fine, fill=0, dtype="int32")
    step = int(CELL_M)
    fine = np.repeat(np.repeat(values, step, axis=0), step, axis=1)
    n = np.bincount(labels.ravel(), minlength=len(geoms) + 1)[1:]
    s = np.bincount(labels.ravel(), weights=fine.ravel(), minlength=len(geoms) + 1)[1:]
    out = np.divide(s, n, out=np.full(len(geoms), np.nan), where=n > 0)
    for i in np.flatnonzero(n == 0):            # slivers that miss every 1 m cell center
        pt = geoms[i].representative_point()
        col, row = ~win.fine * (pt.x, pt.y)
        if 0 <= int(row) < fine.shape[0] and 0 <= int(col) < fine.shape[1]:
            out[i] = fine[int(row), int(col)]
    return out


PATCH_COLUMNS = ["patch_id", "rank", "tier", "shortlist", "place", "area_m2", "inner_radius_m", "canopy_pct_2022",
                 "cover_within_radius_pct", "trees_within_15m", "nearest_tree_m", "straat", "categorie",
                 "hoofd_categorie", "eigenaar", "beheerder", "maatregel", "slope_share_pct", "source_polygons",
                 "poor_surroundings", "below_benchmark", "roomy", "rank_by_area", "rank_by_gap_weighted_area",
                 "x_rd", "y_rd", "lat", "lon", "why", "checks", "geometry"]


def candidate_ground(green: gpd.GeoDataFrame, trees: gpd.GeoDataFrame, win: Window, boundary,
                     rules: Rules = DEFAULT_RULES, describe: bool = True) -> gpd.GeoDataFrame:
    """Open public green that is free of inventoried trees and mapped closed canopy.
    """
    open_green = green[green["green_class"] == "open"]
    empty = gpd.GeoDataFrame({c: [] for c in PATCH_COLUMNS}, geometry="geometry", crs=CRS)
    if open_green.empty:
        return empty
    ground = unary_union(open_green.geometry.values).intersection(boundary)
    near = trees[trees.geometry.within(boundary.buffer(rules.tree_margin_m))] if len(trees) else trees
    occupied = unary_union([tree_zones(near, rules), closed_canopy(win, rules.closed_canopy_pct)])
    free = _opened(ground.difference(occupied), rules.min_width_m)
    parts = [p for p in shapely.get_parts(free) if p.geom_type == "Polygon" and p.area >= rules.min_patch_m2]
    if not parts:
        return empty
    out = gpd.GeoDataFrame(geometry=parts, crs=CRS)
    out["area_m2"] = out.area.round(1)
    if not describe:
        return out
    out["inner_radius_m"] = shapely.length(shapely.maximum_inscribed_circle(out.geometry.values, 0.1)).round(1)
    out["canopy_pct_2022"] = _zonal_mean(win, parts, win.cover).round(1)
    out["cover_within_radius_pct"] = _zonal_mean(win, parts, win.focal_pct).round(1)
    if len(near):
        tree_index = shapely.STRtree(near.geometry.values)
        out["trees_within_15m"] = [len(tree_index.query(p, predicate="dwithin", distance=15.0)) for p in parts]
        out["nearest_tree_m"] = [round(float(p.distance(near.geometry.values[tree_index.nearest(p)])), 1) for p in parts]
    else:
        out["trees_within_15m"], out["nearest_tree_m"] = 0, np.nan
    out = out.join(_source_attributes(out, open_green))
    points = out.geometry.representative_point()
    out["place"] = place_names(points, out["straat"], green)
    out["x_rd"], out["y_rd"] = points.x.round().astype(int), points.y.round().astype(int)
    wgs = points.to_crs(4326)
    out["lat"], out["lon"] = wgs.y.round(6), wgs.x.round(6)
    out["poor_surroundings"] = out["cover_within_radius_pct"] < rules.poor_focal_pct
    out["below_benchmark"] = out["cover_within_radius_pct"] < rules.benchmark_pct
    out["roomy"] = out["inner_radius_m"] >= rules.roomy_radius_m
    out["tier"] = np.select([out["below_benchmark"] & out["roomy"], out["below_benchmark"] | out["roomy"]], ["A", "B"], "C")
    # Two other orderings, kept to show how far the shortlist depends on the ordering rule.
    weighted = out["area_m2"] * (rules.benchmark_pct - out["cover_within_radius_pct"]).clip(lower=0) / rules.benchmark_pct
    out["rank_by_area"] = out["area_m2"].rank(ascending=False, method="first").astype(int)
    out["rank_by_gap_weighted_area"] = weighted.rank(ascending=False, method="first").astype(int)
    out = out.sort_values(["tier", "area_m2"], ascending=[True, False]).reset_index(drop=True)
    out["rank"] = np.arange(1, len(out) + 1)
    out["shortlist"] = out["rank"] <= rules.shortlist_n
    out["patch_id"] = [f"P{r:03d}" for r in out["rank"]]
    out["why"] = [_why(row, rules) for row in out.itertuples()]
    out["checks"] = [_checks(row) for row in out.itertuples()]
    return out[PATCH_COLUMNS]


def place_names(points: gpd.GeoSeries, streets: pd.Series, green: gpd.GeoDataFrame, reach_m: float = 100.0) -> list[str]:
    """The recorded street, or the nearest street recorded on any register polygon within reach."""
    named = green[green["straat"].notna() & ~green["straat"].astype(str).str.startswith("Buitengebied")] \
        if "straat" in green else green.iloc[:0]
    index = shapely.STRtree(named.geometry.values) if len(named) else None
    out = []
    for point, street in zip(points, streets, strict=True):
        if isinstance(street, str) and street and not street.startswith("Buitengebied"):
            out.append(street)
            continue
        hit = index.query_nearest(point, max_distance=reach_m) if index is not None else []
        out.append(f"near {named['straat'].iloc[int(hit[0])]}" if len(hit) else "street not recorded")
    return out


ATTRIBUTES = ("straat", "categorie", "hoofd_categorie", "eigenaar", "beheerder", "maatregel")


def _source_attributes(patches: gpd.GeoDataFrame, open_green: gpd.GeoDataFrame) -> pd.DataFrame:
    """Attributes of the register polygon covering most of each patch, and the share on a slope."""
    fields = [c for c in (*ATTRIBUTES, "terrein_helling") if c in open_green.columns]
    pieces = gpd.overlay(patches[["geometry"]].reset_index(names="patch"), open_green[fields + ["geometry"]],
                         how="intersection", keep_geom_type=True)
    pieces["piece_m2"] = pieces.area
    top = pieces.sort_values("piece_m2", ascending=False).drop_duplicates("patch").set_index("patch")
    out = top.reindex(patches.index)[[c for c in ATTRIBUTES if c in fields]].copy()
    for name in ATTRIBUTES:
        if name not in out:
            out[name] = None
    total = pieces.groupby("patch")["piece_m2"].sum()
    if "terrein_helling" in pieces:
        sloped = ~pieces["terrein_helling"].map(_text).isin(["", "horizontaal"])
        on_slope = pieces[sloped].groupby("patch")["piece_m2"].sum()
        out["slope_share_pct"] = (on_slope / total * 100).reindex(patches.index).fillna(0).round(0)
    else:
        out["slope_share_pct"] = 0.0
    out["source_polygons"] = pieces.groupby("patch").size().reindex(patches.index).fillna(0).astype(int)
    return out


def _checks(row) -> str:
    """Desk-visible reasons for caution, taken from the register attributes of the patch."""
    notes = []
    if row.slope_share_pct >= 25:
        notes.append(f"{row.slope_share_pct:.0f}% of the patch is recorded as a slope")
    if "natuur" in _text(row.beheerder):
        notes.append("managed as nature (BOR Natuur): check ecological objectives")
    if _text(row.hoofd_categorie).startswith("schraal") or "kruidenrijk" in _text(row.categorie):
        notes.append("herb-rich or low-nutrient grass: check ecological value")
    if row.canopy_pct_2022 >= 20:
        notes.append(f"{row.canopy_pct_2022:.0f}% mapped tree cover on the patch in 2022")
    if row.trees_within_15m == 0:
        notes.append("no inventoried tree within 15 m: check why")
    return "; ".join(notes)


def _why(row, rules: Rules) -> str:
    radius = int(rules.focal_radius_m)
    around = (f"canopy-poor surroundings ({row.cover_within_radius_pct:.0f}% cover within {radius} m)"
              if row.poor_surroundings else f"{row.cover_within_radius_pct:.0f}% cover within {radius} m"
              + ("" if row.below_benchmark else f", at or above the {rules.benchmark_pct:.0f}% benchmark"))
    room = (f"room for large crowns (inscribed radius {row.inner_radius_m:.0f} m)" if row.roomy
            else f"narrow (inscribed radius {row.inner_radius_m:.1f} m)")
    return f"{row.area_m2:,.0f} m² of open public green; {around}; {room}"


def street_summary(patches: gpd.GeoDataFrame) -> pd.DataFrame:
    """Candidate ground by street, the unit a planner would schedule a visit for."""
    if patches.empty:
        return pd.DataFrame(columns=["straat", "patches", "area_m2", "largest_m2", "best_rank", "best_tier"])
    g = patches.assign(straat=patches["place"].str.removeprefix("near ")).groupby("straat")
    out = g.agg(patches=("area_m2", "size"), area_m2=("area_m2", "sum"), largest_m2=("area_m2", "max"),
                best_rank=("rank", "min"), best_tier=("tier", "min")).reset_index()
    return out.sort_values("best_rank").reset_index(drop=True)


def class_areas(green: gpd.GeoDataFrame, boundary) -> pd.DataFrame:
    """Area of public green inside the boundary by screening class and municipal category."""
    clipped = green.assign(geometry=green.geometry.intersection(boundary))
    clipped = clipped[~clipped.geometry.is_empty]
    clipped = clipped.assign(area_m2=clipped.area, categorie=clipped.get("categorie", "").fillna("(blank)"))
    if "canopy_pct_2022" not in clipped:
        clipped["canopy_pct_2022"] = np.nan
    clipped["crown_m2"] = clipped["area_m2"] * clipped["canopy_pct_2022"].fillna(0) / 100
    out = clipped.groupby(["green_class", "categorie"], dropna=False).agg(
        polygons=("area_m2", "size"), area_m2=("area_m2", "sum"), crown_m2=("crown_m2", "sum")).reset_index()
    out["canopy_pct_2022"] = (out.pop("crown_m2") / out["area_m2"] * 100).round(1)
    return out.sort_values(["green_class", "area_m2"], ascending=[True, False]).reset_index(drop=True)


def sensitivity(green, trees, win: Window, boundary, rules: Rules = DEFAULT_RULES) -> pd.DataFrame:
    """Total candidate ground when one screening parameter moves and the others stay put."""
    def total(r):
        patches = candidate_ground(green, trees, win, boundary, r, describe=False)
        return len(patches), float(patches["area_m2"].sum()) if len(patches) else 0.0
    rows = [("default", "", *total(rules))]
    for name, values in SENSITIVITY.items():
        rows += [(name, v, *total(replace(rules, **{name: v}))) for v in values]
    out = pd.DataFrame(rows, columns=["parameter", "value", "patches", "candidate_m2"])
    out["change_pct"] = (out["candidate_m2"] / max(out.loc[0, "candidate_m2"], 1e-9) - 1) * 100
    return out


def _clip_parts(green: gpd.GeoDataFrame, geom, win: Window) -> gpd.GeoDataFrame:
    """Register polygons cut to the neighborhood, one row per part, with area and mapped cover."""
    local = green[green.geometry.intersects(geom)].copy()
    local["geometry"] = local.geometry.intersection(geom)
    local = local[~local.geometry.is_empty].explode(index_parts=False)
    local = local[local.geom_type == "Polygon"].reset_index(drop=True)
    local["area_m2"] = local.area.round(1)
    cover = _zonal_mean(win, list(local.geometry), win.cover) if len(local) else np.array([])
    local["canopy_pct_2022"] = np.round(cover, 1)
    return local


def _listing(parts: gpd.GeoDataFrame, green: gpd.GeoDataFrame, n: int) -> list[dict]:
    """The largest polygons of a selection as plain records with a place name and coordinates."""
    top = parts.sort_values("area_m2", ascending=False).head(n)
    points = top.geometry.representative_point()
    places = place_names(points, top.get("straat", pd.Series(index=top.index, dtype=object)), green)
    rows = []
    for row, point, place in zip(top.itertuples(), points, places, strict=True):
        rows.append({"objectid": int(row.objectid) if hasattr(row, "objectid") else None, "place": place,
                     "area_m2": float(row.area_m2), "canopy_pct_2022": float(row.canopy_pct_2022),
                     "categorie": getattr(row, "categorie", None), "laid_out": getattr(row, "aanleg_jaar", None),
                     "eigenaar": getattr(row, "eigenaar", None), "beheerder": getattr(row, "beheerder", None),
                     "x_rd": round(point.x), "y_rd": round(point.y)})
    return [{k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()} for r in rows]


def screen(buurt, green: gpd.GeoDataFrame, trees: gpd.GeoDataFrame, cover: np.ndarray,
           transform: Affine, rules: Rules = DEFAULT_RULES, focal_pct: np.ndarray | None = None) -> dict:
    """Run the whole screening for one neighborhood (a row with ``geometry``)."""
    if focal_pct is None:
        focal_pct = focal.focal_mean(cover, rules.focal_radius_m)
    geom = buurt.geometry
    win = window(cover, focal_pct, transform, geom)
    local_green = _clip_parts(green, geom, win)
    local_trees = trees[trees.geometry.within(geom.buffer(rules.tree_margin_m))] if len(trees) else trees
    patches = candidate_ground(local_green, local_trees, win, geom, rules)
    classes = class_areas(local_green, geom)
    inside = local_trees[local_trees.geometry.within(geom)] if len(local_trees) else local_trees
    by_class = classes.groupby("green_class")["area_m2"].sum()
    woody = local_green[local_green["green_class"] == "woody"]
    low_woody = woody[woody["canopy_pct_2022"] < rules.low_woodland_pct]
    untyped = local_green[local_green["green_class"] == "unclassified"]
    top = patches[patches["shortlist"]] if len(patches) else patches
    summary = {
        **canopy_summary(win, geom, rules),
        "public_green_m2": float(classes["area_m2"].sum()),
        "open_green_m2": float(by_class.get("open", 0.0)),
        "open_other_owner_m2": float(by_class.get("open_other_owner", 0.0)),
        "reserved_green_m2": float(by_class.get("reserved", 0.0)),
        "shrub_green_m2": float(by_class.get("shrub", 0.0)),
        "woody_green_m2": float(by_class.get("woody", 0.0)),
        "other_green_m2": float(by_class.get("other", 0.0)),
        "unclassified_green_m2": float(by_class.get("unclassified", 0.0)),
        "woody_mapped_cover_pct": float((woody["area_m2"] * woody["canopy_pct_2022"]).sum() / woody["area_m2"].sum())
        if len(woody) else None,
        "woody_low_cover_m2": float(low_woody["area_m2"].sum()),
        "woody_low_cover_polygons": int(len(low_woody)),
        "woodland_to_check": _listing(low_woody[low_woody["area_m2"] >= 1000], local_green, 3),
        "untyped_polygons": _listing(untyped[untyped["area_m2"] >= 500], local_green, 3),
        "inventoried_trees": int(len(inside)),
        "trees_outside_green_polygons": int(len(inside) - inside.geometry.intersects(
            unary_union(local_green.geometry.values)).sum()) if len(inside) and len(local_green) else 0,
        "candidate_patches": int(len(patches)),
        "candidate_m2": float(patches["area_m2"].sum()) if len(patches) else 0.0,
        "candidate_tier_a_m2": float(patches.loc[patches["tier"] == "A", "area_m2"].sum()) if len(patches) else 0.0,
        "candidate_with_checks_m2": float(patches.loc[patches["checks"] != "", "area_m2"].sum()) if len(patches) else 0.0,
        "shortlist_m2": float(top["area_m2"].sum()) if len(patches) else 0.0,
        "shortlist_also_top_by_area": int((top["rank_by_area"] <= rules.shortlist_n).sum()) if len(patches) else 0,
        "shortlist_also_top_by_gap_weighted_area": int((top["rank_by_gap_weighted_area"] <= rules.shortlist_n).sum())
        if len(patches) else 0,
    }
    if "plant_year" in inside:
        summary["trees_with_plant_year"] = int(inside["plant_year"].notna().sum())
        summary["trees_planted_since_2022"] = int((inside["plant_year"] >= 2022).sum())
    if "crown" not in inside and len(inside):
        summary["trees_with_crown_diameter"] = 0
    if "height" in inside:
        summary["trees_with_height_class"] = int(inside["height_m"].notna().sum())
    return {"patches": patches, "streets": street_summary(patches), "classes": classes, "green": local_green,
            "trees": local_trees, "summary": summary,
            "sensitivity": sensitivity(local_green, local_trees, win, geom, rules)}


def rules_table(rules: Rules = DEFAULT_RULES) -> dict:
    return asdict(rules)
