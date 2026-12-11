"""Two-neighborhood planting-opportunity study: where to look first on the ground.
Rules, data dates and the on-site checklist: docs/planting_opportunity_study.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from canopy_pathways import focal, screening  # noqa: E402
from canopy_pathways import opportunity as opp  # noqa: E402
from canopy_pathways.config import CRS, DATA, EXTRACTS, FIGURES, LAYERS, TABLES  # noqa: E402

MUNICIPAL = DATA / "municipal"
EXTRACT = EXTRACTS / "municipal_focus.gpkg"
EXTRACT_META = EXTRACTS / "municipal_focus.json"
OUT_LAYERS = LAYERS / "planting_opportunities.gpkg"
PORTAL = "https://data.eindhoven.nl"
SOURCES = {
    "openbaar_groen": {
        "dataset_id": "openbaar-groen0", "title": "Openbaar groen", "match": "groen",
        "publisher": "Gemeente Eindhoven", "license": "Public Domain Mark 1.0",
        "portal_update_frequency": "quarterly",
        "landing_page": f"{PORTAL}/explore/dataset/openbaar-groen0/",
        "catalog_listing": "https://data.overheid.nl/dataset/22458-openbaar-groen",
        "note": "Public green except solitary trees; vegetation type, owner, manager.",
    },
    "bomen": {
        "dataset_id": "bomen", "title": "Bomen", "match": "bomen",
        "publisher": "Gemeente Eindhoven", "license": "Public Domain Mark 1.0",
        "portal_update_frequency": "weekly",
        "landing_page": f"{PORTAL}/explore/dataset/bomen/",
        "catalog_listing": "https://data.overheid.nl/dataset/22477-bomen",
        "note": "Trees managed by the municipality; trees in woodland are usually not included.",
    },
}
VECTOR_SUFFIXES = {".geojson", ".json", ".gpkg", ".shp", ".fgb", ".parquet"}
CLIP_MARGIN_M = 50.0
MAP_CLASSES = ((("open",), "#f3f0c4"), (("open_other_owner", "reserved"), "#dcdfd0"), (("shrub",), "#cfe3c2"),
               (("woody",), "#9ccfb4"), (("unclassified",), "#efd3c8"))
CANOPY_KEYS = ("cells", "cover_pct", "crown_ha", "blank_cell_share_pct", "closed_canopy_ha", "canopy_poor_ground_ha",
               "canopy_poor_ground_pct", "median_cover_within_radius_pct")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(key: str) -> Path:
    """Fetch one full GeoJSON export and the portal's own modification stamp."""
    src = SOURCES[key]
    MUNICIPAL.mkdir(parents=True, exist_ok=True)
    target = MUNICIPAL / f"{key}.geojson"
    api = f"{PORTAL}/api/explore/v2.1/catalog/datasets/{src['dataset_id']}"
    print(f"Downloading {src['title']} ...")
    urllib.request.urlretrieve(f"{api}/exports/geojson", target)  # noqa: S310 (fixed https URL)
    stamp = {"retrieved": dt.date.today().isoformat()}
    try:
        with urllib.request.urlopen(api, timeout=60) as fp:  # noqa: S310
            meta = json.load(fp).get("metas", {}).get("default", {})
        stamp |= {k: meta.get(k) for k in ("modified", "data_processed", "records_count")}
    except OSError as err:
        stamp["metadata_error"] = str(err)
    target.with_suffix(".source.json").write_text(json.dumps(stamp, indent=2))
    return target


def find_input(key: str, explicit: Path | None) -> Path | None:
    if explicit:
        return explicit
    if not MUNICIPAL.exists():
        return None
    hits = sorted(p for p in MUNICIPAL.iterdir() if SOURCES[key]["match"] in p.name.lower()
                  and p.suffix.lower() in VECTOR_SUFFIXES | {".zip"})
    return hits[0] if hits else None


