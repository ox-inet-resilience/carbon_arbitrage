"""Dumps the "LCOE proxy" yearly climate financing series that panel g of
plot_climate_financing_barchart.py draws.

That variant is the ENABLE_NEW_METHOD = 0 branch of
make_yearly_climate_financing_plot_SENSITIVITY_ANALYSIS() in
../great_carbon_arbitrage/analysis_main.py: instead of costing the renewable
build-out through its investment cost, it costs the avoided coal generation at
a levelised cost of electricity. The website ships no such variant -- the
`battery` branch that generated js/website_sensitivity_climate_financing.json
dropped the old method altogether -- so the series has to come from
analysis_main directly, hence this script and the JSON it writes.

Everything else is set as in do_website_sensitivity_analysis_climate_financing()
of analysis_for_website.py, so the output is comparable with that JSON. As a
check, this also re-runs the default (ENABLE_NEW_METHOD = 1) assumption, which
reproduces the "Not included" energy-storage variant of the website JSON to
every printed digit; the LCOE proxy has no storage term by construction, so
that is the variant it lines up with.

Run it from the great_carbon_arbitrage repository, on a branch that still has
the old method (`nature-paper-2026` does, `battery` does not):

    cd ../great_carbon_arbitrage
    PYTHONPATH=".:$PYTHONPATH" python \
        ../carbon_arbitrage_website/for_nature_paper_2026/dump_lcoe_proxy_climate_financing.py

It writes straight into the website repository, next to the other input that
the website itself does not carry.
"""

import json
import os
from pathlib import Path

import analysis_main

# Same scenario as the website JSON. Must be non-discounted: panel g plots the
# annual series, and the discounting is applied later, per panel, if at all.
S2_SCENARIO = "2022-2100 2DII + Net Zero 2050 Scenario NON-DISCOUNTED"

OUT_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "climate_financing_yearly_lcoe_proxy.json"
)


def yearly_costs(**flags):
    for name, value in flags.items():
        setattr(analysis_main, name, value)
    out = analysis_main.calculate_yearly_costs_dict(S2_SCENARIO)
    # Same rounding as the website JSON, to keep the file small.
    return {k: [float(f"{i:.8f}") for i in v] for k, v in out.items()}


def world(yearly_costs_dict):
    return sum(sum(v) for v in yearly_costs_dict.values())


def main():
    # As in do_website_sensitivity_analysis_climate_financing().
    analysis_main.ENABLE_RESIDUAL_BENEFIT = 0

    default = yearly_costs(
        ENABLE_NEW_METHOD=1, ENABLE_WRIGHTS_LAW=1, RENEWABLE_LIFESPAN=30
    )
    lcoe = yearly_costs(ENABLE_NEW_METHOD=0)

    print(f"world total, default assumption: {world(default):.2f} trillion dollars")
    print(f"world total, LCOE proxy:         {world(lcoe):.2f} trillion dollars")
    print(
        "the first should equal the 'Not included' energy-storage variant of "
        "js/website_sensitivity_climate_financing.json (65.96)"
    )

    os.makedirs(OUT_PATH.parent, exist_ok=True)
    with open(OUT_PATH, "w") as f:
        json.dump(lcoe, f, separators=(",", ":"))
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
