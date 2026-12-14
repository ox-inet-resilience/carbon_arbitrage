"""Replicates the climate financing bar chart of js/climate_financing.js,
split into 2 panels (by level of development, by region) in the style of
the Nature-figure reference: horizontal stacked bars, one sequential hue
ramp per panel, totals direct-labelled at the end of each bar.

A second row adds the annual (non-discounted) time series of
js/climate_financing_yearly.js, one line per group, with the same column
split as the bar charts.

A third row ports make_climate_financing_SCATTER_plot() of
../great_carbon_arbitrage/analysis_main.py: one point per country, its climate
financing against its GDP, split into the same two columns. Its y axis is the
same present value as row one, just left per country instead of summed over a
group, so the whole figure stays on one scenario and one set of numbers.

A fourth row, in the left column only, ports the left subplot of
make_yearly_climate_financing_plot_SENSITIVITY_ANALYSIS() of the same file:
the world annual (non-discounted) series of row two, redrawn once per
alternative assumption. Four of the five variants are read straight out of the
sensitivity JSON the website already ships, which bounds them to the two
dimensions that JSON varies (renewable lifetime and the learning curve). The
fifth, the "LCOE proxy", costs the avoided coal generation at a levelised cost
of electricity instead of costing the renewable build-out; the website ships no
such variant, so it is read from a JSON that
dump_lcoe_proxy_climate_financing.py dumps out of analysis_main. Only the
"lifetime by level of development" line of the original is left out.

Beside it, in the right column, is the right subplot of do_cf_battery_yearly()
of ../carbon_arbitrage_code/analysis_main.py: the same world annual series,
redrawn once per energy-storage assumption. The original sweeps every
short/long/opportunity-cost combination; the website's sensitivity JSON only
carries the three storage settings its dropdown offers, so the panel is
restricted to those, and the opportunity-cost variants of the original have no
counterpart here.

Every panel includes the compensation and the retraining of the coal workers in
the opportunity cost, which neither the sensitivity JSON nor the LCOE proxy
carries: worker_costs.py adds them as the data is loaded, the same amounts to
every variant. So the costs are somewhat above those the website shows.

The country groupings and the GDP series are read by evaluating the js/
modules with node, so they cannot drift from the website.

The country labels of panel f are placed by hand, one at a time; panel e names
no country as it stands, but if it is ever asked to, adjustText lays its labels
out instead.

Requires node on PATH, and adjustText.

Usage:
    python for_nature_paper_2026/plot_climate_financing_barchart.py
"""

import json
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.transforms import Bbox

from worker_costs import load_sensitivity_yearly_costs, load_yearly_costs

# This script lives one directory down, so every path below stays anchored to
# the repository root and the script runs from any working directory.
REPO = Path(__file__).resolve().parent.parent
DATA_PATH = REPO / "js" / "website_sensitivity_climate_financing.json"
COAL_EXPORT_DATA_PATH = (
    REPO / "public" / "website_sensitivity_climate_financing_coal_export_over_battery.json"
)
GROUPING_PATH = REPO / "js" / "countries_grouping.js"
GDP_MARKETCAP_PATH = REPO / "js" / "all_countries_gdp_marketcap_2020_data.js"
# The same ISO 3166 table that alpha2_to_full_name is built from in
# ../great_carbon_arbitrage/analysis_country_specific.py, which is what names
# the annotated countries of the scatter row.
ISO_3166_PATH = REPO / "js" / "iso-3166-data.js"
# The one input the website does not carry, written by
# dump_lcoe_proxy_climate_financing.py (one line of the last row).
LCOE_PROXY_PATH = REPO / "data" / "climate_financing_yearly_lcoe_proxy.json"

# ---------------------------------------------------------------- constants
# Mirrors js/common.js
NGFS_PEG_YEAR = 2023
DATA_START_YEAR = 2022

DISCOUNT_RATE_MAP = {
    "0%": 0.0,
    "2.8% (WACC)": 0.02795381840850683,
    "3.6% (WACC, average risk-premium 100 years)": 0.036227985389412014,
    "5%": 0.05,
    "8%": 0.08,
}

# Unlike js/climate_financing.js, whose first period ends in 2030.
YEAR_START_ENDS = [(NGFS_PEG_YEAR + 1, 2035), (2036, 2050), (2051, 2070), (2071, 2100)]

# Mirrors wholeYears in js/climate_financing_yearly.js
WHOLE_YEARS = list(range(DATA_START_YEAR, 2100 + 1))

# The key layout is built in js/climate_financing.js:
# learningCurve_lifetime_coalReplacement_energyStorage
LEARNING = "Learning (investment cost drop because of learning)"
NO_LEARNING = "No learning (no investment cost drop)"
DEFAULT_LIFETIME = "30"  # years
DEFAULT_COAL_REPLACEMENT = "50% solar, 25% wind onshore, 25% wind offshore"
DEFAULT_ENERGY_STORAGE = "Short-term + long-term storage"


def sensitivity_key(
    learning_curve=LEARNING,
    lifetime=DEFAULT_LIFETIME,
    coal_replacement=DEFAULT_COAL_REPLACEMENT,
    energy_storage=DEFAULT_ENERGY_STORAGE,
):
    return "_".join([learning_curve, lifetime, coal_replacement, energy_storage])


