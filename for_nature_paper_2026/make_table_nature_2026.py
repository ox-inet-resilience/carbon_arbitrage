"""Builds the headline cost/benefit table of the carbon arbitrage, in the
layout of the IMF working-paper table (wpiea2022107), out of the data the
website ships.

Four columns, 2024-2030 / 2024-2050 / 2024-2070 / 2024-2100, and two blocks
of rows:

  * the present value of the cost of phasing coal out and replacing it,
    for the world and for each country group, summed out of
    js/website_sensitivity_climate_financing.json -- the same per-country,
    per-year series js/climate_financing.js plots, discounted the same way;
  * the avoided emissions and, for each of two social costs of carbon, the
    benefits and net benefits they imply, read out of
    public/website_sensitivity_analysis_result.json -- the global result
    js/carbon_arbitrage.js drives.

Both are read at the page defaults (learning curve on, 30-year renewable
lifetime, 50% solar / 25% onshore / 25% offshore, short- + long-term storage,
2.8% WACC), i.e. the same scenario as
plot_climate_financing_barchart.py, whose constants and loaders this reuses.

The country groups of the original table are not quite the website's: it
splits its "Emerging market and developing countries" into China and the rest,
so China is subtracted out of the emerging-market group here. Its "Advanced
countries" is the website's "Developed Countries".

The two social costs of carbon are the $80 and $190/tCO2eq of the original.
The sensitivity JSON only carries benefits on a 20-dollar grid, but they are
linear in the price (b = emissions * price / 1000), so they are recomputed
from the avoided emissions rather than looked up.

Requires node on PATH, via the loaders it imports.

Usage:
    python for_nature_paper_2026/make_table_nature_2026.py
"""

import csv
import json

from plot_climate_financing_barchart import (
    DEFAULT_COAL_REPLACEMENT,
    DEFAULT_DISCOUNT_RATE,
    DEFAULT_ENERGY_STORAGE,
    DEFAULT_KEY,
    DEFAULT_LIFETIME,
    DISCOUNT_RATE_MAP,
    DATA_PATH,
    LEARNING,
    LEVEL_DEVELOPMENT_MAP,
    NGFS_PEG_YEAR,
    REPO,
    calculate_discounted_sum,
)

SENSITIVITY_PATH = REPO / "public" / "website_sensitivity_analysis_result.json"
OUT_PATH = REPO / "plots" / "table_nature_2026.csv"

YEAR_START = NGFS_PEG_YEAR + 1  # 2024, the first year of the arbitrage
END_YEARS = [2030, 2050, 2070, 2100]

# The social costs of carbon the table is cut at, in dollars per tCO2eq.
SOCIAL_COSTS_OF_CARBON = [80, 190]

CHINA = "CN"


def group_countries():
    """{row label: set of iso2}, in the order the rows are printed.

    Everything but the world is a subset of it, and the four indented rows
    below "Advanced countries" partition the non-advanced remainder.
    """
    developed = LEVEL_DEVELOPMENT_MAP["Developed Countries"]
    emerging = LEVEL_DEVELOPMENT_MAP["Emerging Market Countries"]
    developing = LEVEL_DEVELOPMENT_MAP["Developing Countries"]
    return {
        "of which: Advanced countries": developed,
        "        Emerging market and developing countries": emerging | developing,
        "        China": {CHINA},
        "        Emerging market countries without China": emerging - {CHINA},
        "        Developing countries": developing,
    }


def load_costs():
    """Present value of the cost, {end year: {row label: trillion dollars}}.

    The world row is the sum over every country of the dataset, which is not
    the same as the sum of the group rows: the groupings do not have to cover
    it.
    """
    with open(DATA_PATH) as f:
        data = json.load(f)
    if DEFAULT_KEY not in data:
        raise KeyError(f"{DEFAULT_KEY!r} not in {DATA_PATH}; have: {sorted(data)[:5]}")
    yearly_costs = data[DEFAULT_KEY]
    discount_rate = DISCOUNT_RATE_MAP[DEFAULT_DISCOUNT_RATE]

    def present_value(end_year, countries=None):
        out = 0.0
        for country, series in yearly_costs.items():
            if countries is not None and country not in countries:
                continue
            out += calculate_discounted_sum(
                series[YEAR_START - 2022 : end_year + 1 - 2022],
                discount_rate,
                YEAR_START,
            )
        return out

    groups = group_countries()
    return {
        end_year: {
            "Costs of coal phase-out and replacement (in $ trillions)": present_value(
                end_year
            ),
            **{
                label: present_value(end_year, countries)
                for label, countries in groups.items()
            },
        }
        for end_year in END_YEARS
    }


