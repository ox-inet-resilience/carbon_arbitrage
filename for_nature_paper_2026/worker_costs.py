"""The coal workers' share of the opportunity cost, for every paper figure and
table of this directory.

The opportunity cost of the coal phase-out has three components:

  1. the missed cash flows of the coal companies;
  2. the compensation of the coal workers for their lost wages;
  3. the retraining of the coal workers.

The sensitivity JSONs the website ships carry the investment cost plus
component 1 only. Components 2 and 3 are in WORKER_COSTS_PATH, as written by
../great_carbon_arbitrage/nature_paper_2026/dump_worker_opportunity_costs.py:
{"compensation": {iso2: [...]}, "retraining": {iso2: [...]}}, in the unit and
the year indexing of those JSONs (non-discounted trillion dollars, one value
per year over 2022-2100).

They are added here, on loading, and nowhere else: whatever comes out of the
two load_* functions below already has them, exactly once. They depend on none
of the dimensions of the sensitivity analysis (renewable lifetime, learning
curve, coal replacement, energy storage, LCOE proxy), only on the country and
the year, so every variant gets the same amounts.

Set INCLUDE_WORKER_COSTS to False to get the shipped data back untouched.
"""

import json
from pathlib import Path

WORKER_COSTS_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "worker_opportunity_costs_yearly.json"
)
WORKER_COST_COMPONENTS = ["compensation", "retraining"]

INCLUDE_WORKER_COSTS = True


def load_worker_costs(path=WORKER_COSTS_PATH):
    """{iso2: [trillion dollars per year]}, compensation plus retraining."""
    with open(path) as f:
        components = json.load(f)
    if set(components) != set(WORKER_COST_COMPONENTS):
        raise ValueError(f"unexpected components in {path}: {sorted(components)}")
    first, second = (components[name] for name in WORKER_COST_COMPONENTS)
    if set(first) != set(second):
        raise ValueError(f"the components of {path} cover different countries")
    return {
        country: [a + b for a, b in zip(first[country], second[country], strict=True)]
        for country in first
    }


def add_worker_costs(yearly_costs_dict, worker_costs):
    """One scenario, {iso2: [trillion dollars per year]}, plus the worker costs.

    A country of the scenario without worker costs (it has no coal production)
    is kept as it is; worker costs of a country that is not in the scenario
    would silently go missing from the totals, so that is an error.
    """
    missing = sorted(set(worker_costs) - set(yearly_costs_dict))
    if missing:
        raise KeyError(f"countries with worker costs but not in the data: {missing}")
    return {
        country: [a + b for a, b in zip(yearly, worker_costs[country], strict=True)]
        if country in worker_costs
        else yearly
        for country, yearly in yearly_costs_dict.items()
    }


def load_yearly_costs(path):
    """A JSON holding a single scenario, {iso2: [trillion dollars per year]}."""
    with open(path) as f:
        data = json.load(f)
    if not INCLUDE_WORKER_COSTS:
        return data
    return add_worker_costs(data, load_worker_costs())


def load_sensitivity_yearly_costs(path):
    """A sensitivity JSON of the website, {variant key: single scenario}."""
    with open(path) as f:
        data = json.load(f)
    if not INCLUDE_WORKER_COSTS:
        return data
    worker_costs = load_worker_costs()
    return {
        key: add_worker_costs(yearly_costs_dict, worker_costs)
        for key, yearly_costs_dict in data.items()
    }
