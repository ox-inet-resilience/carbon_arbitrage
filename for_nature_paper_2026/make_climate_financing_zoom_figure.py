"""Regional zoom-in version of panel b of make_climate_financing_map_figure.py.

Panel b of that grid is the requisite climate financing discounted at
2.8% (WACC) and summed to 2050. On one world map the number is dominated by a
handful of countries -- China above all -- so a colour scale stretched from the
global minimum to the global maximum puts almost every other country in the
first bin, and the differences *inside* a region are invisible.

This figure keeps that same panel as the overview at the top, marks six boxes
on it, and redraws each box below at its own zoom AND on its own colour scale,
recomputed from the countries of that region alone. The regions are exactly the
ones of byRegionMap, read through load_groupings() of
plot_climate_financing_barchart.py, so they cannot drift from the bar chart.

Rescaling to the region is not enough on its own, because the distribution
inside a region is long-tailed too, so the insets also bin by rank instead of
by even steps: seven bins of equal country count, or one bin per country where
a region has no more countries than bins. Between them the two changes are what
make the within-region spread visible.

Because every inset carries its own scale, the same shade means a different
number in each of them; that is the point of the figure, and it is why each
inset gets its own colour family and its own legend rather than sharing the
overview's. Countries that fall inside a box but not inside the region are
drawn as grey context, as are the ones the dataset does not cover.

Layout follows world_zoom.png: overview on top with lettered boxes, the zooms
in a grid underneath.

Usage:
    python for_nature_paper_2026/make_climate_financing_zoom_figure.py
"""

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap, hsv_to_rgb, rgb_to_hsv
from matplotlib.patches import Polygon as MplPolygon

sys.path.insert(0, str(Path(__file__).resolve().parent))

from make_climate_financing_map_figure import (  # noqa: E402
    ABSOLUTE_UNIT,
    BORDER_COLOR,
    BORDER_WIDTH,
    COAL_REPLACEMENT,
    LEARNING_CURVE,
    LIFETIME,
    NO_DATA_COLOR,
    N_BINS,
    N_THRESHOLDS,
    calculate_cost_dict,
    decode_topology,
    load_js_object,
    make_key,
    project,
    unwrap_ring,
)
from plot_climate_financing_barchart import BY_REGION_MAP  # noqa: E402

REPO = Path(__file__).resolve().parent.parent

DATA_JSON = REPO / "public" / "website_sensitivity_climate_financing_coal_export_over_battery.json"
TOPO_JSON = REPO / "public" / "countries-110m.json"
GDP_JS = REPO / "js" / "all_countries_gdp_marketcap_2020_data.js"
ISO_JS = REPO / "js" / "iso-3166-data.js"

OUTPUT = REPO / "plots" / "climate_financing_map_zoom.png"

# The scenario of panel b of the grid figure: row 0 of ROWS, column 1 of
# COLUMNS, on the figure that includes energy storage (the website default).
DISCOUNT_RATE = "2.8% (WACC)"
YEAR_END = 2050
ENERGY_STORAGE = "Short-term + long-term storage"

OVERVIEW_CMAP = "Oranges"  # the colour family COLUMNS gives the 2050 column

# Pastel theme. The palette is not a list of shades: every swatch is derived
# from the same ColorBrewer families the grid figure names, by sampling each
# ramp and then pulling the sample toward a pastel in HSV -- hue untouched,
# saturation rescaled to a common ceiling, darkness compressed toward white.
# Three constants therefore set the whole figure, and a family can be swapped
# for another without re-picking a single colour by hand.
PASTEL_RANGE = (0.10, 0.78)  # portion of each ramp to sample; 0 is its white end
PASTEL_SATURATION = 0.52  # saturation of the strongest swatch of any family
PASTEL_DARKNESS = 0.45  # how much of a colour's distance from white survives