# The scenario shown in barchart.png, i.e. the page defaults declared in
# includes/common_user_inputs.pug and includes/mixins.pug.
DEFAULT_KEY = sensitivity_key()
DEFAULT_DISCOUNT_RATE = "2.8% (WACC)"

# Row four: (label, key, linestyle). All but the last are the two dimensions of
# the sensitivity JSON that the original also varies; appending e.g.
# sensitivity_key(energy_storage="Not included") adds a further line. The
# original draws the default solid and every deviation dotted; here the two
# 30-year lines, which differ only in the learning curve and so are the panel's
# main comparison, are both solid, the 50-year line stays dotted, and the LCOE
# proxy is dashed. The combination of the last two of the original,
# sensitivity_key(learning_curve=NO_LEARNING, lifetime="50"), is dropped: it is
# the highest line by far and only crowds the top of the panel.
# The LCOE proxy is not a key of that JSON but a whole other costing method, so
# it is marked with a sentinel and read from LCOE_PROXY_PATH instead. It also
# has no energy-storage term, where every line above it is priced with
# short-term + long-term storage: part of the gap between them is that.
LCOE_PROXY_KEY = "__lcoe_proxy__"
SENSITIVITY_VARIANTS = [
    ("30Y, L", sensitivity_key(), "-"),
    ("30Y, no L", sensitivity_key(learning_curve=NO_LEARNING), "-"),
    ("50Y, L", sensitivity_key(lifetime="50"), "dotted"),
    # ("LCOE proxy", LCOE_PROXY_KEY, "dashed"),
]

# Row four, right column: the same shape, but sweeping the one dimension the
# rows above hold fixed at DEFAULT_ENERGY_STORAGE. These are every value the
# sensitivity JSON carries for it, so the panel is complete with respect to the
# website's data. The default is drawn solid, which makes it the same line as
# the solid one of the panel beside it.
STORAGE_VARIANTS = [
    ("No storage", sensitivity_key(energy_storage="Not included"), "dotted"),
    (
        "Short-term storage",
        sensitivity_key(energy_storage="Short-term storage"),
        "dotted",
    ),
    (
        "Short-term + long-term storage",
        sensitivity_key(energy_storage="Short-term + long-term storage"),
        "-",
    ),
]


# ------------------------------------------------------- groupings from JS
# Evaluate the actual ES module with node, rather than re-declaring the
# country lists here, so the two can never disagree. The Sets it exports are
# not JSON-serialisable, hence the spread into arrays.
GROUPING_EXPORT_SCRIPT = """
const m = await import(%s);
const toArrays = (obj) =>
  Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, [...v]]));
console.log(JSON.stringify({
  levelDevelopmentMap: toArrays(m.levelDevelopmentMap),
  byRegionMap: toArrays(m.byRegionMap),
}));
"""


# The GDP series is a plain object, but it holds bare NaNs for the countries
# the World Bank does not cover; JSON.stringify turns those into null.
GDP_EXPORT_SCRIPT = """
const m = await import(%s);
console.log(JSON.stringify(m.gdpMarketcap2020));
"""


# The ISO table is a list of records, keyed into {alpha-2: name} here.
ISO_3166_EXPORT_SCRIPT = """
const m = await import(%s);
console.log(JSON.stringify(
  Object.fromEntries(m.iso3166.map((d) => [d["alpha-2"], d.name]))
));
"""


def run_node(script, path):
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        cwd=path.parent,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"node failed reading {path}:\n{proc.stderr}")
    return json.loads(proc.stdout)


def load_groupings(path=GROUPING_PATH):
    """Return (levelDevelopmentMap, byRegionMap) as {group_name: set_of_iso2}."""
    script = GROUPING_EXPORT_SCRIPT % json.dumps(path.resolve().as_uri())
    parsed = run_node(script, path)
    return (
        {k: set(v) for k, v in parsed["levelDevelopmentMap"].items()},
        {k: set(v) for k, v in parsed["byRegionMap"].items()},
    )


def load_gdp_marketcap(path=GDP_MARKETCAP_PATH):
    """2020 GDP in dollars, {iso2: value}, without the uncovered countries."""
    script = GDP_EXPORT_SCRIPT % json.dumps(path.resolve().as_uri())
    return {k: v for k, v in run_node(script, path).items() if v is not None}


def load_country_names(path=ISO_3166_PATH):
    """{iso2: ISO 3166 country name}."""
    script = ISO_3166_EXPORT_SCRIPT % json.dumps(path.resolve().as_uri())
    return run_node(script, path)


def load_lcoe_proxy(path=LCOE_PROXY_PATH):
    """{iso2: [trillion dollars per year]}, the shape of one sensitivity key.

    With the worker costs, like the sensitivity data it is drawn against.
    """
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} is missing; regenerate it with "
            "for_nature_paper_2026/dump_lcoe_proxy_climate_financing.py"
        )
    return load_yearly_costs(path)


LEVEL_DEVELOPMENT_MAP, BY_REGION_MAP = load_groupings()
COUNTRY_NAMES = load_country_names()

