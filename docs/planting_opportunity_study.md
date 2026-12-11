# Planting-opportunity study: Witte Dame and Blixembosch-Oost

The citywide screening ends with two different extremes. Witte Dame has the lowest mapped canopy
cover of the 102 residential neighborhoods (2.2%). Blixembosch-Oost needs the most additional crown
area to reach 30% (35.7 ha). This study asks a practical question for those two places:
**where should a municipal planner look first for planting space, and why?**

The answer is a shortlist of ground for a field visit, reported as candidate ground in m².

![Comparison map of candidate ground in Witte Dame and Blixembosch-Oost](../outputs/figures/fig28_planting_opportunities.png)

## Answer

**Witte Dame: start at Lichtstraat, then question the register.** Public lawns offer 1,540 m² of
candidate ground in 7 patches. That equals 3% of the 5.1 ha of crown the neighborhood lacks for 30%.
Two lawns at Lichtstraat (657 and 394 m²) hold 68% of it and are the only patches wide enough for
large-crowned trees. Lawns cannot close the gap here. The larger question is what the register does
not say: 12,908 m² of the 22,842 m² of mapped public green has no vegetation type, and two polygons
near Lichtstraat and Lichtplein make up most of it. Everything else in the neighborhood is paved or
private, which this screening cannot see.

**Blixembosch-Oost: start at the lawns near George Orwelllaan.** Public lawns and verges offer
64,457 m² of candidate ground in 124 patches, 18% of the 35.7 ha it lacks. The first five patches
hold 22,415 m², and four of them lie in one green zone in the southwest; the largest is a lawn of
11,209 m². Two findings matter before any planting:

- A woodland parcel of 5.0 ha near Count Basiegracht is registered as laid out in 2018 and shows
  0.1% cover on the 2022 canopy map. If it is planted and growing, canopy is already on its way
  there, and its condition is worth checking before new sites are opened. In total 7.4 ha of
  registered woodland had less than 30% mapped cover in 2022.
- 64,287 m² of grass belongs to another owner, 63,741 m² of it to the municipal land department
  (Grond en Vastgoed). It was left out, because whether that land stays green is a planning
  decision and not a planting one.

## Data and dates

| Layer | Source | Date | Role |
|---|---|---|---|
| Tree cover, 10 m | RIVM / Atlas Natuurlijk Kapitaal, Bomen in Nederland | 2022, file of Dec 21, 2023 | Existing canopy |
| Neighborhood boundaries | CBS Wijk- en buurtkaart 2024 v2 | 2024 | Study areas |
| Openbaar groen | Gemeente Eindhoven open data, dataset `openbaar-groen0`; 60,321 polygons | Retrieved Nov 20, 2026; updated quarterly | Public green by vegetation type, owner, manager, slope |
| Bomen | Gemeente Eindhoven open data, dataset `bomen`; 127,887 trees | Retrieved Nov 20, 2026; updated weekly | Trees in the municipal register |

Both municipal layers carry the Public Domain Mark. A clipped copy in `data/extracts/` lets the
study rerun offline; its contents and checksums are described in [data/README.md](../data/README.md).

The dates do not match, and that matters. The canopy map shows 2022; the municipal layers show
the register on November 20, 2026. A tree planted after 2022 is in the inventory but not on the
canopy map: 37 of the 210 inventoried trees in Witte Dame and 159 of the 2,965 in
Blixembosch-Oost were planted from 2022 on. A tree felled since is the reverse. The screening
uses both layers to exclude ground, so either record keeps a spot off the list.

What the municipal layers contain shapes the result:

- Openbaar groen leaves out solitary trees. 37 inventoried trees in Witte Dame and 1,164 in
  Blixembosch-Oost stand outside any green polygon.
- Bomen holds trees in the municipal register, including some private ones. Trees in woodland
  are usually absent. It records species, plant year and a height class. It has no crown diameter.
- Paved public space is in neither layer. Planting there means removing pavement, which this study
  does not screen. In Witte Dame, where mapped public green is 12% of the area, that is the main
  limit of the result.

## Screening rules

| Step | Rule | Default |
|---|---|---|
| 1 | Keep grass and verges: main categories Gazon, Schraal gras and Schraal gras - Natuurlijk | n/a |
| 2 | Set aside grass with a reserved use or nature function: play and sports fields, kick-about areas, dog areas, pasture, arable land, allotments, hay and flower meadows, traffic-island heads, wet grassland, reed | n/a |
| 3 | Keep ground whose recorded owner is the municipal public-space department (BOR) | n/a |
| 4 | Merge touching polygons, so a lawn split into management units is one piece of ground | n/a |
| 5 | Remove ground near inventoried trees, including trees up to 25 m outside the boundary | 5 m |
| 6 | Remove 10 m cells with closed canopy, which catches trees the inventory does not hold | 50% cover or more |
| 7 | Remove strips | 4 m wide or less |
| 8 | Drop remnants | under 50 m² |

What is left is **candidate ground**. Shrub beds, hedges and woodland are mapped and not counted;
polygons without a type are mapped as such. The class of every category is set in
`opportunity.MAIN_CLASS` and `opportunity.RESERVED_PATTERN`, and
`outputs/tables/planting_green_classes.csv` lists the area and the 2022 cover of each.

### Visit order

- **Tier A**: room for large-crowned trees (largest inscribed circle of 5 m radius or more) in
  surroundings below the 30% benchmark (mean cover within 100 m).
- **Tier B**: one of the two. **Tier C**: neither.