# One entry per region of byRegionMap. The boxes are set by hand rather than
# taken from the bounding box of the member countries: several regions carry a
# far-flung dependency (French Southern Territories in Africa, South Georgia in
# Latin America, all of Siberia in Europe, since byRegionMap puts Russia there)
# that would blow the box up to the point where the zoom no longer zooms. The
# order is by shape rather than by geography: the three panels of a row share
# one height, so grouping the wide boxes together and the tall ones together is
# what keeps the grid from opening up gaps.
REGION_PANELS = [
    ("North America", (-170, -52, 23, 72), "Purples"),
    ("Asia", (24, 148, -11, 56), "Blues"),
    ("Europe", (-26, 62, 34, 71), "Greens"),
    ("Latin America & the Carribean", (-118, -33, -56, 33), "Greens"),
    ("Africa", (-19, 52, -36, 38), "YlOrBr"),
    ("Australia & New Zealand", (110, 180, -48, -8), "Reds"),
]

N_INSET_COLS = 3

CONTEXT_COLOR = "#e4e4e4"  # land inside a box but outside the region
BOX_COLOR = "#111111"
TEXT = "#1a1a1a"


# ----------------------------------------------------------------- colours


def pastel_cmap(name, n_bins):
    """Discrete swatches of a matplotlib ramp, softened to a pastel.

    The grid figure's discrete_cmap samples the whole ramp, so its upper bins
    run to a saturated near-black that reads as heavy beside the grey context
    land these insets are full of. Here the same sample is pushed toward a
    pastel in HSV: the hue of each family is left alone, the saturations are
    rescaled together so the strongest swatch of every family lands on the same
    ceiling, and the remaining darkness is compressed toward white. Rescaling
    rather than clipping is what keeps a ramp a ramp -- the relative spacing
    inside a family survives, so the bins stay as far apart as they were.
    """
    base = plt.get_cmap(name)
    if n_bins < 2:
        positions = np.array([sum(PASTEL_RANGE) / 2])
    else:
        positions = np.linspace(*PASTEL_RANGE, n_bins)
    hsv = rgb_to_hsv(np.array([base(p)[:3] for p in positions]))
    peak = hsv[:, 1].max()
    if peak > 0:
        hsv[:, 1] *= PASTEL_SATURATION / peak
    hsv[:, 2] = 1 - (1 - hsv[:, 2]) * PASTEL_DARKNESS
    return ListedColormap(hsv_to_rgb(hsv))


# ----------------------------------------------------------------- geometry


def regional_project(lonlat, lat_mid):
    """Equirectangular with the standard parallel at the middle of the box.

    Robinson is built for a whole hemisphere and shears badly once a panel
    covers a few tens of degrees; scaling longitude by cos(lat_mid) keeps the
    shapes of one region close to true at the cost of being right only there.
    """
    lonlat = np.asarray(lonlat)
    return np.column_stack(
        [lonlat[:, 0] * np.cos(np.radians(lat_mid)), lonlat[:, 1]]
    )


def box_ring(bbox, n=100):
    """The outline of a lon/lat box, densified so a projection can bend it."""
    lon0, lon1, lat0, lat1 = bbox
    lons = np.linspace(lon0, lon1, n)
    lats = np.linspace(lat0, lat1, n)
    return np.concatenate(
        [
            np.column_stack([lons, np.full(n, lat0)]),
            np.column_stack([np.full(n, lon1), lats]),
            np.column_stack([lons[::-1], np.full(n, lat1)]),
            np.column_stack([np.full(n, lon0), lats[::-1]]),
        ]
    )


def box_aspect(bbox):
    """Width / height of a box once regional_project() has been applied."""
    lon0, lon1, lat0, lat1 = bbox
    lat_mid = (lat0 + lat1) / 2
    return (lon1 - lon0) * np.cos(np.radians(lat_mid)) / (lat1 - lat0)


def intersects(ring, bbox):
    lon0, lon1, lat0, lat1 = bbox
    return not (
        ring[:, 0].max() < lon0
        or ring[:, 0].min() > lon1
        or ring[:, 1].max() < lat0
        or ring[:, 1].min() > lat1
    )


# ------------------------------------------------------------------- scales
# Rescaling a colour ramp to one region is only half of what it takes to see
# inside it: within a region the distribution is still long-tailed (South Africa
# is most of Africa, Brazil most of Latin America), so an evenly spaced ramp
# leaves everything but the leader in the first bin, exactly the failure the
# figure is meant to fix. The insets therefore bin by rank, which spreads the
# countries of a region over the whole ramp by construction. The overview keeps
# the even spacing of the grid figure, since it is panel b unchanged.
BIN_MODE_OVERVIEW = "linear"
BIN_MODE_REGION = "quantile"