# Where the ISO 3166 name is too long, or too formal, to sit next to a marker.
# Every country of the dataset whose name runs past about a dozen characters is
# here, plus the ones the dataset does not currently hold but a rerun could
# (Korea above all), so the labels do not depend on which countries come out on
# top. Anything not listed keeps its ISO name.
SHORT_COUNTRY_NAMES = {
    "BA": "Bosnia",
    "CD": "DR Congo",
    "GB": "UK",
    "IR": "Iran",
    "KP": "North Korea",
    "KR": "South Korea",
    "LA": "Laos",
    "MD": "Moldova",
    "RU": "Russia",
    "SY": "Syria",
    "TW": "Taiwan",
    "TZ": "Tanzania",
    "US": "USA",
    "VE": "Venezuela",
    "VN": "Vietnam",
    "XK": "Kosovo",  # not an ISO 3166 code at all, so it has no name to shorten
}


def country_label(iso2):
    """The name to annotate a country with, falling back on its alpha-2 code."""
    return SHORT_COUNTRY_NAMES.get(iso2) or COUNTRY_NAMES.get(iso2, iso2)


# ------------------------------------------------------------------ compute
def calculate_discounted_sum(values, discount_rate, year_start):
    """Mirrors calculateDiscountedSum in js/common.js."""
    out = 0.0
    for i, value in enumerate(values):
        deltat = year_start + i - DATA_START_YEAR
        out += value * ((1 + discount_rate) ** -deltat)
    return out


def get_year_range_cost(
    discount_rate, yearly_costs_dict, year_start, year_end, included_countries=None
):
    """Mirrors _get_year_range_cost in js/common.js.

    Values in the JSON are already in trillion dollars.
    """
    out = 0.0
    for country, yearly in yearly_costs_dict.items():
        if included_countries is not None and country not in included_countries:
            continue
        out += calculate_discounted_sum(
            yearly[year_start - DATA_START_YEAR : year_end + 1 - DATA_START_YEAR],
            discount_rate,
            year_start,
        )
    return out


def calculate_plot_data(yearly_costs_dict, discount_rate_text):
    """Present value of climate financing (trillion dollars) per group per period.

    Returns {group_name: {period_label: value}} covering both groupings.
    """
    discount_rate = DISCOUNT_RATE_MAP[discount_rate_text]

    groups = {"World": None}  # None => every country in the dataset
    groups.update(LEVEL_DEVELOPMENT_MAP)
    groups.update(BY_REGION_MAP)

    return {
        group: {
            f"{year_start}-{year_end}": get_year_range_cost(
                discount_rate, yearly_costs_dict, year_start, year_end, countries
            )
            for year_start, year_end in YEAR_START_ENDS
        }
        for group, countries in groups.items()
    }


def get_yearly_cost(yearly_costs_dict, included_countries=None):
    """Mirrors _get_yearly_cost in js/climate_financing_yearly.js.

    Returns one value per year in WHOLE_YEARS, in trillion dollars,
    non-discounted.
    """
    out = [0.0] * len(WHOLE_YEARS)
    for country, yearly in yearly_costs_dict.items():
        if included_countries is not None and country not in included_countries:
            continue
        for i, value in enumerate(yearly):
            out[i] += value
    return out


def calculate_yearly_plot_data(yearly_costs_dict):
    """Annual climate financing (billion dollars) per group per year.

    Returns {group_name: [value_per_year]} covering both groupings.
    """
    groups = {"World": None}  # None => every country in the dataset
    groups.update(LEVEL_DEVELOPMENT_MAP)
    groups.update(BY_REGION_MAP)

    return {
        # Multiplication by 1e3 converts trillion to billion dollars
        group: [v * 1e3 for v in get_yearly_cost(yearly_costs_dict, countries)]
        for group, countries in groups.items()
    }


def calculate_sensitivity_yearly_plot_data(data, variants=SENSITIVITY_VARIANTS):
    """World annual climate financing (billion dollars) per sensitivity variant.

    Mirrors calculate_yearly_world_cost() in the left subplot of
    make_yearly_climate_financing_plot_SENSITIVITY_ANALYSIS(), and, for
    STORAGE_VARIANTS, in the right subplot of do_cf_battery_yearly(). Takes the
    whole sensitivity JSON rather than one scenario out of it, since the point
    of the panel is to compare scenarios; the one variant that JSON does not
    hold, the LCOE proxy, is read from its own file.

    Returns {variant_label: [value_per_year]}.
    """
    out = {}
    for label, key, _ in variants:
        if key == LCOE_PROXY_KEY:
            variant = load_lcoe_proxy()
        elif key in data:
            variant = data[key]
        else:
            raise KeyError(f"{key!r} not in the sensitivity data")
        # Multiplication by 1e3 converts trillion to billion dollars, so the
        # panel shares its unit with the time-series row above.
        out[label] = [v * 1e3 for v in get_yearly_cost(variant)]
    return out


