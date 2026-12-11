"""Paths, constants and rules fixed before results are read.

Everything is in Amersfoort / RD New (EPSG:28992), meters. The RIVM grid is 10 m.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
EXTRACTS = DATA / "extracts"
PUBLISHED = DATA / "published"
OUT = ROOT / "outputs"
TABLES = OUT / "tables"
FIGURES = OUT / "figures"
LAYERS = OUT / "layers"

CRS = "EPSG:28992"
CELL_M = 10.0
NODATA = -9999
MUNICIPALITY = "GM0772"
MUNICIPALITY_NAME = "Eindhoven"

# Checksums of the two national downloads (see data/README.md).
SHA256 = {
    "wijkenbuurten_2024_v2.gpkg": "f5083ac0f93ac96dc4875493fcdc5e7cc6d7de4faeff5760613c07da58bea265",
    "rivm_20231221_bomenkaart_2022.tif": "6c2666cf617c552d8504069064a58230616a50e0ba6d17c74800c5e0573e5493",
}

# Screening rules, fixed before any city value was read.
BENCHMARK_PCT = 30.0
THRESHOLDS_PCT = (10.0, 20.0, 30.0)
MIN_RESIDENTS = 100
MAX_WATER_SHARE = 0.5
BLANK_COVER_SENSITIVITY_PCT = (0.0, 2.5, 5.0)

# Margin around the municipal envelope kept in the raster extract, so focal
# statistics up to a 500 m radius are not truncated at the city edge.
WINDOW_MARGIN_M = 1000.0

# CBS special values (Toelichting Wijk- en Buurtkaart 2023-2025, section 3).
CBS_SPECIAL = {-99997: "confidential or not present", -99995: "published in a later version",
               -99991: "no longer published at this level"}

# CBS attributes copied into the extracts (stored names).
CBS_FIELDS = [
    "buurtcode", "buurtnaam", "wijkcode", "gemeentecode", "gemeentenaam", "water",
    "omgevingsadressendichtheid", "stedelijkheid_adressen_per_km2",
    "bevolkingsdichtheid_inwoners_per_km2", "aantal_inwoners",
    "percentage_personen_0_tot_15_jaar", "percentage_personen_65_jaar_en_ouder",
    "aantal_huishoudens", "percentage_eenpersoonshuishoudens",
    "percentage_huishoudens_met_kinderen", "percentage_met_herkomstland_buiten_europa",
    "woningvoorraad", "gemiddelde_woningwaarde", "percentage_eengezinswoning",
    "percentage_meergezinswoning", "perc_bouwjaar_afgelopen_10_jaar",
    "percentage_koopwoningen", "percentage_huurwoningen",
    "perc_huurwoningen_in_bezit_woningcorporaties", "oppervlakte_totaal_in_ha",
    "oppervlakte_land_in_ha", "oppervlakte_water_in_ha", "jrstatcode",
]

SEED = 20261120
