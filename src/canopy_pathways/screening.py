"""Load the extracts and derive the screening table: groups, cover, shortfalls and ranks.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

from . import config as C
from .zonal import cover_bounds, cover_pct

NUMERIC_CBS = [f for f in C.CBS_FIELDS if f not in
               {"buurtcode", "buurtnaam", "wijkcode", "gemeentecode", "gemeentenaam", "water", "jrstatcode"}]

# Short analysis names for CBS fields.
RENAME = {
    "omgevingsadressendichtheid": "address_density",
    "stedelijkheid_adressen_per_km2": "urbanity_class",
    "bevolkingsdichtheid_inwoners_per_km2": "pop_density_km2",
    "aantal_inwoners": "residents",
    "percentage_personen_0_tot_15_jaar": "pct_age_0_14",
    "percentage_personen_65_jaar_en_ouder": "pct_age_65plus",
    "aantal_huishoudens": "households",
    "percentage_eenpersoonshuishoudens": "pct_single_households",
    "percentage_huishoudens_met_kinderen": "pct_households_children",
    "percentage_met_herkomstland_buiten_europa": "pct_origin_outside_europe",
    "woningvoorraad": "dwellings",
    "gemiddelde_woningwaarde": "woz_value_k_eur",
    "percentage_eengezinswoning": "pct_single_family",
    "percentage_meergezinswoning": "pct_multi_family",
    "perc_bouwjaar_afgelopen_10_jaar": "pct_built_last_10y",
    "percentage_koopwoningen": "pct_owner_occupied",
    "percentage_huurwoningen": "pct_rental",
    "perc_huurwoningen_in_bezit_woningcorporaties": "pct_social_rent",
    "oppervlakte_totaal_in_ha": "cbs_total_ha",
    "oppervlakte_land_in_ha": "cbs_land_ha",
    "oppervlakte_water_in_ha": "cbs_water_ha",
}


def clean_cbs(df: pd.DataFrame) -> pd.DataFrame:
    """Replace CBS special codes (negative values) by NaN and apply the short names.
    """
    out = df.copy()
    out["residents_raw"] = out["aantal_inwoners"]
    for col in NUMERIC_CBS:
        v = pd.to_numeric(out[col], errors="coerce").astype(float)
        out[col] = v.where(v >= 0)
    return out.rename(columns=RENAME)


def competition_ranks(values: pd.Series) -> pd.Series:
    """1 = largest value; equal values share the best rank (1, 2, 2, 4)."""
    return values.round(9).rank(method="min", ascending=False).astype("Int64")


def derive(df: pd.DataFrame) -> pd.DataFrame:
    """Add groups, cover, bounds, shortfalls, ranks and crown area per resident."""
    out = clean_cbs(df)
    N, V, S = out["zone_cells"], out["valued_cells"], out["sum_pct"]
    out["cover_pct"] = cover_pct(N, S)
    lower, upper = cover_bounds(N, V, S)
    out["cover_upper_pct"] = upper
    out["valued_share_pct"] = 100 * V / N.where(N > 0)
    out["cover_valued_pct"] = (S / V.where(V > 0))
    out["crown_ha"] = S / 1e4                       # S m2 of crown
    out["area_ha"] = out["polygon_m2"] / 1e4
    water_share = out["cbs_water_ha"] / out["cbs_total_ha"].where(out["cbs_total_ha"] > 0)
    out["water_share"] = water_share
    group = np.where(out["water"].str.upper().eq("JA") | (water_share >= C.MAX_WATER_SHARE), "water",
             np.where(out["residents"].isna(), "residents_unknown",
              np.where(out["residents"] < C.MIN_RESIDENTS, "non_residential", "ranked")))
    out["group"] = group
    out["pp_30"] = (C.BENCHMARK_PCT - out["cover_pct"]).clip(lower=0)
    out["ha_30"] = out["pp_30"] / 100 * out["area_ha"]
    out["pp_30_bound_low"] = (C.BENCHMARK_PCT - out["cover_upper_pct"].clip(upper=100)).clip(lower=0)
    out["crown_m2_per_resident"] = (S / out["residents"].where(out["residents"] > 0))
    out["residents_per_ha"] = out["residents"] / out["area_ha"]
    out["dwellings_per_ha"] = out["dwellings"] / out["area_ha"]
    out["pct_age_sensitive"] = out["pct_age_0_14"] + out["pct_age_65plus"]
    return out


def add_ranks(df: pd.DataFrame) -> pd.DataFrame:
    """Shortfall ranks and cover percentile among ranked buurten of one table."""
    out = df.copy()
    r = out["group"].eq("ranked")
    for metric in ("pp", "ha"):
        out[f"rank_{metric}"] = pd.array([pd.NA] * len(out), dtype="Int64")
        out.loc[r, f"rank_{metric}"] = competition_ranks(out.loc[r, f"{metric}_30"])
    cov = out.loc[r, "cover_pct"]
    out["cover_percentile"] = np.nan
    out.loc[r, "cover_percentile"] = [100 * (cov < c - 1e-9).mean() for c in cov]
    out["cover_class"] = pd.cut(out["cover_pct"], [-np.inf, 10, 20, 30, np.inf], right=False,
                                labels=["<10%", "10 to <20%", "20 to <30%", "30% or more"]).astype(str)
    return out


def load_city() -> gpd.GeoDataFrame:
    """The 116 Eindhoven buurten with geometry and all derived screening fields."""
    g = gpd.read_file(C.EXTRACTS / "eindhoven.gpkg", layer="buurten")
    out = add_ranks(derive(pd.DataFrame(g.drop(columns="geometry"))))
    study = pd.read_csv(C.PUBLISHED / "reported_canopy_2023.csv")
    out["in_study"] = out["buurtcode"].isin(study["buurt_code"])
    return gpd.GeoDataFrame(out, geometry=g.geometry.values, crs=g.crs)


def load_national() -> pd.DataFrame:
    """All Dutch buurten (no geometry) with derived fields."""
    return derive(pd.read_csv(C.EXTRACTS / "national_buurt_canopy.csv"))


def residents_below(df: pd.DataFrame, blank_cover_pct: float = 0.0) -> pd.DataFrame:
    """Residents living in buurten below each threshold (descriptive).
    """
    known = df[df["residents"].notna()]
    blank_share = (known["zone_cells"] - known["valued_cells"]) / known["zone_cells"]
    cover = (known["cover_pct"] + blank_cover_pct * blank_share).clip(upper=100)
    total = known["residents"].sum()
    rows = []
    for t in C.THRESHOLDS_PCT:
        hit = cover < t - 1e-9
        rows.append({"blank_cover_pct": blank_cover_pct, "below_pct": t, "buurten": int(hit.sum()),
                     "residents": float(known.loc[hit, "residents"].sum()),
                     "share_of_residents_pct": 100 * known.loc[hit, "residents"].sum() / total})
    return pd.DataFrame(rows)