def calculate_scatter_data(yearly_costs_dict, discount_rate_text):
    """Mirrors plot_scatter() in analysis_main.py, without divide_by_marketcap.

    Returns {iso2: (GDP in trillion dollars, climate financing in trillion
    dollars, the same climate financing)}, over the whole horizon covered by
    the bars above. The x axis is the 2020 GDP series the website ships; the y
    axis is the country's own present value, undivided. The third element
    repeats it because it is what picks the countries to annotate.
    """
    discount_rate = DISCOUNT_RATE_MAP[discount_rate_text]
    year_start = YEAR_START_ENDS[0][0]
    year_end = YEAR_START_ENDS[-1][1]

    gdp_marketcap = load_gdp_marketcap()

    out = {}
    for country, yearly in yearly_costs_dict.items():
        if country in SCATTER_SKIP_COUNTRIES:
            continue
        if country not in gdp_marketcap:
            continue
        # Already in trillion dollars, the unit of every other money axis of
        # the figure.
        pv = calculate_discounted_sum(
            yearly[year_start - DATA_START_YEAR : year_end + 1 - DATA_START_YEAR],
            discount_rate,
            year_start,
        )
        # /1e12 puts the x axis in trillion dollars too.
        out[country] = (gdp_marketcap[country] / 1e12, pv, pv)
    return out


# ----------------------------------------------------------------- plotting
PERIODS = [f"{s}-{e}" for s, e in YEAR_START_ENDS]

# Sequential ramps, light -> dark: the periods are ordered, so one hue per
# panel encodes them; the two panels are told apart by hue family, as in the
# reference figure.
BLUES = ["#DCE9F6", "#A6C9E4", "#5A9BCB", "#1F5F96"]
WARMS = ["#FBE3A6", "#F7B54A", "#EF7C2B", "#D6331F"]

# Line colours for the time-series row. Same hue family as the bars above
# them, but categorical rather than sequential: the groups are not ordered,
# so the shades are picked to stay distinguishable at line width.
BLUE_LINES = ["#1a1a1a", "#1F5F96", "#5A9BCB", "#8FC0DE"]
WARM_LINES = ["#D6331F", "#EF7C2B", "#F0B429", "#9C6B1E", "#B5495B", "#7A4B8C"]

# Sensitivity row: the default assumption in the black of "World" above, and
# the deviations in one colour each, in the order of SENSITIVITY_VARIANTS.
SENSITIVITY_LINES = ["#1a1a1a", "#1F5F96", "#D6331F", "#7A4B8C"]

# Storage row: the two deviations in the same two colours the panel beside it
# gives its first two deviations, and the default in the same black, so the
# solid line reads as the same scenario across both panels.
STORAGE_LINES = ["#1F5F96", "#D6331F", "#1a1a1a"]

BY_DEVELOPMENT = [
    "World",
    "Developed Countries",
    "Emerging Market Countries",
    "Developing Countries",
]
BY_REGION = [
    "Asia",
    "Europe",
    "North America",
    "Australia & New Zealand",
    "Africa",
    "Latin America & the Carribean",
]

# Group names wrapped for the y-axis, where the untruncated name would eat
# into the plotting area. Keys must match the group names above.
TICK_LABELS = {
    "Latin America & the Carribean": "Latin America &\nthe Carribean",
}

# The scatter row has no "World": it is one point per country. Everything else
# keeps the order and colour of the rows above, so a group is the same hue in
# all three rows.
SCATTER_BY_DEVELOPMENT = [g for g in BY_DEVELOPMENT if g != "World"]
# The three levels of development overlap heavily in this panel, so they get
# their own ramp rather than the line colours of panel c: still the cool family
# of the left column, but separated by hue (navy -> blue -> cyan) on top of
# lightness, which the open markers of a crowded scatter need to stay apart.
SCATTER_BLUE_MARKERS = ["#0B2C5A", "#2E9BD6", "#6FD3C8"]
# Left out of the scatter, as in plot_scatter(): neither is in the World Bank
# GDP series that the x axis comes from.
SCATTER_SKIP_COUNTRIES = {"TW", "XK"}
# How many countries a panel names, ranked by total climate finance need as in
# _do_country_specific_scc_part8_grid_figure() of
# ../great_carbon_arbitrage/analysis_country_specific.py with
# rank_by="climate_finance_need". The count is for the whole panel, filled a
# rank at a time across the groups (every group's biggest, then every group's
# second biggest, ...), so a count that is not a multiple of the number of
# groups still names at least the top of each and spends what is left on the
# groups with the largest need. Panel e is left unnamed (0): its point is the
# split by level of development, which the labels only crowd, and the countries
# worth naming are named in panel f anyway.
SCATTER_ANNOTATE_N_BY_DEVELOPMENT = 0
SCATTER_ANNOTATE_N_BY_REGION = 15

