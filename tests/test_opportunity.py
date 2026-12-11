"""Planting-opportunity screening on a synthetic block with known answers."""
import geopandas as gpd
import numpy as np
import pytest
from affine import Affine
from shapely.geometry import Point, box

from canopy_pathways import opportunity as opp
from canopy_pathways import screening

CRS = "EPSG:28992"
TRANSFORM = Affine(10, 0, 1000, 0, -10, 2000)
BLOCK = box(1050, 1750, 1250, 1950)


def block():
    green = gpd.GeoDataFrame({
        "OBJECTID": [1, 2, 3, 4, 5, 6, 7, 8],
        "STRAAT": ["Lawnstraat", "Stripstraat", "Bosstraat", "Ruwstraat", "Kleinstraat", "Heesterstraat",
                   "Reservestraat", "Speelstraat"],
        "HOOFD_CATEGORIE": ["Gazon", "Gazon", "Bosplantsoen", "Schraal gras", "Gazon", "Sierplantsoen", "Gazon", "Gazon"],
        "CATEGORIE": ["Gazon", "Gazon", "Bosplantsoen", "Schraal Gras Berm", "Gazon", "Bloeiheesters", "Gazon", "Speelveld"],
        "EIGENAAR": ["BOR"] * 6 + ["Grond en Vastgoed", "BOR"],
        "BEHEERDER": ["BOR Stedelijk"] * 3 + ["BOR Natuur"] + ["BOR Stedelijk"] * 4,
        "TERREIN_HELLING": ["Horizontaal"] * 3 + ["1:3 - 1:2"] + ["Horizontaal"] * 4,
    }, geometry=[
        box(1060, 1800, 1100, 1840),   # 40 x 40 m lawn with one tree in the middle
        box(1120, 1800, 1123.5, 1900), # 3.5 m strip: too narrow
        box(1150, 1800, 1200, 1850),   # woodland planting: already canopy
        box(1150, 1880, 1180, 1900),   # 30 x 20 m rough grass, one 10 m cell under closed canopy
        box(1220, 1760, 1226, 1766),   # 36 m2: too small
        box(1210, 1900, 1240, 1930),   # shrub bed: reported, not counted
        box(1060, 1900, 1090, 1930),   # lawn held by the land department: set apart
        box(1200, 1800, 1240, 1840),   # play field: reserved use
    ], crs=CRS)
    trees = gpd.GeoDataFrame({"BOOMSOORT": ["Tilia cordata"], "PLANTJAAR": ["2023"], "KROONDIAMETER": ["5-10 m"]},
                             geometry=[Point(1080, 1820)], crs=CRS)
    cover = np.zeros((30, 30), dtype="float32")
    cover[10, 15] = 80           # cell x 1150-1160, y 1890-1900
    near = np.zeros_like(cover)
    near[8:13, 13:20] = 35       # the rough-grass patch has canopy around it, above the benchmark
    return opp.normalize_green(green), opp.normalize_trees(trees), cover, near


def test_classes_and_parsers():
    assert opp.classify("Gazon", "Gazon") == "open" and opp.classify("Schraal Gras Berm", "Schraal gras") == "open"
    assert opp.classify("Kruidenrijk Gras", "Gazon") == "open" and opp.classify("Bos n.t.b.", "Bos") == "woody"
    assert opp.classify("Speelveld", "Gazon") == "reserved" and opp.classify("Schraal Gras Verkeerskop", "Schraal gras") == "reserved"
    assert opp.classify("Honden Losloop Terrein", "Schraal gras") == "reserved" and opp.classify("Volkstuin", "Overig") == "reserved"
    assert opp.classify("Vaste planten extensief", "Sierplantsoen") == "shrub" and opp.classify(None, "Sierplantsoen") == "shrub"
    assert opp.classify("Onbeplant Terrein", "Onbeplant") == "other" and opp.classify(None, None) == "unclassified"
    assert opp.classify("Ruw gras") == "open" and opp.classify("Heesters") == "shrub"      # fallback patterns
    assert opp._upper_number("5-10 m") == 10 and np.isnan(opp._upper_number(None))
    assert opp._year("2019-03-01") == 2019 and np.isnan(opp._year("onbekend"))


