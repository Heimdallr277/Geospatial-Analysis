"""Sub-neighborhood analysis on the 10 m grid: focal canopy, canopy-poor ground,
canopy structure and the dependence of results on the spatial unit (MAUP).
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize, shapes
from scipy import ndimage, signal
from shapely.geometry import shape

from . import config as C

RADII_M = (50, 100, 150, 300, 500)
POOR_BELOW_PCT = 10.0        # same lowest class as the buurt screening
POOR_RADIUS_M = 100
CLOSED_CANOPY_PCT = 50.0     # a cell at least half covered by crown
STAND_MIN_HA = 0.5           # contiguous closed canopy at least this large counts as a stand


def load_raster():
    """Cover in percent (blank = 0), the valued mask, the transform and the profile."""
    with rasterio.open(C.EXTRACTS / "rivm_2022_10m_eindhoven.tif") as ds:
        a = ds.read(1)
        valued = a != ds.nodata
        cover = np.where(valued, a, 0).astype(np.float32)
        return cover, valued, ds.transform, ds.profile.copy()


def label_zones(gdf: gpd.GeoDataFrame, transform, shape_) -> np.ndarray:
    """Zone index + 1 per cell (cell-center rule), 0 outside all zones."""
    return rasterize(((g, i + 1) for i, g in enumerate(gdf.geometry)), out_shape=shape_,
                     transform=transform, fill=0, dtype="int32")


def disk(radius_m: float, cell_m: float = C.CELL_M) -> np.ndarray:
    r = int(round(radius_m / cell_m))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    k = (xx * xx + yy * yy <= r * r).astype(np.float32)
    return k / k.sum()


def focal_mean(cover: np.ndarray, radius_m: float) -> np.ndarray:
    """Mean cover within ``radius_m`` (disk window). Edges of the extract use zero padding,
    which the 1 km margin keeps away from the municipality for radii up to 500 m."""
    out = signal.fftconvolve(cover, disk(radius_m), mode="same")
    return np.clip(out, 0, 100).astype(np.float32)


def scale_curve(cover: np.ndarray, mask: np.ndarray, radii=RADII_M) -> pd.DataFrame:
    """Share of the masked ground whose focal cover is below 10, 20 and 30%, by radius."""
    rows = [{"radius_m": 5, **{f"below_{int(t)}": float(100 * np.mean(cover[mask] < t)) for t in C.THRESHOLDS_PCT},
             "median_pct": float(np.median(cover[mask]))}]
    for r in radii:
        f = focal_mean(cover, r)[mask]
        rows.append({"radius_m": r, **{f"below_{int(t)}": float(100 * np.mean(f < t)) for t in C.THRESHOLDS_PCT},
                     "median_pct": float(np.median(f))})
    return pd.DataFrame(rows)


def per_zone_focal(focal: np.ndarray, labels: np.ndarray, n_zones: int) -> pd.DataFrame:
    """Per zone: share of ground that is canopy-poor and the spread of focal cover."""
    rows = []
    for i in range(1, n_zones + 1):
        v = focal[labels == i]
        rows.append({"poor_share_pct": float(100 * np.mean(v < POOR_BELOW_PCT)),
                     "focal_p10": float(np.percentile(v, 10)), "focal_p50": float(np.percentile(v, 50)),
                     "focal_p90": float(np.percentile(v, 90)),
                     "focal_ge30_share_pct": float(100 * np.mean(v >= C.BENCHMARK_PCT))})
    return pd.DataFrame(rows)


def canopy_structure(cover: np.ndarray, labels: np.ndarray, n_zones: int) -> tuple[pd.DataFrame, np.ndarray]:
    """Split crown area into stands (contiguous closed canopy of at least 0.5 ha) and
    dispersed canopy (everything else: street trees, gardens, small groups).
    """
    closed = cover >= CLOSED_CANOPY_PCT
    lab, n = ndimage.label(closed, structure=np.ones((3, 3), int))
    sizes = np.bincount(lab.ravel(), minlength=n + 1) * (C.CELL_M ** 2) / 1e4
    stand = (sizes >= STAND_MIN_HA)[lab] & closed
    cls = np.where(stand, 2, np.where(cover > 0, 1, 0)).astype(np.uint8)
    crown = np.bincount(labels.ravel(), weights=cover.ravel(), minlength=n_zones + 1)[1:]
    crown_stand = np.bincount(labels.ravel(), weights=(cover * stand).ravel(), minlength=n_zones + 1)[1:]
    share = np.divide(100 * crown_stand, crown, out=np.zeros_like(crown), where=crown > 0)
    cells = np.bincount(labels.ravel(), minlength=n_zones + 1)[1:]
    out = pd.DataFrame({"stand_share_of_crown_pct": share,
                        "dispersed_cover_pct": (crown - crown_stand) / np.maximum(cells, 1),
                        "stand_cover_pct": crown_stand / np.maximum(cells, 1)})
    return out, cls


def poor_zones(focal: np.ndarray, mask: np.ndarray, transform, labels: np.ndarray, names: list[str],
               min_ha: float = 2.0) -> gpd.GeoDataFrame:
    """Contiguous canopy-poor ground inside ``mask`` as polygons, largest first."""
    poor = (focal < POOR_BELOW_PCT) & mask
    lab, n = ndimage.label(poor, structure=np.ones((3, 3), int))
    sizes = np.bincount(lab.ravel(), minlength=n + 1) * (C.CELL_M ** 2) / 1e4
    keep = np.flatnonzero(sizes >= min_ha)
    keep = keep[keep > 0]
    sel = np.isin(lab, keep)
    geoms, ids = [], []
    for geom, val in shapes(lab.astype("int32"), mask=sel, transform=transform, connectivity=8):
        geoms.append(shape(geom))
        ids.append(int(val))
    g = gpd.GeoDataFrame({"zone_id": ids}, geometry=geoms, crs=C.CRS).dissolve("zone_id").reset_index()
    g["area_ha"] = [float(sizes[i]) for i in g["zone_id"]]
    g["mean_focal_pct"] = [float(focal[lab == i].mean()) for i in g["zone_id"]]
    tops = []
    for i in g["zone_id"]:
        counts = np.bincount(labels[lab == i], minlength=len(names) + 1)[1:]
        order = np.argsort(counts)[::-1]
        tops.append("; ".join(f"{names[j]} ({100 * counts[j] / counts.sum():.0f}%)" for j in order[:3] if counts[j] > 0))
    g["buurten"] = tops
    g = g.sort_values("area_ha", ascending=False).reset_index(drop=True)
    g["rank"] = np.arange(1, len(g) + 1)
    return g


def block_cover(cover: np.ndarray, mask: np.ndarray, transform, size_m: int, min_inside: float = 0.5):
    """Cover on a regular grid of ``size_m`` blocks aligned to the RD grid.
    """
    f = int(size_m / C.CELL_M)
    x0, y1 = transform.c, transform.f
    # shift so that block edges fall on multiples of size_m in RD coordinates
    off_c = int(round(((-x0) % size_m) / C.CELL_M)) % f
    off_r = int(round((y1 % size_m) / C.CELL_M)) % f
    c = cover[off_r:, off_c:]
    m = mask[off_r:, off_c:]
    h, w = (c.shape[0] // f) * f, (c.shape[1] // f) * f
    c = c[:h, :w].reshape(h // f, f, w // f, f)
    m = m[:h, :w].reshape(h // f, f, w // f, f)
    inside = m.sum(axis=(1, 3))
    s = (c * m).sum(axis=(1, 3))
    block = np.divide(s, inside, out=np.full(inside.shape, np.nan, dtype=float), where=inside > 0)
    share = inside / (f * f)
    block[share < min_inside] = np.nan
    origin = (x0 + off_c * C.CELL_M, y1 - off_r * C.CELL_M)
    return block, share, origin


def maup_table(cover: np.ndarray, mask: np.ndarray, transform, zone_tables: dict[str, pd.DataFrame],
               sizes=(100, 250, 500, 1000)) -> pd.DataFrame:
    """Area share by cover class for regular grids and for administrative units.
    """
    rows = []
    edges = [-np.inf, 10, 20, 30, np.inf]
    names = ["lt10", "10_20", "20_30", "ge30"]

    def add(unit, kind, cov, weight):
        cov, weight = np.asarray(cov, float), np.asarray(weight, float)
        ok = np.isfinite(cov)
        cls = np.digitize(cov[ok], edges[1:-1])
        tot = weight[ok].sum()
        row = {"unit": unit, "kind": kind, "n_units": int(ok.sum()),
               "mean_unit_ha": float(tot / ok.sum()) if kind == "grid" else float(weight[ok].mean()),
               "cover_p10": float(np.percentile(cov[ok], 10)), "cover_median": float(np.median(cov[ok])),
               "cover_p90": float(np.percentile(cov[ok], 90)), "cover_sd": float(np.std(cov[ok]))}
        for k, nm in enumerate(names):
            row[f"area_{nm}_pct"] = float(100 * weight[ok][cls == k].sum() / tot)
        rows.append(row)

    add("10 m cell", "grid", cover[mask], np.full(int(mask.sum()), 0.01))
    for s in sizes:
        block, share, _ = block_cover(cover, mask, transform, s)
        add(f"{s} m grid", "grid", block.ravel(), (share * (s * s) / 1e4).ravel())
    for label, t in zone_tables.items():
        add(label, "admin", t["cover_pct"], t["area_ha"])
    return pd.DataFrame(rows)