# Panel f is placed by hand. Fifteen labels is few enough to position one at a
# time, and a solver only ever finds a compromise for them: seven of the fifteen
# countries sit in one corner of the panel a few pixels wide, so every route out
# of it passes close to somebody else's marker, and which of those near misses
# to accept is a judgement call.
#
# A country with room around it takes a plain offset from its marker, in points,
# and needs no leader line to be read. The rest are anchored at a spot of their
# own, in the data coordinates of the panel, and keep a line back to the marker.
# Those are stacked down the empty right-hand side, in the order their lines
# leave the corner rather than by latitude of the marker, which is what keeps
# the fan from crossing itself. Germany and Brazil sit between the corner and
# that stack, and are labelled in place so the fan can pass above and below them.
#
# The anchors are tied to the axes limits, which panel e sets for both scatters;
# they are only right for as long as the countries on this scenario are.
SCATTER_LABEL_OFFSETS = {
    "CN": (9, 0),
    # Above, not beside: to the left the label runs off the panel, and to the
    # right it meets India's, which is only a marker's width below it.
    "AU": (0, 9),
    "IN": (9, 0),
    "US": (0, -10),
    "RU": (9, 0),
    "ID": (9, 0),
    "ZA": (9, 0),
    "DE": (9, 0),
    # Below, since New Zealand's leader line runs through the space to the
    # right, and no further below than this: the panel floor is right there.
    "BR": (0, -6),
}
SCATTER_LABEL_ANCHORS = {
    "PL": (8.6, 3.45),
    "CO": (8.6, 3.00),
    "CA": (8.6, 2.55),
    "MZ": (8.6, 2.10),
    "BW": (8.6, 0.80),
    "NZ": (8.6, 0.35),
}

# How far above its marker a country label starts, in points, and how far its
# box has to stay inside the panel, in the same unit. Both are seeds for
# nudge_scatter_labels(), which does the real layout.
LABEL_LIFTOFF = 10
LABEL_MARGIN = 2

TEXT = "#1a1a1a"
MUTED = "#6b6b6b"

# No bundled stylesheet despines the axes, but seaborn-v0_8-ticks is the closest
# ancestor of the reference figure's look: white surface, outward ticks, no grid.
# Take it as the base and override only what is left over -- despined axes, dark
# grey ink throughout, 11pt text -- so the draw_* functions below can inherit all
# of it instead of repeating it per axes.
plt.style.use("seaborn-v0_8-ticks")
plt.rcParams.update(
    {
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": TEXT,
        "axes.labelcolor": TEXT,
        # seaborn-v0_8-ticks would otherwise thicken the spines to 1.25.
        "axes.linewidth": 0.8,
        "axes.titlesize": 12,
        "axes.axisbelow": True,
        "text.color": TEXT,
        "xtick.color": TEXT,
        "ytick.color": TEXT,
        "xtick.major.size": 3,
        "ytick.major.size": 3,
        "font.size": 11,  # every "medium" size below resolves to this
        "legend.fontsize": 12,
        "legend.frameon": False,
        "legend.labelspacing": 0.35,
        "legend.borderaxespad": 0.8,
        "savefig.facecolor": "white",
    }
)


def draw_panel(ax, plot_data, groups, colors, title, panel_letter, xmax):
    ys = list(range(len(groups)))[::-1]  # first group at the top

    for y, group in zip(ys, groups):
        left = 0.0
        for period, color in zip(PERIODS, colors):
            value = plot_data[group][period]
            ax.barh(
                y,
                value,
                left=left,
                height=0.62,
                color=color,
                edgecolor="black",
                linewidth=1.2,  # outline the stacked segments
                zorder=3,
            )
            left += value
        # Direct-label the total at the end of the bar.
        ax.text(left + xmax * 0.015, y, f"{left:.1f}", va="center", ha="left")

    ax.set_yticks(ys)
    ax.set_yticklabels([TICK_LABELS.get(g, g) for g in groups])
    ax.set_xlim(0, xmax)
    ax.set_ylim(-0.7, len(groups) - 0.3)
    ax.set_xlabel("Present value of cost (trillion dollars)")
    ax.set_title(title, pad=10)
    # The group names are their own labels, so the y ticks themselves are noise.
    ax.tick_params(axis="y", length=0)
    # ax.xaxis.grid(True, color="#e8e8e8", linewidth=0.8, zorder=0)

    # Panel letter, in the reference's upper-left position.
    ax.text(
        -0.01, 1.10, panel_letter, transform=ax.transAxes,
        fontsize=15, fontweight="bold", va="top", ha="right",
    )

    # Inline swatch legend, as in the reference figure.
    handles = [
        plt.Rectangle((0, 0), 1, 1, facecolor=c, edgecolor="black", linewidth=0.8)
        for c in colors
    ]
    ax.legend(
        handles, PERIODS, loc="lower right", handlelength=1.1, handleheight=1.1
    )


def draw_timeseries_panel(
    ax,
    yearly_plot_data,
    groups,
    colors,
    panel_letter,
    ymax,
    linestyles=None,
    ylabel="Annual cost (billion dollars)",
    legend_kwargs=None,
):
    for i, (group, color) in enumerate(zip(groups, colors)):
        ax.plot(
            WHOLE_YEARS,
            yearly_plot_data[group],
            color=color,
            linestyle="-" if linestyles is None else linestyles[i],
            linewidth=1.6,
            label=group,
            zorder=3,
        )

    ax.set_xlim(WHOLE_YEARS[0], WHOLE_YEARS[-1])
    ax.set_ylim(0, ymax)
    ax.set_xlabel("Time")
    ax.set_ylabel(ylabel)
    # ax.yaxis.grid(True, color="#e8e8e8", linewidth=0.8, zorder=0)

    ax.text(
        -0.01, 1.10, panel_letter, transform=ax.transAxes,
        fontsize=15, fontweight="bold", va="top", ha="right",
    )

    # The default corner is empty in every panel but g, which passes its own
    # placement in.
    ax.legend(**{"loc": "upper right", "handlelength": 1.6, **(legend_kwargs or {})})


