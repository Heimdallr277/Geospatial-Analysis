"""Stage 0. Build the compact extracts from the two national downloads.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyogrio
import rasterio
import rasterio.transform
from rasterio.windows import Window
from shapely import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from canopy_pathways import config as C  # noqa: E402
from canopy_pathways.zonal import zonal_counts  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cbs", required=True, type=Path)
    ap.add_argument("--rivm", required=True, type=Path)
    ap.add_argument("--skip-checksum", action="store_true", help="accept files with a different SHA-256")
    args = ap.parse_args()
    C.EXTRACTS.mkdir(parents=True, exist_ok=True)

    sums = {}
    for path, key in ((args.cbs, "wijkenbuurten_2024_v2.gpkg"), (args.rivm, "rivm_20231221_bomenkaart_2022.tif")):
        got = sha256(path)
        sums[key] = {"sha256": got, "matches_recorded": got == C.SHA256[key]}
        if got != C.SHA256[key] and not args.skip_checksum:
            raise SystemExit(f"{path} does not match the recorded checksum for {key}")
        print(f"checksum {key}: {'ok' if got == C.SHA256[key] else 'DIFFERENT'}")

    # ---- national buurten: attributes, geometry, zonal counts -----------------------------
    print("reading national buurten ...", flush=True)
    nat = pyogrio.read_dataframe(args.cbs, layer="buurten", columns=C.CBS_FIELDS)
    nat = nat.set_crs(C.CRS, allow_override=True)
    print(f"  {len(nat)} buurten; zonal counts on the national grid ...", flush=True)
    z = zonal_counts(args.rivm, nat.geometry.values, strip_rows=1024, progress=True)
    nat["zone_cells"], nat["valued_cells"], nat["sum_pct"] = z["N"], z["V"], z["S"]
    nat["polygon_m2"] = nat.geometry.area.round(2)
    cen = nat.geometry.representative_point()
    nat["x"], nat["y"] = cen.x.round(1), cen.y.round(1)
    cols = C.CBS_FIELDS + ["zone_cells", "valued_cells", "sum_pct", "polygon_m2", "x", "y"]
    nat[cols].to_csv(C.EXTRACTS / "national_buurt_canopy.csv", index=False)

    # ---- Eindhoven vector layers -----------------------------------------------------------
    gpkg = C.EXTRACTS / "eindhoven.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    ehv = nat[nat.gemeentecode == C.MUNICIPALITY].copy().sort_values("buurtcode").reset_index(drop=True)
    ehv[cols + ["geometry"]].to_file(gpkg, layer="buurten", driver="GPKG")
    wijken = pyogrio.read_dataframe(args.cbs, layer="wijken",
                                    columns=["wijkcode", "wijknaam", "gemeentecode", "water", "aantal_inwoners",
                                             "oppervlakte_totaal_in_ha", "oppervlakte_land_in_ha"])
    wijken = wijken[wijken.gemeentecode == C.MUNICIPALITY].set_crs(C.CRS, allow_override=True)
    wijken.sort_values("wijkcode").to_file(gpkg, layer="wijken", driver="GPKG")
    gem = pyogrio.read_dataframe(args.cbs, layer="gemeenten",
                                 columns=["gemeentecode", "gemeentenaam", "water", "aantal_inwoners"])
    gem = gem.set_crs(C.CRS, allow_override=True)
    gem[(gem.gemeentecode == C.MUNICIPALITY) & (gem.water == "NEE")].to_file(gpkg, layer="gemeente", driver="GPKG")

    # ---- raster window: municipal envelope plus margin, on the national grid -----------------
    xmin, ymin, xmax, ymax = ehv.total_bounds
    with rasterio.open(args.rivm) as ds:
        t = ds.transform
        m = C.WINDOW_MARGIN_M
        col0 = int(np.floor((xmin - m - t.c) / t.a))
        col1 = int(np.ceil((xmax + m - t.c) / t.a))
        row0 = int(np.floor((t.f - (ymax + m)) / -t.e))
        row1 = int(np.ceil((t.f - (ymin - m)) / -t.e))
        win = Window(col0, row0, col1 - col0, row1 - row0)
        arr = ds.read(1, window=win)
        profile = ds.profile.copy()
        profile.update(width=win.width, height=win.height, transform=ds.window_transform(win),
                       compress="deflate", predictor=2, tiled=True, blockxsize=256, blockysize=256)
        with rasterio.open(C.EXTRACTS / "rivm_2022_10m_eindhoven.tif", "w", **profile) as out:
            out.write(arr, 1)
        wt = ds.window_transform(win)
    wbox = box(wt.c, wt.f + win.height * wt.e, wt.c + win.width * wt.a, wt.f)
    ctx = gem[(gem.water == "NEE") & gem.intersects(wbox)].copy()
    ctx["geometry"] = ctx.geometry.intersection(wbox)
    ctx.to_file(gpkg, layer="context_gemeenten", driver="GPKG")

    # ---- national context: land outline and mean cover on a 500 m grid -----------------------
    print("national 500 m cover grid ...", flush=True)
    land = gem[gem.water == "NEE"]
    outline = gpd.GeoDataFrame(geometry=[land.geometry.buffer(0).union_all().simplify(250)], crs=C.CRS)
    outline.to_file(gpkg, layer="nl_outline", driver="GPKG")
    f = 50                                                    # 50 x 10 m = 500 m
    with rasterio.open(args.rivm) as ds:
        h, w = ds.height // f, ds.width // f
        grid = np.zeros((h, w), dtype=np.float32)
        for i in range(h):
            a = ds.read(1, window=Window(0, i * f, w * f, f))
            a = np.where(a == ds.nodata, 0, a).astype(np.float32)
            grid[i] = a.reshape(f, w, f).mean(axis=(0, 2))
        t500 = rasterio.transform.from_origin(ds.transform.c, ds.transform.f, 500, 500)
    from rasterio.features import rasterize
    mask = rasterize([(g, 1) for g in outline.geometry], out_shape=(h, w), transform=t500, fill=0, dtype="uint8")
    out500 = np.where(mask == 1, np.round(grid * 100), 65535).astype(np.uint16)
    with rasterio.open(C.EXTRACTS / "national_cover_500m.tif", "w", driver="GTiff", height=h, width=w, count=1,
                       dtype="uint16", crs=C.CRS, transform=t500, nodata=65535, compress="deflate", predictor=2) as dst:
        dst.write(out500, 1)
        dst.update_tags(units="mean tree cover in percent x 100; blank 10 m cells read as 0")

    record = {
        "created_from": sums,
        "national": {
            "buurten": int(len(nat)), "raster_shape": [31250, 27000],
            "stored_value_counts_anywhere": {"zero": int(z["hist_all"][0]), "min": int(np.flatnonzero(z["hist_all"][:101])[0]),
                                             "max": int(np.flatnonzero(z["hist_all"][:101])[-1]),
                                             "valued_cells": int(z["hist_all"][:101].sum()),
                                             "out_of_range": int(z["hist_all"][101])},
            "stored_value_counts_in_buurten": {"zero": int(z["hist_in"][0]), "valued_cells": int(z["hist_in"][:101].sum())},
            "value_histogram_in_buurten": [int(v) for v in z["hist_in"][:101]],
        },
        "eindhoven": {
            "buurten": int(len(ehv)),
            "window": {"col_off": col0, "row_off": row0, "width": int(win.width), "height": int(win.height),
                       "upper_left": [wt.c, wt.f], "margin_m": C.WINDOW_MARGIN_M},
        },
        "files": {p.name: sha256(p) for p in sorted(C.EXTRACTS.iterdir()) if p.suffix in {".csv", ".gpkg", ".tif"}},
    }
    (C.EXTRACTS / "extracts.json").write_text(json.dumps(record, indent=2))
    print("done:", ", ".join(record["files"]))


if __name__ == "__main__":
    main()