def read_clipped(path: Path, area: gpd.GeoSeries) -> tuple[gpd.GeoDataFrame, int]:
    """Read only the features near the focus neighborhoods; return them in RD New."""
    if path.suffix.lower() == ".zip":
        folder = Path(tempfile.mkdtemp(prefix="municipal_"))
        with zipfile.ZipFile(path) as zf:
            zf.extractall(folder)
        inner = sorted(p for p in folder.rglob("*") if p.suffix.lower() in VECTOR_SUFFIXES)
        if not inner:
            raise ValueError(f"No vector file inside {path.name}")
        path = inner[0]
    if path.suffix.lower() == ".parquet":
        gdf, total = gpd.read_parquet(path), -1
    else:
        info = pyogrio.read_info(path)
        crs, total = info.get("crs") or "EPSG:4326", int(info.get("features", -1))
        x0, y0, x1, y1 = area.total_bounds
        tr = Transformer.from_crs(CRS, crs, always_xy=True)
        xs, ys = tr.transform([x0, x0, x1, x1], [y0, y1, y0, y1])
        gdf = gpd.read_file(path, bbox=(min(xs), min(ys), max(xs), max(ys)))
        if gdf.crs is None:
            gdf = gdf.set_crs(crs)
    gdf = gdf.rename(columns={c: c.lower().replace(".", "_") for c in gdf.columns}).to_crs(CRS)
    gdf = gdf[gdf.geometry.notna() & gdf.geometry.intersects(area.union_all())].reset_index(drop=True)
    for col in gdf.columns.drop("geometry"):        # nested JSON fields cannot go into a GeoPackage
        if gdf[col].map(lambda v: isinstance(v, (dict, list))).any():
            gdf[col] = gdf[col].map(lambda v: json.dumps(v) if isinstance(v, (dict, list)) else v)
    return gdf, total


def build_extract(inputs: dict[str, Path], focus: gpd.GeoDataFrame, retrieved: str | None) -> dict:
    """Clip both municipal layers to the focus neighborhoods and record where they came from."""
    area = focus.geometry.buffer(CLIP_MARGIN_M)
    meta = {"clip": f"features within {CLIP_MARGIN_M:.0f} m of {', '.join(focus['buurtnaam'])}", "sources": {}}
    EXTRACT.unlink(missing_ok=True)
    for key, path in inputs.items():
        gdf, total = read_clipped(path, area)
        gdf.to_file(EXTRACT, layer=key, driver="GPKG")
        stamp_file = path.with_suffix(".source.json")
        stamp = json.loads(stamp_file.read_text()) if stamp_file.exists() else {}
        file_date = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
        meta["sources"][key] = {
            **{k: v for k, v in SOURCES[key].items() if k != "match"},
            "file": path.name, "sha256": sha256(path), "bytes": path.stat().st_size,
            "features_in_file": total, "features_in_extract": int(len(gdf)),
            "retrieved": retrieved or stamp.get("retrieved") or file_date,
            "retrieved_basis": "stated" if retrieved else ("download" if stamp.get("retrieved") else "file timestamp"),
            "portal_modified": stamp.get("modified"), "portal_data_processed": stamp.get("data_processed"),
            "portal_records": stamp.get("records_count"), "fields": [c for c in gdf.columns if c != "geometry"],
        }
        print(f"  {SOURCES[key]['title']}: {len(gdf):,} of {total:,} features kept")
    EXTRACT_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return meta


