"""The leadership memo: a short PDF of the analog work for one scenario, for the memo and final presentation (user
journey: leadership "see the analog set, the ceiling and trajectory assumptions, and the illustrative curve").

Page 1: the caveats ("Read before using", first, so they're read before the numbers), the drug, the uptake curve
(weighted, band, each analog, the typical-drug curve) and the year 1/2/3/5 table.
Page 2 on: the confirmed analogs and why (their summary card's "alike" points), the rejected ones with reasons, the
approved label evidence with quotes and links.

Built with matplotlib only (already pinned), so no new dependency. Pure function of its inputs; the app's curve page
gathers them (app/state.py, memo_inputs) and offers the download.

Spec: analog_explorer/docs/components/memo.md
"""
import io as _io
import textwrap
from dataclasses import dataclass, field

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

YEARS = {4: "Year 1", 8: "Year 2", 12: "Year 3", 20: "Year 5"}
EVALUATION_NOTE = ("Accuracy: in the team's leave-one-out evaluation (decisions.md 2026-11-18), curves from matched "
                   "analogs were not yet closer to actual launches than the typical-drug curve, on average. Label "
                   "reads (line of therapy, competition, dosing) are the next test (plan step 15).")
# With use_evidence on (decisions.md 2026-11-18, 2026-12-11) the analogs were matched on label reads too; the step 15
# comparison (2026-12-13) found no measurable change from them, and the memo says so.
EVALUATION_NOTE_EVIDENCE = ("Accuracy: in the team's leave-one-out evaluation (decisions.md 2026-11-18), curves from "
                            "analogs matched on indication text and class were not yet closer to actual launches "
                            "than the typical-drug curve, on average. These analogs were also matched on approved "
                            "label reads (line of therapy, competition, dosing); on the 44 past launches with reads, "
                            "that didn't measurably change accuracy (mean error +0.004, within noise; decisions.md "
                            "2026-12-13).")


def evaluation_note(use_evidence):
    return EVALUATION_NOTE_EVIDENCE if use_evidence else EVALUATION_NOTE

ACCENT, GREY, INK, MUTED, RULE = "#0B6E80", "#93A6AC", "#17262B", "#5B6B70", "#C3CED2"   # app/ui.py palette
W, H, MARGIN = 8.5, 11.0, 0.75          # US letter, inches


@dataclass
class MemoInputs:
    drug: str
    scenario: str
    profile: list                       # [(label, value)] describing the drug
    confirmed: pd.DataFrame             # drug_name, rank, similarity, weight, launch, alike (list of str)
    rejected: pd.DataFrame              # drug_name, rank, reason
    curve: pd.DataFrame                 # uptake_curve table
    typical: pd.DataFrame               # typical_curve table
    lines: pd.DataFrame                 # drug_name, q_since_launch, share_of_peak (the confirmed analogs' curves)
    evidence: list = field(default_factory=list)  # [(drug, field label, value, quote, url)]
    caveats: list = field(default_factory=list)
    prepared_by: str = ""
    prepared_on: str = ""
    data_label: str = ""                # "Demo data" / "Team files"; shown on every page
    upper_bound: list = field(default_factory=list)  # drug names whose share of peak is an upper bound
    use_evidence: bool = False          # config use_evidence when the analogs were matched (picks the accuracy note)


def share(v, bounded=False):
    return "–" if pd.isna(v) else f"{'≤ ' if bounded else ''}{v:.2f}"


