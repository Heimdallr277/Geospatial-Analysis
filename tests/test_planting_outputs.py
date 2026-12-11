"""The planting-opportunity study: extract, tables, layers, README, study document and dashboard agree.
"""
import json
import re

import geopandas as gpd
import pandas as pd
import pytest

from canopy_pathways import config as C

LAYERS = C.LAYERS / "planting_opportunities.gpkg"
SUMMARY = json.loads((C.TABLES / "planting_summary.json").read_text(encoding="utf-8"))
HOODS = SUMMARY["neighborhoods"]
WITTE_DAME, BLIXEMBOSCH = "BU07721130", "BU07725340"


def test_extract_records_where_the_municipal_layers_came_from():
    meta = json.loads((C.EXTRACTS / "municipal_focus.json").read_text(encoding="utf-8"))
    assert SUMMARY["status"] == "screened" and SUMMARY["municipal_sources"] == meta["sources"]
    for key, records in (("openbaar_groen", 60321), ("bomen", 127887)):
        source = meta["sources"][key]
        assert source["retrieved"] == "2026-11-20" and source["retrieved_basis"] == "stated"
        assert source["features_in_file"] == records and len(source["sha256"]) == 64
        assert source["features_in_extract"] == len(gpd.read_file(C.EXTRACTS / "municipal_focus.gpkg", layer=key))


def test_tables_and_layers_agree_and_respect_the_rules():
    rules = SUMMARY["rules"]
    cand = pd.read_csv(C.TABLES / "planting_candidates.csv")
    patches = gpd.read_file(LAYERS, layer="candidate_ground")
    focus = gpd.read_file(LAYERS, layer="focus_buurten").set_index("buurtcode")
    green = gpd.read_file(LAYERS, layer="public_green")
    trees = gpd.read_file(LAYERS, layer="inventoried_trees")
    sens = pd.read_csv(C.TABLES / "planting_sensitivity.csv")
    assert list(focus.index) == [WITTE_DAME, BLIXEMBOSCH] and len(cand) == len(patches)
    assert {"field_status", "field_notes"} <= set(patches.columns) and set(patches["field_status"]) == {"not visited"}
    for code, hood in HOODS.items():
        rows, shapes = cand[cand.buurtcode == code], patches[patches.buurtcode == code]
        assert len(rows) == hood["candidate_patches"] and rows.area_m2.sum() == pytest.approx(hood["candidate_m2"], abs=0.1)
        assert shapes.area.sum() == pytest.approx(hood["candidate_m2"], abs=0.06 * len(rows))
        assert list(rows["rank"]) == list(range(1, len(rows) + 1)) and rows.shortlist.sum() == rules["shortlist_n"]
        assert list(rows.tier) == sorted(rows.tier) and rows.iloc[0].patch_id == hood["visit_first"]["patch_id"]
        assert rows.area_m2.min() >= rules["min_patch_m2"]
        default = sens[(sens.buurtcode == code) & (sens.parameter == "default")].candidate_m2.iloc[0]
        assert default == pytest.approx(hood["candidate_m2"], abs=0.1)
        # every patch lies in its neighborhood, on screened public grass, clear of inventoried trees
        assert shapes.within(focus.geometry[code].buffer(0.01)).all()
        grass = green[(green.buurtcode == code) & (green.green_class == "open")].union_all().buffer(0.01)
        assert shapes.difference(grass).area.max() < 0.01
        near = gpd.sjoin_nearest(shapes, trees[trees.buurtcode == code], distance_col="d")
        assert near["d"].min() >= rules["tree_clearance_m"] - 0.1
        by_class = green[green.buurtcode == code].groupby("green_class").area_m2.sum()
        assert by_class["open"] == pytest.approx(hood["open_green_m2"], abs=1)
        assert by_class.sum() == pytest.approx(hood["public_green_m2"], abs=5)
        assert (trees.buurtcode == code).sum() == hood["inventoried_trees"]


def test_readme_and_study_document_quote_the_results():
    a, b = HOODS[WITTE_DAME], HOODS[BLIXEMBOSCH]
    wood = b["woodland_to_check"][0]
    shared = [f"{a['unclassified_green_m2']:,.0f} m²", f"{b['open_other_owner_m2']:,.0f} m²", f"{b['shortlist_m2']:,.0f} m²",
               f"{b['visit_first']['area_m2']:,.0f} m²", f"{wood['area_m2'] / 1e4:.1f} ha", f"{wood['laid_out']:.0f}"]
    readme = (C.ROOT / "README.md").read_text(encoding="utf-8")
    for token in shared + [f"{h['candidate_m2']:,.0f} m² in {h['candidate_patches']} patches" for h in (a, b)] + [
            f"{h['candidate_share_of_crown_gap_pct']:.0f}% of {h['crown_needed_for_30_ha']:.1f} ha" for h in (a, b)] + [
            f"{h['public_green_m2']:,.0f} m² ({h['public_green_m2'] / (h['area_ha'] * 1e4) * 100:.0f}% of the area)" for h in (a, b)]:
        assert token in readme, token
    doc = " ".join((C.ROOT / "docs" / "planting_opportunity_study.md").read_text(encoding="utf-8").split())
    cand = pd.read_csv(C.TABLES / "planting_candidates.csv")
    sens = pd.read_csv(C.TABLES / "planting_sensitivity.csv")
    rows = [f"| {r['rank']} | {r.place} | {r.area_m2:,.0f} | {r.inner_radius_m:.1f} | {r.cover_within_radius_pct:.1f}% |"
            for _, r in cand[cand.shortlist].iterrows()]
    numbers = [f"{int(v + 0.5):,}" for v in sens.candidate_m2]
    stated = [f"{h['candidate_m2']:,.0f} m² of candidate ground in {h['candidate_patches']} patches" for h in (a, b)]
    for token in shared + stated + rows + numbers + [f"{b['woody_low_cover_m2'] / 1e4:.1f} ha", f"{b['candidate_with_checks_m2']:,.0f} m²",
                                             f"{a['trees_planted_since_2022']} of the {a['inventoried_trees']}",
                                             f"{b['trees_planted_since_2022']} of the {b['inventoried_trees']:,}"]:
        assert token in doc, token


def test_dashboard_features_the_study():
    html = (C.ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    study = data["planting"]
    assert "key: 'inspect'" in html and study["figure"] == "../outputs/figures/fig28_planting_opportunities.png"
    assert [h["id"] for h in study["hoods"]] == [WITTE_DAME, BLIXEMBOSCH]
    for hood in study["hoods"]:
        truth = HOODS[hood["id"]]
        assert hood["candidate_m2"] == truth["candidate_m2"] and hood["candidate_patches"] == truth["candidate_patches"]
        assert [r["rank"] for r in hood["shortlist"]] == [1, 2, 3, 4, 5]
        assert hood["shortlist"][0]["place"] == truth["visit_first"]["place"]
        assert hood["low_m2"] < truth["candidate_m2"] < hood["high_m2"]
    assert study["sources"]["bomen"]["retrieved"] == "2026-11-20"
