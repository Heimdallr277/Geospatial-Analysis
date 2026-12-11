# Editing the Eindhoven maps in QGIS

Clone or download the whole repository and open `Canopy_Pathways_Eindhoven.qgz` in its root. The project is saved from QGIS 3.34 (long-term release) in Amersfoort / RD New (EPSG:28992) and opens in later 3.x versions.

## Choose a map

In the Layers panel, use **Manage Map Themes** (the eye icon). Three themes draw from the same 116 neighborhood polygons; the fourth shows the planting-opportunity study. The 14 neighborhoods with fewer than 100 residents appear in gray.

| Theme | Field on the neighborhood layer | Meaning |
| --- | --- | --- |
| Mapped canopy cover | `cover_pct` | Share of the neighborhood under mapped crowns in 2022. |
| Crown area needed for 30% | `ha_30` | Hectares of additional crown area needed to reach 30% cover. Where it could be planted needs separate evidence. |
| Frequency in the top ten | `smaa_p_top10` | Share of 20,000 sets of criterion weights that put a neighborhood in the top ten, on a 0-1 scale. |
| Planting opportunities | Study layers over the 10 m canopy raster | Candidate ground to inspect in Witte Dame and Blixembosch-Oost, with public green and inventoried trees. |

Expand **Raster cover and low-canopy areas** to inspect the original 10 m raster, the focal and grid summaries, the structure classes or the low-canopy polygons. The focal GeoTIFFs store hundredths of a percentage point: a raw value of 1250 is 12.5% cover. The QGIS color ramps show percentages. The source raster keeps its original NoData mask; the analysis treats those cells as zero canopy on the strength of the four checks described in [data/README.md](../data/README.md).

## Work with the planting-opportunity study

The group **Planting-opportunity study** holds four editable layers from `outputs/layers/planting_opportunities.gpkg`. The method and its limits are in [planting_opportunity_study.md](planting_opportunity_study.md).

| Layer | Contents |
| --- | --- |
| Candidate ground to inspect | 131 patches with area in m², visit order, place, the reason for listing (`why`), cautions from the register (`checks`) and coordinates. The first five per neighborhood are drawn darker and numbered. |
| Inventoried trees (Bomen) | Species, plant year, height class and status of the trees in and around both neighborhoods. |
| Public green (Openbaar groen) | Register polygons by screening class, with their mapped tree cover in 2022. Woodland under 30% mapped cover is hatched. |
| Study neighborhoods | Outlines of Witte Dame and Blixembosch-Oost. |

- **Record a site visit.** Toggle editing on **Candidate ground to inspect**, set **Field status** (not visited, suitable, partly suitable, unsuitable) and write **Field notes**. Redraw a patch with the vertex tool if the plantable part is smaller. Rerunning `scripts/04_planting_opportunities.py` overwrites this GeoPackage, so export the layer first to keep your notes.
- **Compare the two neighborhoods on one page.** Open **Project > Layouts > Planting opportunities compared**. Each map frame follows the **Planting opportunities** theme at its own scale.

## Revise a map or data layer

- **Change colors, labels or class breaks.** Open the properties of **Neighborhood results (buurten)**, choose **Symbology** or **Labels**, and save the project. **Project > Save As** creates a separate map design that still points to the same data files.
- **Edit the page for export.** Open **Project > Layouts > Eindhoven tree canopy**. The title, legend, map and scale bar are native QGIS items. The layout follows the **Mapped canopy cover** theme.
- **Try an attribute or geometry change.** Right-click the neighborhood layer and choose **Export > Save Features As** to create a working GeoPackage. 
