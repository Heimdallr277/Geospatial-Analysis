# Data

All inputs are open.

## Sources

| Source | What is used | Reuse and attribution |
| --- | --- | --- |
| **Groenkaart van Nederland, enkel bomen** (Atlas Natuurlijk Kapitaal / RIVM), 2022 imagery, published January 2024 | National raster, 10 m, 27,000 × 31,250 cells, Int16, EPSG:28992, upper-left corner (10000, 618750) m. Each cell stores the percentage of its area under trees taller than 2.5 m (1-100) or -9999. Derived from 2022 color-infrared aerial imagery (0.25 m), AHN4 elevation (0.5 m) and BAG buildings. Public and private land. | Public Domain Mark 1.0. Credit: Atlas Natuurlijk Kapitaal (ANK), atlasnatuurlijkkapitaal.nl. [Product page](https://www.atlasnatuurlijkkapitaal.nl/bomen-in-nederland-0) · [metadata](https://data.rivm.nl/meta/1BskrFNpO/api/records/89611780-75d6-4163-935f-9bc0a738f7ca) · [download](https://data.rivm.nl/data/ank/rivm_20231221_bomenkaart_2022.zip) |
| **Wijk- en buurtkaart 2024, version 2** (CBS / Kadaster) | GeoPackage with layers `buurten` (14,668), `wijken`, `gemeenten` in EPSG:28992, with key figures per unit. | CC BY 4.0. Credit: CBS / Kadaster. [Dataset](https://www.cbs.nl/nl-nl/dossier/nederland-regionaal/geografische-data/wijk-en-buurtkaart-2024) · [download](https://geodata.cbs.nl/files/Wijkenbuurtkaart/WijkBuurtkaart_2024_v2.zip). The dataset page now offers version 3; the extracts and checksums refer to version 2. |
| **Natuur & Milieu / Sweco**, *Waar groen het hardst nodig is* (December 2025), Appendix I | Whole-buurt canopy percentages (integers, 2023 aerial imagery) and public green per dwelling for ten Eindhoven buurten. Used only as an independent cross-check. | Attributed numerical extract; no open license asserted. [Report](https://natuurenmilieu.nl/app/uploads/NM-2025-Waar-groen-het-hardst-nodig-is.pdf) |
| **Gemeente Eindhoven** open data | Tabulated areas of the ten cross-check buurten (*Buurtgrens*); names of the nine buurten in the program *Vergroenen groenarme buurten*. | Public domain as marked by the portal. [Buurten](https://data.eindhoven.nl/explore/dataset/buurten/) · [program](https://data.eindhoven.nl/explore/dataset/vergroenen-groenarme-buurten/) |

## Checksums of the national files

| File | SHA-256 |
| --- | --- |
| `wijkenbuurten_2024_v2.gpkg` | `f5083ac0f93ac96dc4875493fcdc5e7cc6d7de4faeff5760613c07da58bea265` |
| `rivm_20231221_bomenkaart_2022.tif` | `6c2666cf617c552d8504069064a58230616a50e0ba6d17c74800c5e0573e5493` |

`scripts/00_prepare_extracts.py` refuses other checksums unless `--skip-checksum` is given, so a changed download cannot silently replace this snapshot.

## `extracts/`

| File | Content |
| --- | --- |
| `national_buurt_canopy.csv` | One row per Dutch buurt: the CBS fields listed in `config.CBS_FIELDS` as stored (special codes untouched), plus `zone_cells` (*N*), `valued_cells` (*V*), `sum_pct` (*S*), polygon area and a representative point. |
| `eindhoven.gpkg` | Layers `buurten` (116, same fields plus geometry), `wijken` (20), `gemeente`, `context_gemeenten` (neighboring municipalities clipped to the raster window) and `nl_outline` (generalized national outline). |
| `rivm_2022_10m_eindhoven.tif` | Window of the national grid covering the municipal envelope plus 1 km, copied without resampling. |
| `national_cover_500m.tif` | Mean tree cover on a 500 m grid (percent × 100, UInt16), for the national context map. |
| `extracts.json` | Checksums, window position, and the national histogram of stored values. |

## `published/`

| File | Content |
| --- | --- |
| `reported_canopy_2023.csv` | The ten published estimates (buurt code, name, canopy %, public green per dwelling). |
| `municipal_areas.csv` | Municipal areas of the same ten buurten. |
| `greening_program.csv` | Names of the nine buurten in the municipal greening program. |
| `reference_city_screening.csv` | Regression fixture: the 116-row reference screening table. The test suite requires that the pipeline reproduces its counts, cover, groups and ranks. |

## Notes on the data

**CBS special values.** -99997 means confidential or not present, -99995 published in a later version, -99991 no longer published at this level. They are stored as delivered and treated as missing; nothing is imputed. Resident counts are rounded by CBS to multiples of five. The 2024 v2 file holds no income statistics.

**Blank cells (-9999) in the tree map.** The provider documents the values 1-100 but not the blank value. Eight provider and catalog documents were checked on November 19, 2026 (the RIVM metadata record, data.overheid.nl dataset 14394, the ANK product page, the ANK WMS capabilities, the ANK download directory, PBL publication 6174, the metadata of the RIVM green-percentage-per-buurt product, and the `readme.txt` inside the archive). None defines the value or supplies a validity mask; the readme calls the product nationwide. The project reads blank cells as 0% tree cover on the strength of four checks that are recomputed in every run (no stored zero among 84.9 million valued cells nationwide; a monotone crown-edge gradient; blanks within tens of meters of valued cells; agreement with an independent estimate). A provider definition would replace this reading.

**Cell-center rule.** A cell belongs to the polygon that contains its center. Counting every touched cell instead changes buurt cover by 0.2 percentage points on average.

**Two different products.** The published 2023 estimates and the 2022 raster differ in year, method and height threshold. Differences between them are differences between measurements, not change over time.

## Municipal layers for the planting-opportunity study

| Layer | Dataset on data.eindhoven.nl | Retrieved | Records in the export | License |
| --- | --- | --- | --- | --- |
| Openbaar groen (public green polygons) | [`openbaar-groen0`](https://data.eindhoven.nl/explore/dataset/openbaar-groen0/) | Nov 20, 2026 | 60,321 | Public Domain Mark |
| Bomen (tree inventory) | [`bomen`](https://data.eindhoven.nl/explore/dataset/bomen/) | Nov 20, 2026 | 127,887 | Public Domain Mark |

The full GeoJSON exports (99 MB and 69 MB) are not bundled. `extracts/municipal_focus.gpkg` holds the features within 50 m of Witte Dame and Blixembosch-Oost (1,711 polygons, 3,762 trees) with all source fields, reprojected to EPSG:28992. `extracts/municipal_focus.json` records the SHA-256 checksum, size and record count of each export and the retrieval date. The portal updates Openbaar groen quarterly and Bomen weekly; on the retrieval date the national catalog (data.overheid.nl) listed October 13 and November 10, 2026 as their last updates.

To refresh, run `python scripts/04_planting_opportunities.py --download`, or put new exports in `municipal/` (create it) and pass `--retrieved YYYY-MM-DD`.

Field notes: Openbaar groen has a main category (`hoofd_categorie`) and a management category (`categorie`), owner (`eigenaar`), manager (`beheerder`), slope (`terrein_helling`) and mowing regime (`maatregel`); about a quarter of its polygons citywide carry no category. It leaves out solitary trees. Bomen records species, plant year, a height class, target form and an indicative protection status; it has no crown diameter, and trees in woodland are usually absent.
