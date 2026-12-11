"""Peer benchmark and sub-neighborhood (focal) analysis."""
import numpy as np
import pandas as pd
from affine import Affine

from canopy_pathways import benchmark as B
from canopy_pathways import focal as F
from canopy_pathways import screening as S


def synthetic_pool(n=600, seed=1):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "gemeentecode": rng.choice(["A", "B", "C"], n), "group": "ranked", "water_share": 0.0,
        "address_density": rng.uniform(100, 5000, n), "dwellings_per_ha": rng.uniform(1, 80, n),
        "pct_multi_family": rng.uniform(0, 100, n), "pct_built_last_10y": rng.uniform(0, 30, n)})
    df["cover_pct"] = 30 - 0.25 * df["dwellings_per_ha"] + rng.normal(0, 1, n)
    return df


def test_peers_exclude_own_municipality_and_follow_density():
    pool = B.peer_pool(synthetic_pool())
    targets = pool[pool.gemeentecode == "A"].head(40)
    st = B.peer_stats(targets, pool, k=30)
    assert (st.peer_n == 30).all()
    assert (st.peer_p10 <= st.peer_p50).all() and (st.peer_p50 <= st.peer_p90).all()
    # cover falls with density by construction, so peer medians must too
    assert np.corrcoef(targets.dwellings_per_ha, st.peer_p50)[0, 1] < -0.8
    only_a = pool[pool.gemeentecode == "A"]
    try:
        B.peer_stats(targets, only_a, k=5)
        raised = False
    except ValueError:
        raised = True
    assert raised                      # no peers outside the own municipality


def test_real_benchmark_is_calibrated():
    pool = B.peer_pool(S.load_national())
    c = B.calibration(pool, k=250, sample=1500)
    for q in B.QUANTILES:
        assert abs(c["below_share_pct"][f"p{q}"] - q) < 4
    assert all(v > 0 for v in c["pinball_skill"].values())


def test_municipal_table_ranks_eindhoven_among_large_cities():
    muni = B.municipal_table(S.load_national())
    assert len(muni) == 32 and muni.rank_pop_weighted.tolist() == list(range(1, 33))
    assert "Eindhoven" in set(muni.gemeentenaam)


def test_disk_and_focal_mean():
    k = F.disk(100)
    assert abs(k.sum() - 1) < 1e-6 and k.shape == (21, 21) and k[0, 0] == 0
    flat = np.full((80, 80), 20, dtype=np.float32)
    assert np.allclose(F.focal_mean(flat, 100)[25:55, 25:55], 20, atol=1e-3)


def test_structure_separates_stands_from_dispersed_trees():
    cover = np.zeros((40, 40), dtype=np.float32)
    cover[2:12, 2:12] = 80            # 100 cells = 1 ha of closed canopy: a stand
    cover[30, 30] = 90                # a single tree: dispersed
    labels = np.ones((40, 40), dtype="int32")
    st, cls = F.canopy_structure(cover, labels, 1)
    assert cls[5, 5] == 2 and cls[30, 30] == 1 and cls[20, 20] == 0
    assert abs(st.stand_share_of_crown_pct[0] - 100 * 8000 / 8090) < 1e-6


def test_block_cover_and_scale_table():
    cover = np.zeros((20, 20), dtype=np.float32)
    cover[:10] = 40
    mask = np.ones((20, 20), bool)
    block, share, _ = F.block_cover(cover, mask, Affine(10, 0, 0, 0, -10, 200), 100)
    assert block.shape == (2, 2) and np.allclose(block, [[40, 40], [0, 0]]) and np.allclose(share, 1)
    t = F.maup_table(cover, mask, Affine(10, 0, 0, 0, -10, 200), {}, sizes=(100, 200))
    row = t.set_index("unit").loc["200 m grid"]
    assert row.area_20_30_pct == 100       # one block at the mean of 20%: the extremes are averaged away
