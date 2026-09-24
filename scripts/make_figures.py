"""Figures for the reports. Every number is read from a results file, never typed in.

    python scripts/make_figures.py

Writes docs/figures/*.png. Colours come from a palette validated for colour-vision
deficiency (categorical slots 1-3 for the three strata, a single-hue ordinal ramp for the four
escalating evidence standards); text never wears a series colour, and every figure carries the
table it came from in the surrounding report.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "data" / "results"
FIGURES = ROOT / "docs" / "figures"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_SOFT = "#52514e"
GRID = "#dcdbd6"
# Categorical slots 1-3: validated all-pairs for CVD on this surface.
STRATUM_COLOUR = {"men": "#2a78d6", "premenopausal": "#eb6834", "postmenopausal": "#1baf7a"}
# One hue, light to dark: the evidence standard is ordinal, not categorical.
EVIDENCE_RAMP = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]


def style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "text.color": INK,
            "axes.labelcolor": INK_SOFT,
            "xtick.color": INK_SOFT,
            "ytick.color": INK_SOFT,
            "axes.edgecolor": GRID,
            "font.size": 9,
            "axes.titlesize": 11,
            "figure.dpi": 200,
        }
    )


def recede(ax: plt.Axes, axis: str = "x") -> None:
    """Grid and axes stay in the background; the marks carry the figure."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis=axis, color=GRID, linewidth=0.6, alpha=0.7)
    ax.set_axisbelow(True)