def test_candidate_ground_matches_hand_calculation():
    green, trees, cover, near = block()
    rules = opp.Rules()
    win = opp.window(cover, near, TRANSFORM, BLOCK)
    patches = opp.candidate_ground(green, trees, win, BLOCK, rules)
    assert list(patches["straat"]) == ["Lawnstraat", "Ruwstraat"]
    lawn, rough = patches.iloc[0], patches.iloc[1]
    assert lawn["area_m2"] == pytest.approx(1600 - np.pi * 25, abs=1.0)   # 5 m clearance (crown 10 m / 2)
    assert rough["area_m2"] == pytest.approx(500, abs=0.5)                 # 600 minus one canopied cell
    assert lawn["tier"] == "A" and rough["tier"] == "B" and list(patches["rank"]) == [1, 2]
    assert lawn["inner_radius_m"] == pytest.approx(9.6, abs=0.2) and rough["inner_radius_m"] == pytest.approx(10, abs=0.2)
    assert lawn["cover_within_radius_pct"] == 0 and rough["cover_within_radius_pct"] == 35
    assert lawn["trees_within_15m"] == 1 and lawn["nearest_tree_m"] == pytest.approx(5.0, abs=0.1)
    assert "canopy-poor surroundings" in lawn["why"] and patches.geometry.within(BLOCK.buffer(0.01)).all()
    assert lawn["checks"] == "" and rough["slope_share_pct"] == 100 and lawn["place"] == "Lawnstraat"
    assert 1060 < lawn["x_rd"] < 1100 and 1800 < lawn["y_rd"] < 1840 and "benchmark" in rough["why"]
    assert "slope" in rough["checks"] and "BOR Natuur" in rough["checks"] and "low-nutrient" in rough["checks"]


def test_screen_summary_and_sensitivity():
    green, trees, cover, near = block()
    buurt = gpd.GeoDataFrame({"buurtnaam": ["Block"]}, geometry=[BLOCK], crs=CRS).iloc[0]
    result = opp.screen(buurt, green, trees, cover, TRANSFORM, focal_pct=near)
    s = result["summary"]
    assert s["open_green_m2"] == pytest.approx(1600 + 350 + 600 + 36) and s["woody_green_m2"] == pytest.approx(2500)
    assert s["shrub_green_m2"] == pytest.approx(900) and s["inventoried_trees"] == 1
    assert s["open_other_owner_m2"] == pytest.approx(900) and s["reserved_green_m2"] == pytest.approx(1600)
    assert s["trees_outside_green_polygons"] == 0 and "trees_with_crown_diameter" not in s
    assert s["candidate_patches"] == 2 and s["candidate_m2"] == pytest.approx(result["patches"]["area_m2"].sum())
    assert s["trees_planted_since_2022"] == 1 and s["closed_canopy_ha"] == pytest.approx(0.01)
    sens = result["sensitivity"].set_index(["parameter", "value"])["candidate_m2"]
    assert sens[("tree_clearance_m", 8.0)] < sens[("default", "")]
    assert sens[("min_width_m", 3.0)] == pytest.approx(sens[("default", "")] + 350, abs=1)   # the strip returns
    assert sens[("min_patch_m2", 25.0)] == pytest.approx(sens[("default", "")] + 36, abs=1)  # the small lawn returns
    assert sens[("closed_canopy_pct", 70.0)] == pytest.approx(sens[("default", "")])         # cell is 80%: still out
    streets = result["streets"]
    assert list(streets["straat"]) == ["Lawnstraat", "Ruwstraat"] and streets["patches"].sum() == 2
    assert s["shortlist_also_top_by_area"] == 2 and s["untyped_polygons"] == [] and s["woody_low_cover_polygons"] == 1
    assert s["woodland_to_check"][0]["area_m2"] == 2500 and s["woodland_to_check"][0]["place"] == "Bosstraat"
    green_out = result["green"]
    assert green_out.loc[green_out["straat"] == "Ruwstraat", "canopy_pct_2022"].iloc[0] == pytest.approx(80 / 6, abs=0.1)


def test_no_open_green_gives_empty_shortlist():
    green, trees, cover, near = block()
    win = opp.window(cover, near, TRANSFORM, BLOCK)
    patches = opp.candidate_ground(green[green["green_class"] == "woody"], trees, win, BLOCK)
    assert patches.empty and "area_m2" in patches.columns


def test_focus_neighborhoods_follow_the_screening():
    focus = opp.focus_buurten(screening.load_city())
    assert list(focus["buurtnaam"]) == ["Witte Dame", "Blixembosch-Oost"]
    assert focus["cover_pct"].round(1).tolist() == [2.2, 8.5] and focus["ha_30"].round(1).tolist() == [5.1, 35.7]
