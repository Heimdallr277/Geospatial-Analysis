# City Layers

**Tree canopy in Eindhoven's 116 neighborhoods: measured from a national 10 m map, compared with similar Dutch neighborhoods, and ranked for planting.**

An independent GIS project in Python and QGIS on open Dutch data: the RIVM tree-cover map (2022), CBS neighborhood statistics (2024) and Eindhoven's public green and tree registers.

[Results gallery](results.md) · [Interactive dashboard](https://heimdallr277.github.io/Geospatial-Analysis/dashboard/) · [Planting study](docs/planting_opportunity_study.md) · [QGIS project](docs/qgis.md) · [Data sources](data/README.md)

![Three maps of Eindhoven's neighborhoods: share of area under tree crown, hectares of crown short of 30%, and crown area per resident](outputs/figures/fig07_buurt_screening.png)

*The 102 residential buurten (CBS neighborhoods) read three ways. The palest buurt in (a) is not the darkest in (b), and crown area per resident (c) is highest at the city's edges, where fewer residents share more canopy. Hatched buurten have fewer than 100 residents and are not ranked.*

Witte Dame, in the city center, has the lowest share (2.2%). Blixembosch-Oost, a suburb in the north at 8.5%, needs the most crown area (35.7 ha): hectares are the gap in percentage points times the buurt's area, and Blixembosch-Oost covers 166 ha against Witte Dame's 18 ha. Ranked by share and by hectares, the buurten barely agree (Kendall's τ = 0.11), and the two top-15 lists share 2 buurten. Share measures severity, hectares the amount of planting, and crown area per resident the provision per person.

## Findings

1. **Low cover is the norm.** The median residential buurt has 11.5% tree cover. 97 of 102 are below 30% and 40 are below 10%; 43% of residents live in a buurt below 10%.
2. **Eindhoven is typical of large Dutch cities.** Resident-weighted cover of 10.7% puts it at rank 17 of 32 municipalities with at least 100,000 residents. Only 3.2% of Dutch residential buurten reach 30%. For 98 of 102 Eindhoven buurten, 30% lies above what nine in ten comparable neighborhoods have.
3. **The spatial unit changes the answer.** The share of the city classed below 10% falls from 53% on a 100 m grid to 27% for buurten and 6% for wijken (districts). Within 100 m, 47% of the ground in residential buurten has less than 10% cover.
4. **Low canopy falls on dense neighborhoods.** Cover drops as residents per hectare rise (Spearman ρ = -0.64), and low cover clusters around the center (Moran's I = 0.22).
5. **The allocation rule matters more than the budget.** A 10% floor in every buurt needs 60 ha of new crown area and lifts every resident out of the lowest class. A uniform 30% needs 1,001 ha, double today's crown area. Spent densest-first instead of worst-first, clearing the lowest class takes 924 ha.
6. **Few priorities are robust.** Under 20,000 random weightings of five criteria, only Witte Dame is in the top ten at least 90% of the time; 18 more buurten are contested.

All results describe mapped cover of trees taller than 2.5 m in 2022.

## Approach

![Framework diagram: six questions (measure, benchmark, scale, pattern, distribution, decide), each with a spatial method, above a band of uncertainty checks and four outputs](outputs/figures/fig01_framework_gis_nbs.png)

*Each question builds on the one before it, from measuring cover to deciding where to act. The gray band lists the checks that qualify every answer, such as how blank raster cells are read and how large map errors could be. The bottom row is what the analysis delivers: reference targets and requirements in hectares.*

Cover per buurt is the sum of the stored percentages of the 10 m cells whose center lies inside it, divided by the number of cells. The RIVM map leaves treeless cells blank without defining them; four checks support reading them as 0% ([evidence](results.md#data-what-the-10-m-map-shows)). Each buurt is compared with the 250 Dutch buurten in other municipalities that are most similar in address density, dwelling density, housing type and recent construction. Data, method, metric and Python module per question are in the [analytical design](outputs/figures/fig04_analytical_design.png); the [workflow](outputs/figures/fig05_workflow.png) shows the pipeline.

## Where to look first: Witte Dame and Blixembosch-Oost

![Two maps comparing candidate planting ground: seven small patches in Witte Dame and 124 patches in Blixembosch-Oost, with the first five visits numbered](outputs/figures/fig28_planting_opportunities.png)

*Candidate ground (orange) in the two extremes of the screening, with the first five site visits numbered. Witte Dame offers a few small lawns near Lichtstraat; Blixembosch-Oost has large lawns in its southwest green zone. Note the different map scales.*

The citywide scenarios size requirements but do not locate planting space. This study adds Eindhoven's public green polygons and tree inventory for the two neighborhoods to find where to look first.

| | Witte Dame | Blixembosch-Oost |
| --- | --- | --- |
| Mapped public green | 22,842 m² (12% of the area) | 397,622 m² (24% of the area) |
| Candidate ground to inspect | 1,540 m² in 7 patches | 64,457 m² in 124 patches |
| Compared with the crown area lacking for 30% | 3% of 5.1 ha | 18% of 35.7 ha |
| Visit first | Two lawns at Lichtstraat, 657 and 394 m² | Lawns near George Orwelllaan, the largest 11,209 m² |
| Settle before planting | 12,908 m² of register polygons with no vegetation type | 5.0 ha of woodland laid out in 2018 that the 2022 canopy map does not show yet |

- **Witte Dame.** Public lawns cannot close the gap. The rest of the neighborhood is paved or private, which a screening of public green cannot assess.
- **Blixembosch-Oost.** The first five patches hold 22,415 m². A further 64,287 m² of grass belongs to another owner, mostly the municipal land department, and was left out.

Candidate ground is grass owned by the municipal public-space department, at least 5 m from every inventoried tree, outside 10 m cells with closed canopy, wider than 4 m and at least 50 m². It marks where a site visit is worthwhile, not plantable area. The municipal layers were retrieved on November 20, 2026; the canopy map shows 2022.

## Explore further

| To see | Open |
| --- | --- |
| Figures for each research question, with captions | [results.md](results.md) |
| Peer comparisons, spatial scale, priority rankings with your own weights, allocation scenarios | [Dashboard](https://heimdallr277.github.io/Geospatial-Analysis/dashboard/), chapters 2, 3 and 6 |
| Profiles and a sortable table of all 116 buurten, with CSV download | Dashboard, any chapter |
| Data dates, screening rules, shortlists and site checklist of the planting study | [docs/planting_opportunity_study.md](docs/planting_opportunity_study.md) |
| Editable maps and print layouts | [`Canopy_Pathways_Eindhoven.qgz`](Canopy_Pathways_Eindhoven.qgz), guide in [docs/qgis.md](docs/qgis.md) |
| Every number quoted | [`outputs/results.json`](outputs/results.json); planting study in [`outputs/tables/planting_summary.json`](outputs/tables/planting_summary.json) |

The dashboard also runs offline: download the repository and open `dashboard/index.html` in a browser.

## Repository layout

```
Canopy_Pathways_Eindhoven.qgz   QGIS project; relative paths to data/extracts and outputs/layers
results.md                      results gallery
data/
  extracts/                     compact national and municipal extracts built by stage 0 (bundled)
  published/                    published estimates used as cross-checks; reference table for the regression test
  raw/, municipal/              places for the full downloads (not tracked)
src/canopy_pathways/            analysis package, one module per component
scripts/                        extracts (00), citywide analysis (01), planting study (04)
outputs/
  figures/                      PNG figures shown in README, results.md and the dashboard
  layers/                       GeoPackage and GeoTIFF layers used by the QGIS project
  tables/                       CSV and JSON result tables
  results.json                  citywide numbers quoted in README, results.md and the dashboard
dashboard/                      index.html, self-contained; license of the embedded Inter font
docs/                           planting study, QGIS guide
tests/                          unit tests and consistency checks between outputs
```

## Data and credits

| Dataset | Provider | License |
| --- | --- | --- |
| Groenkaart van Nederland, enkel bomen (tree cover 2022, 10 m) | Atlas Natuurlijk Kapitaal / RIVM | Public Domain Mark; credit ANK |
| Wijk- en buurtkaart 2024, version 2 | CBS / Kadaster | CC BY 4.0 |
| Canopy estimates for ten buurten (2023 imagery) | Natuur & Milieu / Sweco | Attributed numerical extract |
| Buurt areas, list of the greening program *Vergroenen groenarme buurten* | Gemeente Eindhoven | Public domain |
| Openbaar groen (public green polygons) | Gemeente Eindhoven | Public Domain Mark |
| Bomen (tree inventory) | Gemeente Eindhoven | Public Domain Mark |

Download links, checksums and field notes are in [data/README.md](data/README.md). Code is under the [MIT license](LICENSE); each dataset keeps its own license. The dashboard embeds a subset of the Inter typeface ([SIL Open Font License](dashboard/LICENSE-Inter.txt)).

## Scope and limits

- **One product, one year.** No trend can be derived, and the provider publishes no accuracy assessment. Reading blank cells as treeless is an inference; a stress test with correlated map errors shows the low end of the ranking holds while counts near the 10% threshold do not.
- **Cover is not benefit.** Cooling, health and biodiversity effects are not modeled.
- **Peer references describe what comparable neighborhoods have today**, not what a given street can reach.
- **Citywide scenarios are requirement accounts** with a 30% cap per buurt and no data on ownership or cost.
- **Resident statistics are neighborhood totals.** Associations are area-level and descriptive; the CBS release has no income data.

Next steps: a citywide feasibility layer from the BGT topographic base and municipal registers, canopy change from successive AHN elevation models, and a link from cover to temperature.

## Citation

Mu, X. (2026). *City Layers: tree canopy in Eindhoven's neighborhoods*. See [CITATION.cff](CITATION.cff).