def load_avoided_emissions():
    """{end year: Gt CO2 avoided between 2024 and it}.

    Undiscounted, as in the original table: the benefits below are the plain
    product of these and the social cost of carbon.
    """
    with open(SENSITIVITY_PATH) as f:
        data = json.load(f)
    scenario = data[LEARNING][DEFAULT_LIFETIME][DEFAULT_COAL_REPLACEMENT]
    return {
        end_year: scenario[str(end_year)][DEFAULT_DISCOUNT_RATE][
            DEFAULT_ENERGY_STORAGE
        ]["100"]["emissions"]
        for end_year in END_YEARS
    }


def main():
    costs = load_costs()
    emissions = load_avoided_emissions()
    cost_label = "Costs of coal phase-out and replacement (in $ trillions)"

    def row(label, values):
        return [label] + [f"{v:.1f}" for v in values]

    def banner(text):
        # The full-width italic separators of the original, which have no
        # numbers of their own.
        return [text] + [""] * len(END_YEARS)

    rows = [
        [""] + [f"{YEAR_START}-{end_year}" for end_year in END_YEARS],
        row(cost_label, [costs[y][cost_label] for y in END_YEARS]),
    ]
    for label in group_countries():
        rows.append(row(label, [costs[y][label] for y in END_YEARS]))
    rows.append(row("Avoided emissions (Gt CO2)", [emissions[y] for y in END_YEARS]))
    rows.append(
        row(
            # Not in the original table, and the one row above the social-cost
            # banners that mixes the two blocks: the discounted cost over the
            # undiscounted emissions it buys. It is the break-even social cost
            # of carbon, so subtracting it from a social cost gives the net
            # benefit per ton below.
            "Cost per avoided tCO2 ($)",
            [costs[y][cost_label] / emissions[y] * 1000 for y in END_YEARS],
        )
    )

    for scc in SOCIAL_COSTS_OF_CARBON:
        # Gt CO2 * dollars per tCO2 / 1000 = trillion dollars.
        benefits = {y: emissions[y] * scc / 1000 for y in END_YEARS}
        net = {y: benefits[y] - costs[y][cost_label] for y in END_YEARS}
        rows.extend(
            [
                banner(
                    f"(assuming global social cost of carbon of ${scc}/tCO2eq)"
                ),
                row(
                    "Benefits of coal phase-out and replacement (in $ trillions)",
                    [benefits[y] for y in END_YEARS],
                ),
                row(
                    # Identically the social cost of carbon of the block, and
                    # printed anyway so it sits beside the cost and net-benefit
                    # rows in the same units: the benefits are defined as the
                    # undiscounted avoided emissions priced at it, so dividing
                    # them back out returns it exactly.
                    "Benefit per avoided tCO2 ($)",
                    [benefits[y] / emissions[y] * 1000 for y in END_YEARS],
                ),
                row("Net benefit (in $ trillions)", [net[y] for y in END_YEARS]),
                row(
                    "Net benefit per avoided ton of CO2 ($)",
                    # Trillion dollars per Gt CO2 is already dollars per tonne
                    # up to the factor of a thousand between tera and giga.
                    [net[y] / emissions[y] * 1000 for y in END_YEARS],
                ),
                row(
                    "Net benefits in percent of cost",
                    [net[y] / costs[y][cost_label] * 100 for y in END_YEARS],
                ),
            ]
        )

    with open(OUT_PATH, "w", newline="") as f:
        csv.writer(f).writerows(rows)
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