Within a tier, larger patches come first. The first five per neighborhood are the shortlist. Each
patch carries a `why` field (area, surroundings and width in words), a `checks` field with cautions
visible in the register (slope, nature management, herb-rich grass, partial canopy, no tree
nearby), a place name and coordinates. Where the register has no street for a lawn, the place is
the nearest street recorded on a polygon within 100 m, written as "near ...".

The order is not sensitive to the rule. Ordering by area alone gives the same five patches in both
neighborhoods. Weighting area by how far the surroundings fall below 30% keeps four of five in Witte
Dame and three of five in Blixembosch-Oost.

## Shortlists

**Witte Dame** (7 patches, 1,540 m²)

| Visit | Place | Ground, m² | Inscribed radius, m | Cover within 100 m | Caution from the register |
|---|---|---|---|---|---|
| 1 | Lichtstraat | 657 | 7.2 | 3.5% | None |
| 2 | near Lichtstraat | 394 | 6.1 | 3.2% | None |
| 3 | near Lichtstraat | 175 | 4.9 | 3.7% | None |
| 4 | near Lichtstraat | 100 | 3.8 | 2.6% | None |
| 5 | street not recorded | 76 | 2.6 | 4.5% | None |

**Blixembosch-Oost** (124 patches, 64,457 m²)

| Visit | Place | Ground, m² | Inscribed radius, m | Cover within 100 m | Caution from the register |
|---|---|---|---|---|---|
| 1 | near George Orwelllaan | 11,209 | 27.7 | 10.1% | None |
| 2 | near George Orwelllaan | 4,398 | 13.1 | 6.8% | None |
| 3 | George Orwelllaan | 2,372 | 10.1 | 18.5% | Managed as nature; low-nutrient grass |
| 4 | near George Orwelllaan | 2,226 | 15.6 | 21.8% | Managed as nature; low-nutrient grass |
| 5 | near Aanschot | 2,211 | 9.6 | 8.9% | Herb-rich grass |

All patches with coordinates are in `outputs/tables/planting_candidates.csv`; totals by street are
in `planting_streets.csv`. In Blixembosch-Oost 28,641 m² of the candidate ground (44%) carries at
least one caution.

## How much the rules matter

`outputs/tables/planting_sensitivity.csv` moves one rule at a time.

| Rule | Low and high value | Witte Dame, m² | Blixembosch-Oost, m² |
|---|---|---|---|
| Default | n/a | 1,540 | 64,457 |
| Tree clearance | 3 m and 8 m | 1,837 and 1,319 | 74,295 and 48,881 |
| Closed-canopy threshold | 30% and 70% | 1,522 and 1,540 | 58,951 and 67,694 |
| Minimum width | 3 m and 6 m | 1,624 and 1,370 | 66,716 and 57,527 |
| Minimum patch | 25 m² and 100 m² | 1,618 and 1,226 | 65,831 and 62,032 |

Tree clearance moves the total most. The inventory has no crown diameter, so the 5 m is an
assumption. Measured crown spread would replace it.

## What to check on site

A desk screening cannot see any of the following, and each can remove a patch from the list.

| Topic | Question |
|---|---|
| Use | Is it a play, sports, event or dog-walking lawn, a terrace edge, or a route people cut across? |
| Below ground | Cables, pipes, sewers and district heating (KLIC request), foundations and parking decks |
| Water | Does the lawn store or infiltrate rainwater (wadi, swale)? Seasonal wetness, compaction |
| Rooting space | Soil depth and quality, rootable volume, need to open nearby pavement |
| Slope and clearances | Embankments, facades and windows, street lights, signs, overhead lines, fire-service access, sight lines |
| Existing trees | Trees planted or removed since the inventory date, private trees at the edge, real crown spread |
| Ownership | Is the mapped owner and manager current? Leases or building plans |
| Ecology and design | Herb-rich or nature-managed grass, protected species, heritage setting, design intent |
| Register gaps | What are the polygons without a type, and is the young woodland established? |

The candidate layer in the QGIS project has two fields for this, `field_status` (not visited,
suitable, partly suitable, unsuitable) and `field_notes`.

## Why the result is ground area and not crown area

Candidate ground says where a visit is worthwhile. Turning it into future crown area needs evidence
this study does not have:

1. **Plantable share.** The fraction of each patch that survives the site checks.
2. **Design.** Number of trees and spacing, which follow from the use of the space as much as from
   its size.
3. **Species and mature crown size** under local street and soil conditions, not nursery figures.
4. **Rooting volume.** Crown size at maturity depends on the soil a tree can reach.
5. **Growth and survival over time.** Crown diameter at 10, 20 and 40 years and establishment
   losses. Eindhoven's inventory could supply this if crown diameter were measured and removals
   kept across inventory dates; today it holds plant year and a height class only.
6. **Overlap.** Crowns overlap each other and existing canopy, so added crown area is less than the
   sum of single crowns. Crowns also reach over pavement and roofs, so it can exceed the patch.
7. **A measurement that can see it.** A 10 m map does not resolve young trees: the woodland laid
   out in 2018 shows 0.1% in 2022. Tracking results needs repeat canopy data at about 1 m (lidar or
   aerial imagery) taken the same way each time.

Until then, the comparison the data support is one of scale: candidate ground next to the crown
area each neighborhood lacks. It shows that public lawns and verges cover a small part of the need
in Witte Dame and under a fifth in Blixembosch-Oost. The rest would have to come from streets,
squares, roofs and private land.

## Limits

- Two neighborhoods, chosen as the extremes of the screening. The numbers do not generalize.
- The screening sees public green only. It finds no opportunities in paved space, on roofs or on
  private land.
- Place names come from the register's street field and are missing for many lawns.
- No site visit was made. Every patch is a candidate until someone has stood on it.