def linear_scale(values, cmap_name):
    """Seven evenly spaced bins over [min, max], as in the grid figure."""
    low, high = min(values), max(values)
    if high <= low:
        high = low + 1.0
    thresholds = np.linspace(low, high, N_THRESHOLDS)
    step = thresholds[1] - thresholds[0]
    # BoundaryNorm needs one more edge than colours; the two outer edges stand
    # in for the open-ended bins of the website's threshold scale.
    edges = np.concatenate([[thresholds[0] - step], thresholds, [thresholds[-1] + step]])
    cmap = pastel_cmap(cmap_name, N_BINS)
    return cmap, BoundaryNorm(edges, cmap.N, clip=True), thresholds


def quantile_scale(values, cmap_name):
    """Bins of equal country count, or one bin per country in a small region.

    A region with no more countries than there are bins (North America has
    three in the dataset, Australia & New Zealand two) gets a colour each, which
    is the same idea taken to its limit and avoids a legend whose bins are all
    one country wide anyway.
    """
    unique = np.unique(values)
    if len(unique) <= N_BINS:
        midpoints = (unique[:-1] + unique[1:]) / 2
        span = max(unique[-1] - unique[0], 1e-12)
        edges = np.concatenate(
            [[unique[0] - span * 0.05], midpoints, [unique[-1] + span * 0.05]]
        )
        # The bins are one value wide, so label them with the values, not with
        # the midpoints that separate them.
        labels = unique
    else:
        # Ties can collapse two breaks onto each other, which BoundaryNorm
        # rejects; dropping the duplicate merges the two bins.
        labels = np.unique(np.quantile(values, np.linspace(0, 1, N_BINS + 1)))
        span = max(labels[-1] - labels[0], 1e-12)
        # Nudge the outer edges so the extreme countries land inside a bin.
        edges = np.concatenate(
            [[labels[0] - span * 1e-6], labels[1:-1], [labels[-1] + span * 1e-6]]
        )
    cmap = pastel_cmap(cmap_name, len(edges) - 1)
    return cmap, BoundaryNorm(edges, cmap.N, clip=True), labels


def make_scale(values, cmap_name, mode):
    values = [v for v in values if np.isfinite(v)]
    if not values:
        values = [0.0, 1.0]
    if mode == "linear" or len(values) < 2:
        return linear_scale(values, cmap_name)
    return quantile_scale(np.asarray(values, dtype=float), cmap_name)


# ---------------------------------------------------------------- rendering


def add_shapes(ax, shapes, iso_number_to_alpha2, color_of, projector, bbox=None):
    patches, colors = [], []
    for numeric_id, rings in shapes.items():
        if numeric_id == "010":  # Antarctica, as in the grid figure
            continue
        color = color_of(iso_number_to_alpha2.get(numeric_id))
        for ring in rings:
            for piece in unwrap_ring(ring):
                if bbox is not None and not intersects(piece, bbox):
                    continue
                patches.append(MplPolygon(projector(piece), closed=True))
                colors.append(color)
    collection = PatchCollection(
        patches, facecolor=colors, edgecolor=BORDER_COLOR, linewidth=BORDER_WIDTH
    )
    ax.add_collection(collection)
    collection.set_clip_path(ax.patch)


def draw_overview(ax, shapes, iso_number_to_alpha2, cost_dict, cmap, norm):
    def color_of(alpha2):
        value = cost_dict.get(alpha2, float("nan")) if alpha2 else float("nan")
        return NO_DATA_COLOR if not np.isfinite(value) else cmap(norm(value))

    add_shapes(
        ax, shapes, iso_number_to_alpha2, color_of, lambda r: project(r, "robinson")
    )
    ax.set_aspect("equal")
    ax.set_xlim(-2.8, 2.8)
    ax.set_ylim(-1.02, 1.36)
    ax.set_axis_off()

    for letter, (_, bbox, _) in zip(panel_letters(), REGION_PANELS):
        lon0, lon1, lat0, lat1 = bbox
        ax.add_patch(
            MplPolygon(
                project(box_ring(bbox), "robinson"),
                closed=True,
                facecolor="none",
                edgecolor=BOX_COLOR,
                linewidth=1.1,
                zorder=5,
            )
        )
        # Inside the north-west corner of the box, as in world_zoom.png. The
        # boxes overlap each other, so the letter needs the white patch to stay
        # readable where it lands on a neighbour's edge.
        corner = project([[lon0, lat1]], "robinson")[0]
        ax.text(
            corner[0] + 0.02, corner[1] - 0.02, letter,
            ha="left", va="top", fontsize=13, fontweight="bold",
            color=BOX_COLOR, zorder=6,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.8),
        )