def figure(focus, results, cover, transform, rules, path: Path, dated: str = "") -> None:
    """Comparison map: one panel per neighborhood, each at its own scale."""
    import matplotlib.pyplot as plt
    from matplotlib.colors import Normalize
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch, Rectangle

    from canopy_pathways import style as st

    st.setup()
    fig = plt.figure(figsize=(7.4, 4.6))
    extent = st.raster_extent(transform, cover.shape)
    shown = np.ma.masked_less(cover, 1)
    have_layers = any(len(r["green"]) for r in results.values())
    for i, row in enumerate(focus.itertuples()):
        ax = fig.add_axes([0.01 + i * 0.50, 0.21 if have_layers else 0.12, 0.48, 0.66])
        r = results[row.buurtcode]
        x0, y0, x1, y1 = row.geometry.bounds
        half = max(x1 - x0, y1 - y0) / 2 * 1.08
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        ax.set_facecolor(st.PANEL)
        ax.imshow(shown, extent=extent, cmap=st.CMAP_SEQ, norm=Normalize(0, 100), interpolation="nearest",
                  alpha=0.55 if have_layers else 1.0, zorder=1)
        if have_layers:
            green = r["green"]
            for names, color in MAP_CLASSES:
                part = green[green["green_class"].isin(names)]
                if len(part):
                    part.plot(ax=ax, color=color, edgecolor="#8aa693", linewidth=0.2, zorder=2)
            check = green[(green["green_class"] == "woody") & (green["canopy_pct_2022"] < rules.low_woodland_pct)
                          & (green["area_m2"] >= 1000)]
            if len(check):
                check.boundary.plot(ax=ax, color=st.BLUE[3], linewidth=0.9, linestyle=(0, (3, 2)), zorder=3)
            if len(r["patches"]):
                r["patches"].plot(ax=ax, color=st.ACCENT, edgecolor=st.GOLD[0], linewidth=0.35, zorder=3)
            trees = r["trees"]
            if len(trees):
                ax.scatter(trees.geometry.x, trees.geometry.y, s=1.2 if len(trees) > 1500 else 5, color=st.PRIMARY,
                           linewidth=0, zorder=4)
            for p in r["patches"][r["patches"]["shortlist"]].itertuples():
                ax.annotate(str(p.rank), (p.x_rd, p.y_rd), fontsize=6.5, weight="bold", color=st.INK, ha="center",
                            va="center", zorder=6, bbox={"boxstyle": "circle,pad=0.16", "fc": "white", "ec": st.GOLD[0], "lw": 0.7})
        gpd.GeoSeries([row.geometry]).boundary.plot(ax=ax, color=st.INK, linewidth=1.0, zorder=5)
        ax.set_xlim(cx - half, cx + half)
        ax.set_ylim(cy - half, cy + half)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel("")
        ax.set_ylabel("")
        for side in ax.spines.values():
            side.set_edgecolor(st.AXIS)
        s = r["summary"]
        line = (f"{s['candidate_m2']:,.0f} m² candidate ground, {s['candidate_patches']} patches"
                if have_layers else f"{s['canopy_poor_ground_pct']:.0f}% of ground canopy-poor within 100 m")
        st.panel_label(ax, f"{'ab'[i]}  {row.buurtnaam}", f"{row.cover_pct:.1f}% cover. {line}")
        length = 100 if half < 400 else 500
        bx, by = cx - half * 0.93, cy - half * 0.90
        ax.add_patch(Rectangle((bx - half * 0.03, by - half * 0.05), length + half * 0.06, half * 0.19, facecolor="white",
                               edgecolor="none", alpha=0.85, zorder=7))
        ax.plot([bx, bx + length], [by, by], color=st.INK, linewidth=1.6, solid_capstyle="butt", zorder=8)
        ax.text(bx + length / 2, by + half * 0.03, f"{length} m", ha="center", va="bottom", fontsize=7, color=st.INK2, zorder=8)
    handles = [Patch(facecolor=st.SEQ[5], edgecolor="none", alpha=0.6, label="Mapped tree cover, 2022 (darker is denser)")]
    if have_layers:
        labels = ("Grass and verges screened", "Grass not screened: other owner or reserved use", "Shrubs and beds",
                  "Woodland and woodland planting", "Register polygon without a type")
        handles += [Patch(facecolor=color, edgecolor="#8aa693", linewidth=0.4, label=text)
                    for (_, color), text in zip(MAP_CLASSES, labels, strict=True)]
        handles += [Line2D([], [], color=st.BLUE[3], linewidth=0.9, linestyle=(0, (3, 2)),
                           label="Registered woodland, under 30% mapped cover"),
                    Line2D([], [], marker="o", linestyle="", markersize=3, color=st.PRIMARY, label="Inventoried tree"),
                    Patch(facecolor=st.ACCENT, edgecolor=st.GOLD[0], label="Candidate ground to inspect"),
                    Line2D([], [], marker="o", linestyle="", markersize=7, markerfacecolor="white",
                           markeredgecolor=st.GOLD[0], label="Visit order (first five)")]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.01, 0.0), ncol=3 if have_layers else 1, fontsize=6.8)
    if have_layers:
        st.title(fig, "Where to look first for planting space",
                 "Public grass that is clear of inventoried trees and of mapped closed canopy. Numbers give the visit order.")
        st.source(fig, "Gemeente Eindhoven (Openbaar groen and Bomen, retrieved 20 Nov 2026), RIVM / Atlas Natuurlijk Kapitaal (tree cover 2022), "
                       "CBS (boundaries 2024).".replace("20 Nov 2026", dated))
    else:
        st.title(fig, "The two neighborhoods on the 10 m canopy map",
                 "Canopy-only view. The planting shortlist needs the municipal green and tree layers.")
        st.source(fig, "RIVM / Atlas Natuurlijk Kapitaal (tree cover 2022, 10 m), CBS (boundaries 2024).")
    st.save(fig, path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--download", action="store_true", help="Fetch both exports from data.eindhoven.nl.")
    parser.add_argument("--green", type=Path, help="Openbaar groen export (GeoJSON, GeoPackage, shapefile or zip).")
    parser.add_argument("--trees", type=Path, help="Bomen export (GeoJSON, GeoPackage, shapefile or zip).")
    parser.add_argument("--retrieved", help="Date the exports were downloaded, YYYY-MM-DD.")
    parser.add_argument("--no-figure", action="store_true")
    args = parser.parse_args()

    rules = opp.Rules()
    focus = opp.focus_buurten(screening.load_city())
    cover, _, transform, _ = focal.load_raster()
    focal_pct = focal.focal_mean(cover, rules.focal_radius_m)

    inputs = {"openbaar_groen": args.green, "bomen": args.trees}
    if args.download:
        inputs = {key: download(key) for key in inputs}
    inputs = {key: find_input(key, path) for key, path in inputs.items()}
    if all(inputs.values()):
        print("Clipping the municipal layers to the two neighborhoods ...")
        meta = build_extract(inputs, focus, args.retrieved)
    elif EXTRACT.exists() and EXTRACT_META.exists():
        meta = json.loads(EXTRACT_META.read_text())
        print("Using the committed extract data/extracts/municipal_focus.gpkg")
    else:
        meta = None
        missing = [SOURCES[k]["title"] for k, p in inputs.items() if not p]
        print(f"Municipal layers not found ({', '.join(missing)}). Writing the canopy-only pre-screen.\n"
              f"Put the GeoJSON exports in {MUNICIPAL.relative_to(DATA.parent)}/ or run with --download.")

    if meta:
        green = opp.normalize_green(gpd.read_file(EXTRACT, layer="openbaar_groen"))
        trees = opp.normalize_trees(gpd.read_file(EXTRACT, layer="bomen"))
    else:
        green = opp.normalize_green(gpd.GeoDataFrame({"categorie": []}, geometry=[], crs=CRS))
        trees = gpd.GeoDataFrame(geometry=[], crs=CRS)

    results = {row.buurtcode: opp.screen(row, green, trees, cover, transform, rules, focal_pct)
               for row in focus.itertuples()}
    names = dict(zip(focus["buurtcode"], focus["buurtnaam"], strict=True))

    def stack(key: str) -> pd.DataFrame:
        frames = [r[key].assign(buurtcode=code, buurtnaam=names[code]) for code, r in results.items() if len(r[key])]
        if not frames:
            return pd.DataFrame()
        out = pd.concat(frames, ignore_index=True)
        return out[["buurtcode", "buurtnaam"] + [c for c in out.columns if c not in ("buurtcode", "buurtnaam")]]

    summary = {
        "status": "screened" if meta else "canopy_only",
        "rules": opp.rules_table(rules),
        "canopy_map": "RIVM / Atlas Natuurlijk Kapitaal, Bomen in Nederland 2022, 10 m (published 2023-12-21)",
        "boundaries": "CBS Wijk- en buurtkaart 2024 v2",
        "municipal_sources": meta["sources"] if meta else None,
        "neighborhoods": {},
    }
    for row in focus.itertuples():
        r = results[row.buurtcode]
        entry = {"buurtnaam": row.buurtnaam, "selected_for": row.selected_for, "residents": int(row.residents),
                 "area_ha": float(row.area_ha), "screening_cover_pct": float(row.cover_pct),
                 "crown_needed_for_30_ha": float(row.ha_30),
                 **{k: v for k, v in r["summary"].items() if meta or k in CANOPY_KEYS}}
        if len(r["patches"]):
            first = r["patches"].iloc[0]
            pt = first.geometry.representative_point()
            entry["visit_first"] = {"patch_id": first["patch_id"], "place": first["place"], "area_m2": float(first["area_m2"]),
                                    "tier": first["tier"], "why": first["why"], "x_rd": round(pt.x), "y_rd": round(pt.y)}
            entry["candidate_share_of_crown_gap_pct"] = float(r["summary"]["candidate_m2"] / (row.ha_30 * 1e4) * 100)
        summary["neighborhoods"][row.buurtcode] = entry

    TABLES.mkdir(parents=True, exist_ok=True)
    (TABLES / "planting_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=float))
    OUT_LAYERS.unlink(missing_ok=True)
    focus.to_file(OUT_LAYERS, layer="focus_buurten", driver="GPKG")
    if meta:
        patches = stack("patches").assign(field_status="not visited", field_notes="")
        gpd.GeoDataFrame(patches, geometry="geometry", crs=CRS).to_file(OUT_LAYERS, layer="candidate_ground", driver="GPKG")
        gpd.GeoDataFrame(stack("green"), geometry="geometry", crs=CRS).to_file(OUT_LAYERS, layer="public_green", driver="GPKG")
        inside = [r["trees"][r["trees"].geometry.within(g)].assign(buurtcode=c, buurtnaam=names[c])
                  for (c, r), g in zip(results.items(), focus.geometry, strict=True)]
        gpd.GeoDataFrame(pd.concat(inside, ignore_index=True), geometry="geometry", crs=CRS).to_file(
            OUT_LAYERS, layer="inventoried_trees", driver="GPKG")
        patches.drop(columns="geometry").to_csv(TABLES / "planting_candidates.csv", index=False)
        stack("streets").to_csv(TABLES / "planting_streets.csv", index=False)
        stack("classes").round({"area_m2": 1}).to_csv(TABLES / "planting_green_classes.csv", index=False)
        stack("sensitivity").round({"candidate_m2": 1, "change_pct": 1}).to_csv(TABLES / "planting_sensitivity.csv", index=False)
    if not args.no_figure:
        day = next(iter(meta["sources"].values()))["retrieved"] if meta else ""
        figure(focus, results, cover, transform, rules, FIGURES / "fig28_planting_opportunities.png",
               dt.date.fromisoformat(day).strftime("%-d %b %Y") if day else "")

    for code, entry in summary["neighborhoods"].items():
        print(f"\n{entry['buurtnaam']} ({code}): {entry['cover_pct']:.1f}% cover, "
              f"{entry['canopy_poor_ground_pct']:.0f}% of ground canopy-poor within {rules.focal_radius_m:.0f} m")
        if meta:
            print(f"  public green {entry['public_green_m2']:,.0f} m² (open {entry['open_green_m2']:,.0f}), "
                  f"{entry['inventoried_trees']:,} inventoried trees")
            print(f"  candidate ground {entry['candidate_m2']:,.0f} m² in {entry['candidate_patches']} patches")
            if "visit_first" in entry:
                v = entry["visit_first"]
                print(f"  visit first: {v['place']} ({v['patch_id']}): {v['why']}")
            unclassified = results[code]["classes"].query("green_class == 'unclassified'")
            if len(unclassified):
                print("  unclassified categories:", ", ".join(map(str, unclassified["categorie"])))


if __name__ == "__main__":
    main()