def report_scatter_coverage(yearly_costs_dict, scatter_data):
    """The sanity checks that make_climate_financing_SCATTER_plot() prints.

    A country is absent from a panel when it has no GDP, or no group in that
    panel's classification.
    """
    dropped = sorted(set(yearly_costs_dict) - set(scatter_data))
    print(
        f"scatter: {len(scatter_data)} of {len(yearly_costs_dict)} countries plotted"
    )
    if dropped:
        print("scatter: no GDP:", dropped)
    for name, group_map in (
        ("by level of development", LEVEL_DEVELOPMENT_MAP),
        ("by region", BY_REGION_MAP),
    ):
        classified = set().union(*group_map.values())
        unclassified = sorted(set(scatter_data) - classified)
        if unclassified:
            print(f"scatter: not classified {name}:", unclassified)


def group_points(scatter_data, group_map, group):
    """The (iso2, x, y, need) tuples of one group, in ISO code order."""
    return [
        (country, *scatter_data[country])
        for country in sorted(scatter_data)
        if country in group_map[group]
    ]


def pick_annotated(scatter_data, group_map, groups, n):
    """The n countries to name in a panel, taken a rank at a time per group.

    Ranking is by total climate finance need, i.e. by the present value the y
    axis itself shows. Going rank by rank rather than straight down a pooled
    ranking is what keeps the small groups on the panel at all: pooled, the
    largest region would take most of the fifteen.
    """
    ranked = {
        group: sorted(
            group_points(scatter_data, group_map, group),
            key=lambda p: p[3],
            reverse=True,
        )
        for group in groups
    }
    out = set()
    for rank in range(max(len(points) for points in ranked.values())):
        if len(out) >= n:
            break
        # Within a rank, the largest need first, so a partial rank goes to the
        # groups that dominate the total.
        tier = sorted(
            (ranked[group][rank] for group in groups if rank < len(ranked[group])),
            key=lambda p: p[3],
            reverse=True,
        )
        out.update(point[0] for point in tier[: n - len(out)])
    return out


def place_country_label(ax, iso2, x, y):
    """Annotate one country where the two tables above put it.

    An offset is drawn bare, an anchor with a leader line back to the marker.
    """
    common = dict(fontsize=9, color=TEXT, zorder=4)
    if iso2 in SCATTER_LABEL_OFFSETS:
        dx, dy = SCATTER_LABEL_OFFSETS[iso2]
        ax.annotate(
            country_label(iso2), (x, y),
            xytext=(dx, dy), textcoords="offset points",
            ha="center" if not dx else "left" if dx > 0 else "right",
            va="center" if not dy else "bottom" if dy > 0 else "top",
            **common,
        )
        return
    ax.annotate(
        country_label(iso2), (x, y),
        xytext=SCATTER_LABEL_ANCHORS[iso2], textcoords="data",
        ha="left", va="center",
        arrowprops=dict(arrowstyle="-", color=MUTED, linewidth=0.6, shrinkB=3),
        **common,
    )


def draw_scatter_panel(
    ax, scatter_data, group_map, groups, colors, panel_letter, n_annotate,
    only_annotated=False, hand_placed=False, legend_loc="upper right",
):
    """Draw one scatter panel; return (label Text objects, marker coordinates).

    With only_annotated, the panel keeps just the named countries' markers, so
    it reads as a labelled selection rather than a cloud with a few names on it.

    With hand_placed, the labels go where SCATTER_LABEL_OFFSETS and
    SCATTER_LABEL_ANCHORS say and none is returned for laying out; otherwise
    they are returned on their markers, for nudge_scatter_labels() to sort out
    once the axes limits are final.
    """
    labels = []
    marker_xs, marker_ys = [], []
    annotated = pick_annotated(scatter_data, group_map, groups, n_annotate)

    for group, color in zip(groups, colors):
        points = group_points(scatter_data, group_map, group)
        if only_annotated:
            points = [point for point in points if point[0] in annotated]
        ax.plot(
            [x for _, x, _, _ in points],
            [y for _, _, y, _ in points],
            color=color,
            linewidth=0,
            marker="o",
            fillstyle="none",
            markersize=5,
            markeredgewidth=1.2,
            label=TICK_LABELS.get(group, group),
            zorder=3,
        )
        marker_xs += [x for _, x, _, _ in points]
        marker_ys += [y for _, _, y, _ in points]

        for country, x, y, _ in points:
            if country not in annotated:
                continue
            if hand_placed:
                place_country_label(ax, country, x, y)
                continue
            # Right on the marker, for nudge_scatter_labels() to push off it.
            labels.append(
                ax.text(
                    x, y, country_label(country), ha="center", va="center",
                    fontsize=9, color=TEXT, zorder=4,
                )
            )

    ax.set_xlabel("GDP (trn USD)")
    ax.set_ylabel("Cost (trn USD)")

    ax.text(
        -0.01, 1.10, panel_letter, transform=ax.transAxes,
        fontsize=15, fontweight="bold", va="top", ha="right",
    )

    ax.legend(loc=legend_loc, handlelength=1.0)

    return labels, (marker_xs, marker_ys)