def draw_region(
    ax, shapes, iso_number_to_alpha2, cost_dict, members, bbox, cmap, norm, letter
):
    lon0, lon1, lat0, lat1 = bbox
    lat_mid = (lat0 + lat1) / 2

    def color_of(alpha2):
        if alpha2 not in members:
            return CONTEXT_COLOR
        value = cost_dict.get(alpha2, float("nan"))
        return NO_DATA_COLOR if not np.isfinite(value) else cmap(norm(value))

    add_shapes(
        ax,
        shapes,
        iso_number_to_alpha2,
        color_of,
        lambda r: regional_project(r, lat_mid),
        bbox=bbox,
    )
    corners = regional_project([[lon0, lat0], [lon1, lat1]], lat_mid)
    ax.set_aspect("equal")
    ax.set_xlim(corners[0, 0], corners[1, 0])
    ax.set_ylim(corners[0, 1], corners[1, 1])
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color(BOX_COLOR)
        spine.set_linewidth(1.3)

    ax.text(
        0.02, 0.97, letter,
        transform=ax.transAxes, ha="left", va="top",
        fontsize=13, fontweight="bold", color=BOX_COLOR, zorder=6,
        bbox=dict(facecolor="white", edgecolor="none", pad=1.5, alpha=0.85),
    )


# The costs are computed in billion dollars. The overview reads better in
# trillions, where its scale is even and its two labels are the extremes; the
# rank-based breaks of a zoom run over three orders of magnitude within one
# region, so those stay in billions, where the small breaks are still numbers.
TRILLIONS = (1e3, "trn USD")
BILLIONS = (1.0, "bn USD")
PERCENT = (1.0, "% of GDP")


def format_value(value, divisor):
    scaled = value / divisor
    if scaled == 0:
        return "0"
    digits = 0 if abs(scaled) >= 10 else (1 if abs(scaled) >= 1 else 2)
    return f"{scaled:,.{digits}f}"


def draw_legend(ax, cmap, values, caption, label_all, unit):
    """Row of discrete swatches, as in the grid figure.

    With label_all the bins are not evenly spaced, so every break has to be
    written out; without it, the ends of the range are enough. `values` is
    either the cmap.N + 1 bin edges or, where a bin holds a single country,
    the cmap.N values themselves.
    """
    ax.set_axis_off()
    width = 1.0 / cmap.N
    for i in range(cmap.N):
        ax.add_patch(
            plt.Rectangle(
                (i * width, 0.55), width, 0.33,
                transform=ax.transAxes, facecolor=cmap(i),
                edgecolor="white", linewidth=0.6, clip_on=False,
            )
        )
    divisor, unit_text = unit
    if label_all:
        # One label per break, or per swatch where the swatches are the values.
        per_edge = len(values) == cmap.N + 1
        for i, value in enumerate(values):
            ax.text(
                i * width if per_edge else (i + 0.5) * width, 0.40,
                format_value(value, divisor),
                transform=ax.transAxes, ha="center", va="top",
                fontsize=6.5, color=TEXT,
            )
    else:
        for x, value, ha in ((-0.03, values[0], "right"), (1.03, values[-1], "left")):
            ax.text(
                x, 0.72, format_value(value, divisor),
                transform=ax.transAxes, ha=ha, va="center", fontsize=8, color=TEXT,
            )
    ax.text(
        0.5, -0.12, f"{caption} ({unit_text})",
        transform=ax.transAxes, ha="center", va="top", fontsize=9.5, color=TEXT,
    )


def panel_letters():
    return iter("abcdefghijkl")


# --------------------------------------------------------------------- main


