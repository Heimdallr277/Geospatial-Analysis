"""Zonal counts, cover formulas and the reproduction of the reference screening."""
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from canopy_pathways import config as C
from canopy_pathways import screening as S
from canopy_pathways.zonal import cover_bounds, cover_pct, zonal_counts


def test_zonal_counts_cell_center_rule(tmp_path):
    a = np.full((20, 20), C.NODATA, dtype="int16")
    a[0:10, 0:10] = 50          # 100 valued cells of 50%
    a[15, 15] = 100
    path = tmp_path / "r.tif"
    with rasterio.open(path, "w", driver="GTiff", height=20, width=20, count=1, dtype="int16", crs="EPSG:28992",
                       transform=from_origin(0, 200, 10, 10), nodata=C.NODATA) as ds:
        ds.write(a, 1)
    zones = [box(0, 100, 100, 200), box(100, 0, 200, 100), box(0, 0, 95.1, 100)]      # third zone cuts cells
    z = zonal_counts(path, zones, strip_rows=7)
    assert z["N"].tolist() == [100, 100, 100]        # center at x = 95 lies inside 95.1
    assert z["V"].tolist() == [100, 1, 0]
    assert z["S"].tolist() == [5000, 100, 0]
    assert z["hist_all"][0] == 0 and z["hist_all"][50] == 100


def test_cover_and_bounds():
    lower, upper = cover_bounds([100, 10], [25, 10], [1000, 500])
    assert np.allclose(cover_pct([100, 10], [1000, 500]), [10, 50])
    assert np.allclose(lower, [10, 50]) and np.allclose(upper, [85, 50])


def test_competition_ranks_share_ties():
    r = S.competition_ranks(pd.Series([5.0, 9.0, 9.0, 1.0]))
    assert r.tolist() == [3, 1, 1, 4]


def test_city_reproduces_reference_for_all_116_buurten():
    city = S.load_city()
    ref = pd.read_csv(C.PUBLISHED / "reference_city_screening.csv")
    m = city.merge(ref, left_on="buurtcode", right_on="buurt_code", suffixes=("", "_ref"))
    assert len(m) == 116
    assert (m.zone_cells == m.zone_cells_ref).all()
    assert (m.valued_cells == m.valid_cells).all()
    assert np.allclose(m.sum_pct / 100, m.crown_cell_equiv)
    assert np.allclose(m.cover_pct, m.cover_pct_ref, atol=1e-6)
    assert (m.group == m.group_ref).all()
    assert (m.rank_pp.astype(float).fillna(-1) == m.rank_pp_ref.fillna(-1)).all()
    assert (m.rank_ha.astype(float).fillna(-1) == m.rank_ha_ref.fillna(-1)).all()
    assert np.allclose(m.ha_30, m.ha_30_ref, atol=1e-5)


def test_groups_and_coded_values():
    city = S.load_city()
    assert city.group.value_counts().to_dict() == {"ranked": 102, "non_residential": 14}
    assert (city.loc[city.group == "non_residential", "residents"] < C.MIN_RESIDENTS).all()
    nat = S.load_national()
    assert len(nat) == 14668
    assert (nat.select_dtypes("number").drop(columns=["x", "y", "residents_raw"]).min().dropna() >= 0).all()   # no CBS code left
