"""Renders plots/table_nature_2026.csv as a standalone HTML page, in the same
layout as the LaTeX of make_table_nature_2026_latex.py: a pink header band, a
thin red rule under every row, and the social-cost-of-carbon banners as italic
full-width rows.

The output is a single self-contained file with the CSS inlined, so it opens in
a browser as-is and pastes into anything that takes HTML.

Usage:
    python for_nature_paper_2026/make_table_nature_2026_html.py
"""

import csv
import html
import os
import re

IN_PATH = "plots/table_nature_2026.csv"
OUT_PATH = "plots/table_nature_2026.html"

# The same colours as the LaTeX version.
BAND_COLOR = "#f2dcdb"
RULE_COLOR = "#a02b2b"

CSS = """
  body {
    margin: 2rem auto;
    max-width: 60rem;
    padding: 0 1rem;
    font-family: Georgia, "Times New Roman", serif;
    color: #1a1a1a;
    background: #fff;
  }
  table {
    width: 100%%;
    border-collapse: collapse;
    font-size: 0.95rem;
  }
  th, td {
    padding: 0.4rem 0.6rem;
    border-bottom: 1px solid %(rule)s;
  }
  thead th {
    background: %(band)s;
    font-weight: normal;
    text-align: center;
  }
  thead tr:first-child th {
    border-top: 2.5px solid %(rule)s;
  }
  tbody tr:last-child td {
    border-bottom: 2.5px solid %(rule)s;
  }
  /* The label column is left-aligned; every numeric column is centred. */
  th:first-child, td:first-child {
    text-align: left;
    width: 44%%;
  }
  td {
    text-align: center;
  }
  tr.banner td {
    background: %(band)s;
    font-style: italic;
    text-align: center;
  }
""" % {"band": BAND_COLOR, "rule": RULE_COLOR}

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Costs and benefits of coal phase-out</title>
<style>%(css)s</style>
</head>
<body>
%(table)s
</body>
</html>
"""


def cell(text):
    """Escapes the text, then subscripts the 2 of every CO2 in it."""
    return re.sub(r"CO2", "CO<sub>2</sub>", html.escape(text))


def is_banner(cells):
    """A section header: a label and nothing else on the row."""
    return cells[0] != "" and all(c == "" for c in cells[1:])


def main():
    with open(IN_PATH, newline="") as f:
        rows = [r for r in csv.reader(f) if any(c.strip() for c in r)]

    header, body = rows[0], rows[1:]
    ncols = len(header)

    lines = [
        "<table>",
        "  <thead>",
        "    <tr>" + "".join("<th>%s</th>" % cell(c) for c in header) + "</tr>",
        "  </thead>",
        "  <tbody>",
    ]

    for cells in body:
        if is_banner(cells):
            lines.append(
                '    <tr class="banner"><td colspan="%d">%s</td></tr>'
                % (ncols, cell(cells[0]))
            )
        else:
            lines.append(
                "    <tr>"
                + "".join("<td>%s</td>" % cell(c) for c in cells)
                + "</tr>"
            )

    lines += ["  </tbody>", "</table>"]
    table = "\n".join(lines)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w") as f:
        f.write(PAGE % {"css": CSS, "table": table})
    print(table)
    print(f"\nWrote {OUT_PATH}")


if __name__ == "__main__":
    main()