def main():
    with open(DATA_JSON) as f:
        data = json.load(f)
    with open(TOPO_JSON) as f:
        topo = json.load(f)

    shapes = decode_topology(topo, "countries")
    iso3166 = load_js_object(ISO_JS, "export const iso3166 =")
    iso_number_to_alpha2 = {el["country-code"]: el["alpha-2"] for el in iso3166}
    gdp = load_js_object(GDP_JS, "export const gdpMarketcap2020 =")

    key = make_key(LEARNING_CURVE, LIFETIME, COAL_REPLACEMENT, ENERGY_STORAGE)
    cost_dict = calculate_cost_dict(
        data, key, DISCOUNT_RATE, YEAR_END, ABSOLUTE_UNIT, gdp
    )

    overview_scale = make_scale(cost_dict.values(), OVERVIEW_CMAP, BIN_MODE_OVERVIEW)
    region_scales = [
        make_scale(
            [cost_dict[c] for c in BY_REGION_MAP[region] if c in cost_dict],
            cmap_name,
            BIN_MODE_REGION,
        )
        for region, _, cmap_name in REGION_PANELS
    ]

    # Each panel is drawn with equal aspect, so a row of three is only as tight
    # as its tallest member; the panels are ordered so that a row's aspects are
    # close, and the row heights are derived from them rather than guessed.
    aspects = [box_aspect(bbox) for _, bbox, _ in REGION_PANELS]
    rows = [
        aspects[i : i + N_INSET_COLS] for i in range(0, len(aspects), N_INSET_COLS)
    ]
    # The overview spans every column, so its own aspect fixes its height.
    overview_ratio = N_INSET_COLS / (5.6 / 2.38)
    ratios = [overview_ratio] + [1 / min(row) for row in rows]

    cell_width = 4.15  # inches
    heights = [cell_width * r for r in ratios]
    gap = 0.85  # inches between rows, which is where the legends go
    margin = 0.3
    fig_height = sum(heights) + gap * (len(heights) - 1) + 2 * margin
    fig = plt.figure(figsize=(cell_width * N_INSET_COLS / 0.96, fig_height))
    grid = fig.add_gridspec(
        len(ratios),
        N_INSET_COLS,
        height_ratios=ratios,
        hspace=gap / (sum(heights) / len(heights)),
        wspace=0.06,
        left=0.02,
        right=0.98,
        top=1 - margin / fig_height,
        bottom=margin / fig_height,
    )

    ax_overview = fig.add_subplot(grid[0, :])
    draw_overview(
        ax_overview, shapes, iso_number_to_alpha2, cost_dict,
        overview_scale[0], overview_scale[1],
    )
    overview_unit = TRILLIONS if ABSOLUTE_UNIT else PERCENT
    low = format_value(overview_scale[2][0], overview_unit[0])
    high = format_value(overview_scale[2][-1], overview_unit[0])

    letters = panel_letters()
    axes = []
    for index, ((region, bbox, _), scale) in enumerate(
        zip(REGION_PANELS, region_scales)
    ):
        row, col = divmod(index, N_INSET_COLS)
        cmap, norm, _ = scale
        ax = fig.add_subplot(grid[1 + row, col])
        ax.set_anchor("N")  # so the legend below sits close to a short panel
        draw_region(
            ax, shapes, iso_number_to_alpha2, cost_dict, BY_REGION_MAP[region],
            bbox, cmap, norm, next(letters),
        )
        axes.append(ax)

    # The equal aspect shrinks a panel inside its cell, so where its legend goes
    # is only known once the layout has been resolved.
    fig.canvas.draw()
    legend_height = 0.3 / fig_height
    for ax, (region, _, _), (cmap, _, values) in zip(
        axes, REGION_PANELS, region_scales
    ):
        box = ax.get_position()
        ax_legend = fig.add_axes(
            [
                box.x0 + box.width * 0.16,
                box.y0 - 1.25 * legend_height,
                box.width * 0.68,
                legend_height,
            ]
        )
        draw_legend(
            ax_legend, cmap, values, region, label_all=True,
            unit=BILLIONS if ABSOLUTE_UNIT else PERCENT,
        )

    fig.savefig(OUTPUT, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