def nudge_scatter_labels(ax, labels, marker_coords):
    """Push the country labels of a scatter panel off each other and off the
    markers, and link each moved label back to its marker with a thin line.

    Both panels crowd most of their labels into the same low GDP-per-capita
    corner, where a fixed offset would leave the country names on top of each
    other. adjustText does the layout; marker_coords are the points it must keep
    the labels clear of, on top of the labels themselves.

    Call this only once the axes limits are final: the layout is computed in
    display space, so it does not survive a later rescale.
    """
    from adjustText import adjust_text

    if not labels:  # a panel drawn with top_k=0 has nothing to lay out
        return
    ax.figure.canvas.draw()  # resolve constrained_layout before measuring text
    renderer = ax.figure.canvas.get_renderer()
    # Where each label's leader line has to end up: the marker it names, which is
    # where draw_scatter_panel() left it. Passed to the solver explicitly, so the
    # labels themselves can be moved off their markers first.
    targets = [label.get_position() for label in labels]
    # A label whose box is centred on a point is a tie the solver breaks by
    # pushing it right, and only right: the upward half of the push is what
    # only_move drops below. That pins USA's label on its own marker, the one
    # marker with no room to its right -- every iteration pushes the label into
    # the panel edge and the containment step puts it straight back. Starting the
    # labels a little above their markers gives that push somewhere to go.
    offset = ax.transData.inverted().transform
    for label, (x, y) in zip(labels, targets):
        px, py = ax.transData.transform((x, y))
        label.set_position(offset((px, py + LABEL_LIFTOFF)))
    # The legend is not one of the points, and the solver knows nothing about it
    # otherwise, so it is free to park a country name on top of it -- which is
    # what it did with Colombia's. Hand it the legend's own box as one more thing
    # to keep the labels off. It has to go in data coordinates: adjustText puts
    # whatever it is given as an obstacle through the data transform, unlike the
    # texts and points, which it measures itself.
    obstacles = []
    legend = ax.get_legend()
    if legend is not None:
        box = legend.get_window_extent(renderer)
        obstacles.append(Bbox(ax.transData.inverted().transform(box.get_points())))
    # The forces are well above the adjustText defaults, which leave the labels
    # of the corner sitting on the markers, and the explode radius is what gets
    # the ones buried deepest in it out into open space at all.
    _, arrows = adjust_text(
        labels,
        x=marker_coords[0],
        y=marker_coords[1],
        target_x=[x for x, _ in targets],
        target_y=[y for _, y in targets],
        objects=obstacles or None,
        ax=ax,
        force_text=(1.2, 1.5),
        force_static=(1.0, 1.4),
        force_explode=(0.5, 1.0),
        force_pull=(0.002, 0.002),
        explode_radius=80,
        expand=(1.7, 2.0),
        # Marker avoidance may only push a label up. Left to itself the solver
        # drops the labels of the low-lying countries into the empty strip under
        # the markers, where the axis floor stops them and the widest of them
        # (the long country names) then overlap each other with nowhere to go;
        # above the markers there is room.
        only_move={"text": "xy", "static": "xy+", "explode": "xy", "pull": "xy"},
        iter_lim=500,
        min_arrow_len=4,
        arrowprops=dict(arrowstyle="-", color=MUTED, linewidth=0.6, shrinkB=3),
    )
    keep_labels_inside(ax, labels, targets, arrows)


def keep_labels_inside(ax, labels, targets, arrows, margin=LABEL_MARGIN):
    """Pull back any label that ended up hanging over the edge of the panel.

    adjustText contains the labels itself, but only up to its last step, which
    swaps the boxes of every pair of labels whose leader lines cross. The boxes
    keep their own widths through the swap, so a long country name landing in a
    short one's box comes out over the spine, and over the axis label beyond it.
    Move those back in, and take their leader lines with them.
    """
    ax.figure.canvas.draw()  # the swapped positions are not measurable until then
    renderer = ax.figure.canvas.get_renderer()
    frame = ax.patch.get_extents()
    pad = margin * ax.figure.dpi / 72
    by_label = {id(arrow.patchA): arrow for arrow in arrows}

    for label, target in zip(labels, targets):
        box = label.get_window_extent(renderer)
        # One of the two terms of each pair is always zero unless the label is
        # wider (or taller) than the whole panel, which none of them is.
        dx = max(frame.xmin + pad - box.xmin, 0) + min(frame.xmax - pad - box.xmax, 0)
        dy = max(frame.ymin + pad - box.ymin, 0) + min(frame.ymax - pad - box.ymax, 0)
        if not dx and not dy:
            continue
        px, py = ax.transData.transform(label.get_position())
        moved = ax.transData.inverted().transform((px + dx, py + dy))
        label.set_position(moved)
        arrow = by_label.get(id(label))
        if arrow is not None:
            arrow.set_positions(tuple(moved), target)