class _Writer:
    """Flowing text on letter pages: a cursor that moves down and starts a new page when it runs out."""

    def __init__(self, pdf, footer):
        self.pdf, self.footer, self.fig, self.page = pdf, footer, None, 0
        self.new_page()

    def new_page(self):
        if self.fig is not None:
            self._finish()
        self.page += 1
        self.fig = plt.figure(figsize=(W, H))
        self.y = H - MARGIN

    def _finish(self):
        self.fig.text(MARGIN / W, 0.4 / H, self.footer, fontsize=7.5, color=MUTED)
        self.fig.text(1 - MARGIN / W, 0.4 / H, f"{self.page}", fontsize=7.5, color=MUTED, ha="right")
        self.pdf.savefig(self.fig)
        plt.close(self.fig)

    def close(self):
        self._finish()

    def need(self, inches):
        if self.y - inches < MARGIN + 0.2:
            self.new_page()

    def text(self, s, size=9.0, weight="normal", color=INK, indent=0.0, gap=0.0, url=None, style="normal"):
        """Wrapped text at the cursor; returns nothing, moves the cursor."""
        width_chars = max(20, int((W - 2 * MARGIN - indent) * 72 / (size * 0.52)))
        lines = textwrap.wrap(str(s), width_chars) or [""]
        step = size * 1.4 / 72
        for line in lines:
            self.need(step)
            self.fig.text((MARGIN + indent) / W, self.y / H, line, fontsize=size, weight=weight, color=color,
                          va="top", url=url, style=style)
            self.y -= step
        self.y -= gap

    def heading(self, s):
        self.need(0.6)
        self.y -= 0.12
        self.text(s, size=12, weight="bold", gap=0.04)

    def rule(self):
        self.fig.add_artist(plt.Line2D([MARGIN / W, 1 - MARGIN / W], [self.y / H] * 2, color=RULE, lw=0.6))
        self.y -= 0.1

    def row(self, cells, xs, size=8.5, weight="normal", color=INK):
        """One table row: cells at x offsets (inches from the margin); a right-aligned cell is ('>', text)."""
        step = size * 1.45 / 72
        self.need(step)
        for cell, x in zip(cells, xs):
            ha = "left"
            if isinstance(cell, tuple):
                ha, cell = "right", cell[1]
            self.fig.text((MARGIN + x) / W, self.y / H, str(cell), fontsize=size, weight=weight, color=color,
                          va="top", ha=ha)
        self.y -= step

    def chart(self, m, height=3.3):
        self.need(height + 0.1)
        bottom = self.y - height
        ax = self.fig.add_axes([(MARGIN + 0.45) / W, (bottom + 0.35) / H, (W - 2 * MARGIN - 0.55) / W,
                                (height - 0.45) / H])
        _draw(ax, m)
        self.y = bottom - 0.05


def _draw(ax, m):
    c = m.curve.dropna(subset=["weighted_share_of_peak"])
    ax.fill_between(c.quarter, c.band_min, c.band_max, color=ACCENT, alpha=0.10, lw=0, label="Range of analogs")
    for name, d in m.lines.groupby("drug_name"):
        d = d.sort_values("q_since_launch")
        ax.plot(d.q_since_launch, d.share_of_peak, color=GREY, lw=0.9)
        ax.annotate(name, (d.q_since_launch.iloc[-1], d.share_of_peak.iloc[-1]), xytext=(3, 0),
                    textcoords="offset points", fontsize=6.5, color=MUTED, va="center")
    t = m.typical.dropna(subset=["typical_share_of_peak"])
    ax.plot(t.quarter, t.typical_share_of_peak, color=INK, lw=1.4, ls=(0, (4, 3)), label="Typical drug (median)")
    ax.plot(c.quarter, c.weighted_share_of_peak, color=ACCENT, lw=2.6, label=f"{m.drug} (weighted analogs)")
    for q, label in YEARS.items():
        ax.axvline(q, color=RULE, lw=0.6, ls=(0, (2, 2)))
        ax.text(q + 0.2, 1.02, label, fontsize=6.5, color=MUTED, va="bottom")
    ax.set_xlim(0, 21.5)
    ax.set_ylim(0, 1)
    ax.set_xticks(range(0, 21, 4), [f"Q{q}" for q in range(0, 21, 4)])
    ax.set_xlabel("Quarters since launch", fontsize=8, color=MUTED)
    ax.set_ylabel("Share of peak prescriptions", fontsize=8, color=MUTED)
    ax.tick_params(labelsize=7.5, colors=MUTED)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(RULE)
    ax.legend(loc="lower right", fontsize=7, frameon=False)