def evidence_shrinkage() -> Path:
    """How much endocrine activity survives each stricter standard."""
    phase4 = json.loads((ROOT / "docs" / "evidence" / "phase4.json").read_text())
    rows = pd.DataFrame(phase4["chemicals_in_products_by_family"])
    columns = ["chemicals_tested", "any_active", "active_below_cytotox", "specific_multi_sample"]
    labels = ["Tested", "Any active", "Active below\ncytotoxicity", "…and replicated"]
    rows = rows.sort_values(columns[1], ascending=True)

    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    height = 0.2
    positions = range(len(rows))
    standards = zip(columns, EVIDENCE_RAMP, labels, strict=True)
    for offset, (column, colour, label) in enumerate(standards):
        y = [p + (1.5 - offset) * height for p in positions]
        ax.barh(y, rows[column], height=height * 0.9, color=colour, label=label, zorder=3)
        for yi, value in zip(y, rows[column], strict=True):
            ax.annotate(
                f"{value:,}",
                (value, yi),
                xytext=(4, 0),
                textcoords="offset points",
                va="center",
                fontsize=7,
                color=INK_SOFT,
            )

    ax.set_yticks(list(positions))
    ax.set_yticklabels(rows["endpoint_family"].str.replace("_", " "))
    ax.set_xlabel("chemicals found in these products")
    ax.set_title("Endocrine activity shrinks as the evidence standard rises", loc="left", color=INK)
    ax.set_xlim(0, rows[columns[0]].max() * 1.12)
    recede(ax)
    ax.legend(
        frameon=False,
        ncols=4,
        loc="lower right",
        bbox_to_anchor=(1.0, -0.22),
        fontsize=8,
        labelcolor=INK_SOFT,
    )
    fig.text(
        0.01,
        -0.02,
        "Hazard, not risk: laboratory activity in cells, at some concentration. "
        "It says nothing about how much reaches a person from a product.",
        fontsize=7.5,
        color=INK_SOFT,
    )
    fig.tight_layout()
    path = FIGURES / "evidence-shrinkage.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def single_chemical_intervals() -> Path:
    """Every pre-registered primary estimate, sorted, with its interval."""
    m1 = pd.read_csv(RESULTS / "m1_single.csv")
    primary = m1[m1["outcome"].isin(["ln_TT", "ln_E2", "ln_SHBG"])].copy()
    primary = primary.sort_values("pct_difference").reset_index(drop=True)
    survivors = int((primary["q_value"] < 0.05).sum())
    nominal = int((primary["p_value"] < 0.05).sum())

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for stratum, colour in STRATUM_COLOUR.items():
        rows = primary[primary["stratum"] == stratum]
        ax.vlines(
            rows.index,
            rows["ci_low"],
            rows["ci_high"],
            color=colour,
            linewidth=1.4,
            alpha=0.55,
            zorder=2,
        )
        ax.scatter(
            rows.index,
            rows["pct_difference"],
            s=11,
            color=colour,
            zorder=3,
            label=stratum,
            linewidths=0,
        )
    ax.axhline(0, color=INK_SOFT, linewidth=1.0, zorder=4)

    ax.set_xlabel(f"{len(primary)} pre-registered estimates, sorted by effect size")
    ax.set_ylabel("% difference per doubling of exposure")
    ax.set_title("Nothing survives correction for multiple testing", loc="left", color=INK)
    ax.set_xticks([])
    recede(ax, axis="y")
    ax.legend(frameon=False, loc="upper left", fontsize=8, labelcolor=INK_SOFT)
    ax.annotate(
        f"{nominal} nominally significant (≈{len(primary) * 0.05:.0f} expected by chance)\n"
        f"{survivors} survive Benjamini-Hochberg · smallest q = {primary['q_value'].min():.2f}",
        xy=(0.99, 0.04),
        xycoords="axes fraction",
        ha="right",
        fontsize=8,
        color=INK_SOFT,
    )
    fig.tight_layout()
    path = FIGURES / "m1-intervals.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def sunscreen_distribution() -> Path:
    """Urinary BP-3 across the population, on a log scale because it spans three decades."""
    sunscreen = pd.read_csv(RESULTS / "sunscreen_bp3.csv")
    overall = sunscreen[
        (sunscreen["group"] == "overall") & (sunscreen["measure"] == "BP-3 (ng/mL)")
    ].copy()
    overall["percent"] = overall["percentile"].str.lstrip("P").astype(int)

    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    colour = STRATUM_COLOUR["men"]  # a single series: the title names it, so no legend
    ax.plot(overall["percent"], overall["estimate"], color=colour, linewidth=2, zorder=3)
    ax.vlines(
        overall["percent"],
        overall["ci_low"],
        overall["ci_high"],
        color=colour,
        linewidth=1.4,
        alpha=0.5,
        zorder=2,
    )
    ax.scatter(
        overall["percent"],
        overall["estimate"],
        s=26,
        color=colour,
        zorder=4,
        edgecolors=SURFACE,
        linewidths=1.2,
    )
    for _, row in overall.iterrows():
        # One decimal below 10, where rounding to whole numbers would hide the spread.
        label = f"{row['estimate']:,.1f}" if row["estimate"] < 10 else f"{row['estimate']:,.0f}"
        ax.annotate(
            label,
            (row["percent"], row["estimate"]),
            xytext=(0, 9),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            color=INK_SOFT,
        )

    ax.set_yscale("log")
    ax.set_xlabel("percentile of the US population aged 6 and over")
    ax.set_ylabel("urinary benzophenone-3 (ng/mL, log scale)")
    ax.set_title("Sunscreen exposure spans three orders of magnitude", loc="left", color=INK)
    recede(ax, axis="y")
    ax.annotate(
        f"n = {int(overall['n'].max()):,}, survey-weighted, with 95% intervals.\n"
        "The FDA's 0.5 ng/mL figure is deliberately absent: it is a plasma concentration\n"
        "under maximal-use dosing, and no published relationship converts it to spot urine.",
        xy=(0.01, 0.97),
        xycoords="axes fraction",
        va="top",
        fontsize=7.5,
        color=INK_SOFT,
    )
    fig.tight_layout()
    path = FIGURES / "sunscreen-bp3.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    style()
    for build in (evidence_shrinkage, single_chemical_intervals, sunscreen_distribution):
        path = build()
        print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
