"""Figures for the executive memo and the README, drawn with matplotlib (already pinned).

- flow_diagram(): how the tool works, built-ahead data and evidence on top, one forecast below. No longer drawn by
  the notebook: the repo's diagram is docs/architecture_diagram.png, from the team's Lucid document (2026-12-13).
- uptake_chart(): a drug's similarity-weighted uptake curve, the range of its analogs and the typical-drug curve.

Colours follow the app (analog_explorer/app/ui.py): teal for the drug's curve, ink for the typical drug, burgundy
for the steps a person decides. Called from notebooks/reproduce_results.ipynb; nothing here reads data itself.
"""
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

# The app's palette (analog_explorer/app/ui.py), copied so this file doesn't import streamlit.
INK, MUTED, LINE, TINT, ACCENT = "#17262B", "#5B6B70", "#D3DCDF", "#EEF2F3", "#0B6E80"
BURGUNDY, VIOLET = "#8E1B3F", "#5B4C9A"
# Arial on macOS / Windows, DejaVu Sans (ships with matplotlib) elsewhere; only installed ones, so no font warnings.
_INSTALLED = {f.name for f in font_manager.fontManager.ttflist}
FONTS = [f for f in ("Arial", "Helvetica") if f in _INSTALLED] + ["DejaVu Sans"]
MONO = [f for f in ("Menlo", "Consolas") if f in _INSTALLED] + ["DejaVu Sans Mono"]
# Families named outright (not "sans-serif"): a figure saved outside this style, e.g. by a notebook, keeps them.
STYLE = {"font.family": FONTS, "pdf.fonttype": 42, "svg.fonttype": "none", "savefig.dpi": 300}


def _save(fig, path):
    if path:
        fig.savefig(path, bbox_inches="tight", pad_inches=0.04, facecolor="white", metadata={"Software": None})
    return fig


# --- how the tool works ----------------------------------------------------------------------------------------

# (title, detail lines, kind, module); kind: data / ai / person / tool
TOP = [
    ("Public data", ["FDA approvals and labels,", "Medicaid prescriptions (SDUD),", "drug classes (RxClass)"],
     "data", "pipeline/"),
    ("Label Research Agent", ["reads approved sources only;", "saves each value with a", "verbatim quote and link"],
     "ai", "analog_explorer/research/"),
    ("Label reviewer", ["approves, edits or rejects", "every value; nothing unreviewed", "is used"],
     "person", "research/review.py"),
    ("Analog library", ["426 launches since 2010,", "261 usable uptake curves,", "approved label reads"],
     "data", "data/processed/"),
]
BOTTOM = [
    ("Drug profile", ["indication, class, route,", "line of therapy, dosing,", "competitors at launch"],
     "person", "app: Drug profile page"),
    ("Find analogs", ["usable curves only; similarity", "score on text, class and label", "reads; fixed ranking"],
     "tool", "finder/filters, embed, score"),
    ("Forecaster confirms", ["3-5 analogs, one at a time;", "a rejection needs a reason", "and brings in the next"],
     "person", "finder/loop.py"),
    ("Uptake curve and memo", ["similarity-weighted curve with", "the analogs' range, Bass p and q", "per analog, PDF memo"],
     "tool", "finder/curve.py, memo.py"),
]
KIND = {  # face, edge, tag (the tag repeats the colour's meaning in words)
    "data": (TINT, LINE, ""),
    "tool": ("#E3F0F2", ACCENT, ""),
    "ai": ("#EFEDF7", VIOLET, "AI"),
    "person": ("#F7E8ED", BURGUNDY, "PERSON"),
}


def _box(ax, x, y, w, h, title, lines, kind, module, show_module):
    face, edge, tag = KIND[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", fc=face, ec=edge, lw=1.0))
    ty = y + h - 0.13
    if tag:
        ax.text(x + w - 0.07, y + h - 0.09, tag, ha="right", va="top", fontsize=5.6, color=edge, weight="bold")
    ax.text(x + 0.08, ty, title, ha="left", va="top", fontsize=7.6, color=INK, weight="bold")
    ax.text(x + 0.08, ty - 0.2, "\n".join(lines), ha="left", va="top", fontsize=6.4, color=MUTED, linespacing=1.3)
    if show_module:
        ax.text(x + 0.08, y + 0.07, module, ha="left", va="bottom", fontsize=5.4, color=MUTED if kind == "data" else edge,
                family=MONO)


def _arrow(ax, a, b, color=MUTED, style="-|>", rad=0.0, lw=0.9):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=8, color=color, lw=lw,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0))