def main():
    data = load_sensitivity_yearly_costs(DATA_PATH)
    # Swap in COAL_EXPORT_DATA_PATH for the "coal export enabled" variant.
    if DEFAULT_KEY not in data:
        raise KeyError(f"{DEFAULT_KEY!r} not in {DATA_PATH}; have: {sorted(data)[:5]}")
    yearly_costs_dict = data[DEFAULT_KEY]

    plot_data = calculate_plot_data(yearly_costs_dict, DEFAULT_DISCOUNT_RATE)
    yearly_plot_data = calculate_yearly_plot_data(yearly_costs_dict)
    scatter_data = calculate_scatter_data(yearly_costs_dict, DEFAULT_DISCOUNT_RATE)
    report_scatter_coverage(yearly_costs_dict, scatter_data)
    sensitivity_plot_data = calculate_sensitivity_yearly_plot_data(data)
    storage_plot_data = calculate_sensitivity_yearly_plot_data(data, STORAGE_VARIANTS)

    totals = [sum(plot_data[g].values()) for g in BY_DEVELOPMENT + BY_REGION]
    xmax = max(totals) * 1.15  # shared scale, so the two panels stay comparable
    peaks = [max(yearly_plot_data[g]) for g in BY_DEVELOPMENT + BY_REGION]
    ymax = max(peaks) * 1.15

    fig = plt.figure(figsize=(12, 16.8), constrained_layout=True)
    gs = fig.add_gridspec(4, 2)
    ax_a, ax_b = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
    ax_c, ax_d = fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[1, 1])
    ax_e, ax_f = fig.add_subplot(gs[2, 0]), fig.add_subplot(gs[2, 1])
    ax_g, ax_h = fig.add_subplot(gs[3, 0]), fig.add_subplot(gs[3, 1])
    draw_panel(ax_a, plot_data, BY_DEVELOPMENT, BLUES,
               "By level of development", "a", xmax)
    draw_panel(ax_b, plot_data, BY_REGION, WARMS, "By region", "b", xmax)
    draw_timeseries_panel(ax_c, yearly_plot_data, BY_DEVELOPMENT, BLUE_LINES,
                          "c", ymax)
    draw_timeseries_panel(ax_d, yearly_plot_data, BY_REGION, WARM_LINES,
                          "d", ymax)
    labels_e, markers_e = draw_scatter_panel(
        ax_e, scatter_data, LEVEL_DEVELOPMENT_MAP, SCATTER_BY_DEVELOPMENT,
        SCATTER_BLUE_MARKERS, "e", SCATTER_ANNOTATE_N_BY_DEVELOPMENT,
        # The cloud thins out towards the top left, where the upper-right
        # legend of panel f would sit on the highest-GDP countries instead.
        legend_loc="upper left",
    )
    labels_f, markers_f = draw_scatter_panel(
        ax_f, scatter_data, BY_REGION_MAP, BY_REGION, WARM_LINES, "f",
        SCATTER_ANNOTATE_N_BY_REGION, only_annotated=True, hand_placed=True,
    )
    draw_timeseries_panel(
        ax_g,
        sensitivity_plot_data,
        [label for label, _, _ in SENSITIVITY_VARIANTS],
        SENSITIVITY_LINES,
        "g",
        # Same scale as the time-series row, so the sensitivity spread reads
        # directly against panels c and d.
        ymax,
        linestyles=[linestyle for _, _, linestyle in SENSITIVITY_VARIANTS],
        ylabel="Global annual cost\n(billion dollars)",
        # Every corner of this panel is occupied: the 2020s peak takes the top
        # left, the no-learning line the top right from mid-century on, and the
        # other two the floor. The one clear patch is the block the lines vacate
        # between the peak and that divergence, so the legend is pinned there by
        # hand rather than left to loc="best".
        legend_kwargs=dict(
            loc="upper left",
            bbox_to_anchor=(0.07, 0.99),
            handlelength=1.2,
            fontsize=10,
        ),
    )
    draw_timeseries_panel(
        ax_h,
        storage_plot_data,
        [label for label, _, _ in STORAGE_VARIANTS],
        STORAGE_LINES,
        "h",
        # Same scale as every other time series, which costs nothing here: the
        # tallest of these three lines is the world series that sets it.
        ymax,
        linestyles=[linestyle for _, _, linestyle in STORAGE_VARIANTS],
        ylabel="Global annual cost\n(billion dollars)",
    )
    # The two scatters show the same points, so keep them on one scale.
    for ax in (ax_e, ax_f):
        ax.set_xlim(ax_e.get_xlim())
        ax.set_ylim(ax_e.get_ylim())
    # After the limits, which the label layout is measured against.
    nudge_scatter_labels(ax_e, labels_e, markers_e)
    nudge_scatter_labels(ax_f, labels_f, markers_f)

    fig.savefig(REPO / "plots" / "climate_finance_representations.png", dpi=200, bbox_inches="tight")
    print(f"Wrote {REPO / 'plots' / 'climate_finance_representations.png'}")


if __name__ == "__main__":
    main()
