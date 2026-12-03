"""Fetch Hamilton County, NY parcels, reconcile owners, and save a chart + map.

    pip install parcel-lineage[viz]
    python examples/ny_timberland_plot.py
"""

from __future__ import annotations

from pathlib import Path

from parcel_lineage.entity_resolution import cluster_owners
from parcel_lineage.loaders import (
    NY_COUNTIES_QUERY,
    NY_TAX_PARCELS,
    fetch_geojson,
    fetch_parcels_gdf,
)
from parcel_lineage.viz import plot_owner_map, plot_top_owners

# Curated corporate-family aliases for known Adirondack timberland owners.
ADIRONDACK_ALIASES = {"LYME": "Lyme Timber", "LAT": "Lyme Timber"}

# Map note; shown when the layout gives it a place (description_box). Figures are
# from the 2025 roll: parcels over 25 acres.
DESCRIPTION = (
    "Unmerged, Lyme Timber's largest owner name ranks third at 20,819 acres. With "
    "its 7 spellings merged, it ranks first at 50,970. These six owners hold over "
    "half the private acreage mapped; New York State owns 72% of all mapped acreage."
)

# Element layout: 1260 x 1208 px at dpi=252, with equal 69 px margins around the
# ink. The map is turned 7 degrees clockwise so the county's long edges run square
# to the page.
LAYOUT = {
    "figsize": (5.0, 1208 / 252),
    "title_xy": (0.1008, 0.95249),
    "map_box": (0.00765, 0.05693, 0.85, 0.89674),
    "rotation": -7,
    "legend_xy": (0.53732, 0.81923),
    "description_box": (0.54099, 0.5488, 0.4071),
    "scale_bar": (0.20102, 0.11469),
    "north_arrow": (0.16332, 0.10515),
    "locator_box": (0.6298, 0.15089, 0.2032, 0.16555),
    "footer_xy": (0.09959, 0.06127),
    "scales": {"map": 0.76, "legend": 0.87, "locator": 0.88},
}


def owner_map_figure(gdf, counties, **layout):
    """Map the six largest private owners over the county's other parcels.

    Saved at dpi=252 this is a 1260 x 1208 px PNG, sized to be shown 480 px wide.
    ``layout`` overrides any of the ``LAYOUT`` settings (``legend_xy=...`` and so
    on; see :func:`parcel_lineage.viz.plot_owner_map`).
    """
    private = gdf[gdf["canonical"] != "State Of New York"]
    top = private.groupby("canonical")["acres"].sum().sort_values(ascending=False)
    return plot_owner_map(
        gdf,
        list(top.head(6).index),
        title="Largest private landowners",
        subtitle="Hamilton County, New York, after owner-name reconciliation",
        description=DESCRIPTION,
        context_label="Other parcels, mostly state land",
        locator=counties,
        locator_focus=counties[counties["NAME"] == "Hamilton"],
        locator_label="New York",
        author="Al Hotimski",
        sources=[
            "Data: NYS ITS GIS Program, 2025 tax parcels over 25 acres",
            "Made with parcel-lineage",
        ],
        **{**LAYOUT, **layout},
    )


def main() -> None:
    gdf = fetch_parcels_gdf(NY_TAX_PARCELS, where="COUNTY_NAME='Hamilton' AND ACRES>25")
    gdf = gdf[gdf.geometry.notna()].dropna(subset=["owner", "acres"])
    gdf = gdf[gdf["owner"].str.strip() != ""]
    gdf["canonical"] = cluster_owners(gdf["owner"], aliases=ADIRONDACK_ALIASES).to_numpy()

    out = Path("docs")
    out.mkdir(exist_ok=True)

    bars = plot_top_owners(
        gdf,
        exclude=("State Of New York",),
        title="Largest private landowners, Hamilton County, NY (Adirondacks)",
    )
    bars.savefig(out / "hamilton_landowners.png", dpi=140)

    counties = fetch_geojson(NY_COUNTIES_QUERY, out_fields="NAME")
    owner_map_figure(gdf, counties).savefig(out / "hamilton_owner_map.png", dpi=252)
    print(f"Wrote {out}/hamilton_landowners.png and {out}/hamilton_owner_map.png")


if __name__ == "__main__":
    main()