def flow_diagram(path=None, modules=False, width=7.0):
    """The tool in two rows: what's built ahead (data and reviewed evidence) and what happens per forecast."""
    with plt.rc_context(STYLE):
        gap = 0.28
        w = (width - 3 * gap) / 4
        h = 0.95 if modules else 0.8
        bot_y = 0.24                      # room below for the note on the model
        y_g = bot_y + h + 0.27            # the gutter the library -> finder connector runs along
        top_y = y_g + 0.2
        y_arc = top_y + h + 0.27          # the public data -> library connector, above the row label
        H = y_arc + 0.16
        fig = plt.figure(figsize=(width, H))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, width)
        ax.set_ylim(0, H)
        ax.axis("off")
        xs = [i * (w + gap) for i in range(4)]

        label = {"fontsize": 6.4, "color": MUTED, "weight": "bold", "va": "bottom"}
        ax.text(0, top_y + h + 0.05, "BUILT AHEAD, ONCE", **label)
        ax.text(0, bot_y + h + 0.05, "FOR EACH NEW DRUG", **label)
        for x, spec in zip(xs, TOP):
            _box(ax, x, top_y, w, h, *spec, modules)
        for x, spec in zip(xs, BOTTOM):
            _box(ax, x, bot_y, w, h, *spec, modules)

        mid_top, mid_bot = top_y + h / 2, bot_y + h / 2
        for i in range(3):
            _arrow(ax, (xs[i] + w + 0.03, mid_top), (xs[i + 1] - 0.03, mid_top))
            _arrow(ax, (xs[i] + w + 0.03, mid_bot), (xs[i + 1] - 0.03, mid_bot))
        # Public data -> Analog library directly: the launch curves don't pass through the agent.
        x0, x3 = xs[0] + w - 0.22, xs[3] + w * 0.3
        ax.plot([x0, x0, x3], [top_y + h, y_arc, y_arc], color=MUTED, lw=0.9)
        _arrow(ax, (x3, y_arc), (x3, top_y + h + 0.01))
        ax.text((xs[1] + xs[2] + w) / 2, y_arc + 0.03, "launch curves (built by code, rule-checked)", ha="center",
                va="bottom", fontsize=6.2, color=MUTED, style="italic")
        # Analog library -> Find analogs: down into the gutter, left, down.
        xl, xf = xs[3] + w / 2, xs[1] + w / 2
        ax.plot([xl, xl, xf], [top_y - 0.01, y_g, y_g], color=ACCENT, lw=1.1)
        _arrow(ax, (xf, y_g), (xf, bot_y + h + 0.01), color=ACCENT, lw=1.1)
        ax.text((xl + xf) / 2, y_g + 0.03, "approved, rule-checked analogs only", ha="center", va="bottom",
                fontsize=6.2, color=ACCENT, style="italic")
        # The model's place, said once.
        ax.text(xs[1], bot_y - 0.07, "An optional AI second opinion ranks blind; you can add its picks to decide "
                "on, but it never changes the ranking.", ha="left", va="top", fontsize=6.2, color=VIOLET)
        return _save(fig, path)


# --- the uptake curve ------------------------------------------------------------------------------------------

def uptake_chart(uptake, typical, drug="Torevia", path=None, size=(3.6, 2.2), note=None):
    """Share of peak by quarter: the weighted curve (teal) with the min-max range of the confirmed analogs, and the
    typical drug's median (ink, dashed). Years 1-5 marked; year 3 labelled on both lines."""
    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=size)
        c = uptake.dropna(subset=["weighted_share_of_peak"])
        t = typical.dropna(subset=["typical_share_of_peak"])
        ax.fill_between(c.quarter, c.band_min, c.band_max, color=ACCENT, alpha=0.13, lw=0,
                        label="Range of the confirmed analogs")
        ax.plot(t.quarter, t.typical_share_of_peak, color=INK, lw=1.3, ls=(0, (4, 2.5)),
                label="Typical oral launch (median)")
        ax.plot(c.quarter, c.weighted_share_of_peak, color=ACCENT, lw=2.2, label=f"{drug}: weighted analogs")
        for q in (4, 8, 12, 16, 20):
            ax.axvline(q, color=LINE, lw=0.5, zorder=0)
        y3 = c.set_index("quarter").weighted_share_of_peak[12]
        t3 = t.set_index("quarter").typical_share_of_peak[12]
        ax.annotate(f"≤ {y3:.2f}", (12, y3), xytext=(5, -9), textcoords="offset points", fontsize=7.2,
                    color=ACCENT, weight="bold")
        ax.annotate(f"{t3:.2f}", (12, t3), xytext=(-20, 5), textcoords="offset points", fontsize=7.2, color=INK,
                    weight="bold")
        ax.scatter([12, 12], [y3, t3], s=14, color=[ACCENT, INK], zorder=5, edgecolor="white", linewidth=0.8)
        ax.set_xlim(0, 20.4)
        ax.set_ylim(0, 1.0)
        ax.set_xticks([0, 4, 8, 12, 16, 20], ["Launch", "Yr 1", "Yr 2", "Yr 3", "Yr 4", "Yr 5"])
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0", "25%", "50%", "75%", "100%"])
        ax.set_ylabel("Share of peak prescriptions", fontsize=7.2, color=MUTED)
        ax.tick_params(labelsize=6.8, colors=MUTED, length=2)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(LINE)
        ax.legend(loc="upper left", fontsize=6.4, frameon=False, handlelength=2.2, borderaxespad=0.1)
        fig.tight_layout(pad=0.3)
        if note:  # the caveat travels with the chart; wrapped by hand so a tight crop keeps all of it
            fig.text(0.01, 0, textwrap.fill(note, int(size[0] * 26)), fontsize=5.8, color=MUTED, va="top",
                     linespacing=1.3)
        return _save(fig, path)
