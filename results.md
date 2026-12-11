# Results

Figures for each research question, with what to notice in each. Select a figure to open it at full resolution. The [dashboard](https://heimdallr277.github.io/Geospatial-Analysis/dashboard/) has interactive versions of the peer, scale, priority and allocation views. Numbers refer to the 102 residential buurten unless stated otherwise. Back to the [README](README.md).

[Data](#data-what-the-10-m-map-shows) · [Benchmark](#benchmark-is-this-low-for-a-place-like-this) · [Scale](#scale-does-the-unit-change-the-answer) · [Residents](#residents-who-lives-with-little-canopy) · [Decisions](#decisions-where-first-how-much-how-sure) · [Robustness](#robustness)

## Data: what the 10 m map shows

![Eindhoven on the 10 m tree-cover raster, with two 1.5 km windows: scattered crowns in the city center and closed canopy in Schuttersbosch](outputs/figures/fig03_canopy_10m.png)

Because each cell stores a share of 100 m², summing the stored percentages over a buurt gives its crown area in m². Compare the single street-tree crowns between blank cells in the city center (A) with the nearly closed canopy of Schuttersbosch (B).

![Three charts on blank raster cells: crown-edge gradient, distance to the nearest tree cell, and published estimates against two readings of the raster](outputs/figures/fig06_blank_evidence.png)

The provider does not define blank cells, and reading them as treeless rather than unobserved changes buurt cover by a factor of three to five. No valued cell nationwide stores 0, and three further checks support the treeless reading: stored cover fades from 60% to 4% toward blanks, as crown edges do (a); 96% of blanks in residential buurten lie within 50 m of a tree cell (b); and published 2023 estimates for ten buurten sit near the treeless reading S/N, far from S/V (c).

## Benchmark: is this low for a place like this?

![Map of tree cover in the Netherlands with the 32 largest municipalities, and two ranked charts of cover where people live and residents below 10%](outputs/figures/fig08_national_context.png)

National tree cover follows the soils (a): highest on the sandy center, east and south, lowest in the western and northern polders. Among the 32 municipalities with at least 100,000 residents, Eindhoven sits mid-table both on cover where people live, 10.7% (b), and on the share of residents in buurten below 10% (c). None comes close to 30%.

![Two charts: national quantile bands of buurt cover against dwelling density, and each Eindhoven buurt against the median cover of its 250 peers](outputs/figures/fig10_peer_benchmark.png)

At any dwelling density, the band between the national 10th and 90th percentile spans more than ten percentage points (a), so similar fabric can carry very different canopy. 40 Eindhoven buurten have less cover than the median of their 250 peers, with Witte Dame and Bloemenplein farthest below (b). Peers show what similar urban fabric carries today.

## Scale: does the unit change the answer?

![Six maps of the same raster summarized on 100, 250, 500 and 1,000 m grids, buurten and wijken, in four cover classes](outputs/figures/fig13_scale_maps.png)

The same four classes on regular grids and on the two administrative units. As units grow, bare streets and wooded parks average into the middle classes: the share of the city below 10% shrinks from 53% on the 100 m grid to 27% for buurten and 6% for wijken, and the 30% class disappears for wijken. A statement such as "x% of the city is below 10%" needs its unit.

## Residents: who lives with little canopy?

![Bivariate map of Eindhoven buurten by thirds of tree cover and residents per hectare; dark gold marks low cover with high density](outputs/figures/fig18_bivariate_cover_density.png)

The dark gold buurten combine the lowest third of cover with the highest third of residential density: 23 buurten with 59,825 residents, mostly in the ring around the center. The fifth of residents with the least canopy lives at 4.2% cover, the fifth with the most at 17.2%. These are area-level associations, not statements about individual residents.

## Decisions: where first, how much, how sure?

![Two maps: composite priority score with equal weights, and the share of random weightings that put each buurt in the top ten](outputs/figures/fig21_priority_maps.png)

With equal weights on five criteria (shortfall to 30%, gap to the peer median, residents per hectare, residents aged 0-14 or 65+, multi-family housing), the center and inner ring lead (a). Under 20,000 random weightings, only Witte Dame stays in the top ten at least 90% of the time; 18 buurten are contested and 69 never reach the top ten (b).

![Three bar charts comparing six canopy targets: crown area required, residents left below 10%, and the Gini coefficient afterwards](outputs/figures/fig23_scenarios.png)

The targets differ by an order of magnitude. A 10% floor needs 60 ha (6% more than today) and leaves no resident below 10%. Catching up with the peer median needs a similar 51 ha but leaves 31% of residents below 10%, because the peers of the densest buurten are sparsely covered too. A uniform 30% needs 1,001 ha.

![Three line charts of four allocation rules as the budget grows: residents below 10%, resident-weighted cover, and Gini coefficient](outputs/figures/fig25_allocation_frontier.png)

Spent worst-first, 60 ha clears the lowest class; proportional allocation needs 280 ha and densest-first 924 ha. Densest-first raises cover where people live fastest (b) but increases inequality before reducing it (c). Hectares are requirements with a 30% cap per buurt, not plantable space.

## Robustness

![Three charts: buurten below 10% under four blank-cell readings, rank stability under nine map-error settings, and cover intervals of the 48 lowest-cover buurten](outputs/figures/fig26_uncertainty.png)

Assigning 5% hidden cover to blank cells lowers the buurten below 10% from 40 to 21 (a). Under a ±30% error reaching 1 km, 11.7 of the 15 lowest-cover buurten stay in that list, Kendall's τ = 0.73 (b). Under a ±20% error reaching 250 m, 43 buurten change class in more than 5% of draws (c). Rankings at the low end can be acted on; counts near the 10% threshold are approximate.

