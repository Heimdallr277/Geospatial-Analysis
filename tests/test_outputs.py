"""The published outputs agree with each other: tables, results.json, README, results.md and dashboard.
"""
import json
import re

import numpy as np
import pandas as pd
import pytest

from canopy_pathways import config as C

R_PATH = C.OUT / "results.json"
pytestmark = pytest.mark.skipif(not R_PATH.exists(), reason="run scripts/01_run_analysis.py first")


@pytest.fixture(scope="module")
def R():
    return json.loads(R_PATH.read_text())


@pytest.fixture(scope="module")
def city():
    return pd.read_csv(C.TABLES / "city_screening.csv")


def test_results_match_the_city_table(R, city):
    r = city[city.group == "ranked"]
    s = R["screening"]
    assert s["ranked"] == len(r) == 102
    assert abs(s["median_cover_ranked_pct"] - r.cover_pct.median()) < 1e-4
    assert s["below_10"] == int((r.cover_pct < 10).sum()) and s["below_30"] == int((r.cover_pct < 30).sum())
    assert abs(s["total_shortfall_30_ha"] - r.ha_30.sum()) < 1e-3
    assert abs(s["residents_below"][0]["residents"] - r.loc[r.cover_pct < 10, "residents"].sum()) < 1e-6
    assert R["benchmark"]["below_peer_median"] == int((r.cover_pct < r.peer_p50).sum())
    assert R["benchmark"]["p90_below_30"] == int((r.peer_p90 < 30).sum())
    assert abs(R["scenarios"]["table"]["floor10"]["added_ha"] - r.add_ha_floor10.sum()) < 1e-2
    # worst-first clears the lowest class at exactly the cost of a 10% floor
    assert abs(R["scenarios"]["budget_to_clear_10pct"]["level_up"] - r.add_ha_floor10.sum()) < 1e-3


def test_priority_and_smaa_are_consistent(city):
    r = city[city.group == "ranked"]
    assert sorted(r.priority_rank) == list(range(1, 103))
    assert abs(r.smaa_p_top10.sum() - 10) < 1e-6
    assert ((r.smaa_rank_p05 <= r.smaa_mean_rank) & (r.smaa_mean_rank <= r.smaa_rank_p95)).all()


def test_readme_quotes_current_numbers(R):
    text = (C.ROOT / "README.md").read_text(encoding="utf-8")
    s, b, f, sc = R["screening"], R["benchmark"], R["focal"], R["scenarios"]["table"]
    expected = [
        f"{s['median_cover_ranked_pct']:.1f}%", f"{s['below_30']} of {s['ranked']}", f"{s['residents_below'][0]['share_of_residents_pct']:.0f}%",
        f"rank {b['eindhoven_rank']} of {b['large_municipalities']}", f"{b['national_share_at_30_pct']:.1f}%", f"{b['p90_below_30']} of {s['ranked']}",
        f"{f['maup_lt10']['100 m grid']:.0f}%", f"{f['maup_lt10']['Wijk (20)']:.0f}%", f"{f['ranked_ground_poor_pct']:.0f}%",
        f"{sc['floor10']['added_ha']:.0f} ha", f"{sc['uniform30']['added_ha']:,.0f} ha",
    ]
    missing = [e for e in expected if e not in text]
    assert not missing, f"README does not quote: {missing}"


def test_dashboard_is_current_and_offline(R, city):
    html = (C.ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    assert data["R"] == R and len(data["buurten"]) == 116
    by = {b["id"]: b for b in data["buurten"]}
    for _, row in city.iterrows():
        assert abs(by[row.buurtcode]["cover"] - row.cover_pct) < 1e-3
    # nothing is loaded from the network; figures are the published PNG files, linked relative to the page
    assert not re.search(r'<(script|link|img|iframe)[^>]+(src|href)="https?://', html)
    assert "@import" not in html and "url(http" not in html
    for src in data["figures"].values():
        assert src.startswith("../outputs/figures/") and (C.ROOT / "dashboard" / src).resolve().is_file(), src


def test_every_linked_figure_exists_and_none_is_orphaned():
    """README, results.md, the planting study and the dashboard link the same PNG files; each file is used."""
    linked = set()
    for doc in ("README.md", "results.md", "docs/planting_opportunity_study.md"):
        text = (C.ROOT / doc).read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+\.png)\)", text):
            path = ((C.ROOT / doc).parent / target).resolve()
            assert path.is_file(), f"{doc} links a missing figure: {target}"
            linked.add(path.name)
    html = (C.ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    linked |= set(re.findall(r"outputs/figures/(fig\d\d_[a-z0-9_]+\.png)", html))
    on_disk = {p.name for p in C.FIGURES.glob("fig*.png")}
    assert on_disk == linked, f"orphaned: {sorted(on_disk - linked)}; missing: {sorted(linked - on_disk)}"


def test_seeded_experiments_are_stable(R):
    # documented expectations of the random experiments; a change here means the seed or the method changed
    assert R["priority"]["draws"] == 20000 and R["uncertainty"]["stress_draws"] == 200
    assert np.isclose(R["spatial"]["moran_cover"]["I"], 0.2241, atol=1e-3)