def build_pdf(m: MemoInputs) -> bytes:
    """The memo as PDF bytes."""
    buf = _io.BytesIO()
    footer = " · ".join(x for x in [f"{m.drug}: launch analogs", m.data_label, "Illustrative, not a forecast",
                                    m.prepared_on] if x)
    with matplotlib.rc_context({"pdf.fonttype": 42, "font.family": "DejaVu Sans"}), PdfPages(buf) as pdf:
        d = pdf.infodict()
        d["Title"], d["Subject"] = f"{m.drug}: launch analogs and uptake trajectory", f"Scenario {m.scenario}"
        w = _Writer(pdf, footer)

        w.text(f"{m.drug}: launch analogs and uptake trajectory", size=17, weight="bold", gap=0.04)
        by = " · ".join(x for x in [f"Prepared by {m.prepared_by}" if m.prepared_by else "", m.prepared_on,
                                     m.data_label] if x)
        w.text(by, size=8.5, color=MUTED, gap=0.06)
        w.text("How fast a launch like this one has reached its peak, from comparable past launches (Medicaid "
               "prescriptions). Illustrative: it shows how the analog work feeds a forecast and isn't one.",
               size=9, color=MUTED, gap=0.05)
        w.rule()

        w.heading("Read before using")
        for c in list(m.caveats) + [evaluation_note(m.use_evidence)]:
            w.text(f"• {c}", size=8.3, gap=0.02)

        w.heading("The drug")
        for label, value in m.profile:
            if value not in (None, ""):
                w.need(0.2)
                y0 = w.y
                w.text(label, size=8.5, color=MUTED)
                w.y = y0
                w.text(value, size=8.5, indent=1.6)

        w.heading("Uptake curve")
        # The caveats now come first, so a long drug profile can leave too little room: shrink the chart (not below
        # 2.4 in) rather than leave the year table alone on page 2. 1.35 in = its caption and the table.
        w.chart(m, height=max(2.4, min(3.3, w.y - (MARGIN + 0.2) - 0.1 - 1.35)))
        w.text("Teal: similarity-weighted average of the confirmed analogs; shaded: their range; grey: each analog; "
               "dashed: the typical drug (median of every usable analog in the route group). Where an analog has no "
               "data for a quarter, the average uses those that do.", size=7.5, color=MUTED, gap=0.08)
        glance_rows(w, m)

        w.new_page()
        w.heading(f"Analog set ({len(m.confirmed)} confirmed)")
        w.row(["Analog", (">", "Similarity"), (">", "Weight"), "", "Launched"], [0, 2.4, 3.1, 3.2, 3.6],
              weight="bold", color=MUTED)
        for r in m.confirmed.itertuples(index=False):
            w.row([f"#{int(r.rank)} {r.drug_name}", (">", f"{r.similarity:.2f}"), (">", f"{r.weight:.2f}"), "",
                   r.launch or ""], [0, 2.4, 3.1, 3.2, 3.6])
            for point in (r.alike or [])[:3]:
                w.text(f"• {point}", size=7.8, color=MUTED, indent=0.2)
            w.y -= 0.03
        if m.upper_bound:
            w.text(f"Peak not reached yet for {', '.join(m.upper_bound)}: their share of peak, and the curve where "
                   "they count, are upper bounds (≤).", size=7.8, color=MUTED, gap=0.04)

        if len(m.rejected):
            w.heading("Considered and rejected")
            for r in m.rejected.itertuples(index=False):
                w.text(f"#{int(r.rank)} {r.drug_name}: {r.reason}", size=8.5)

        w.heading("Label evidence (approved)")
        if m.evidence:
            for drug, fld, value, quote, url in m.evidence:
                w.text(f"{drug} · {fld}: {value}", size=8.5, weight="bold")
                if quote:
                    w.text(f"“{quote}”", size=8, color=INK, indent=0.2, style="italic")
                if url:
                    w.text(url, size=7, color=ACCENT, indent=0.2, url=url)
                w.y -= 0.04
        else:
            w.text("No approved label reads for these analogs yet: they were matched on indication text and class only.",
                   size=8.5, color=MUTED)

        w.close()
    return buf.getvalue()


def glance_rows(w, m):
    u = m.curve.set_index("quarter")
    t = m.typical.set_index("quarter")
    xs = [0, 2.2, 3.7, 4.9, 5.8]
    w.row(["", (">", f"{m.drug}"), (">", "Range of analogs"), (">", "Typical drug"), (">", "Analogs")], xs,
          weight="bold", color=MUTED)
    for q, label in YEARS.items():
        r = u.loc[q] if q in u.index else None
        if r is None or pd.isna(r.weighted_share_of_peak):
            continue
        w.row([f"{label} (Q{q})", (">", share(r.weighted_share_of_peak, r.n_upper_bound > 0)),
               (">", f"{r.band_min:.2f}–{r.band_max:.2f}"), (">", share(t.typical_share_of_peak.get(q))),
               (">", int(r.n_analogs))], xs)
