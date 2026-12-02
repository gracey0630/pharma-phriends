"""The app's shared look: one stylesheet and the few components every page uses, so a value, a status or a quote
looks the same on every screen. Colours and type are set in .streamlit/config.toml; this adds what the theme can't
(source excerpts, fact lists, score bars, tabular figures, selection colour).

Design system: analog_finder/docs/components/app.md
"""
import html
import math

import streamlit as st

from analog_finder.research import review

INK, MUTED, LINE, TINT, ACCENT = "#17262B", "#5B6B70", "#D3DCDF", "#EEF2F3", "#0B6E80"
GREEN, AMBER, RED, VIOLET = "#1E7A4C", "#A35A08", "#B42318", "#5B4C9A"

CSS = f"""
<style>
:root {{
  --af-ink: {INK}; --af-muted: {MUTED}; --af-line: {LINE}; --af-tint: {TINT}; --af-accent: {ACCENT};
  --af-green: {GREEN}; --af-amber: {AMBER}; --af-red: {RED};
}}
::selection {{ background: rgba(11, 110, 128, .2); }}
html {{ scrollbar-color: #C3CED2 transparent; }}
[data-testid="stMain"] {{ font-variant-numeric: tabular-nums; }}
[data-testid="stMainBlockContainer"] {{ max-width: 1360px; }}
[data-testid="stHeading"] h1 {{ letter-spacing: -0.01em; }}
[data-testid="stMain"] hr {{ margin: 0.6rem 0; }}
a:focus-visible, button:focus-visible {{ outline: 2px solid var(--af-accent); outline-offset: 2px; }}
.af-lede {{ color: var(--af-muted); max-width: 72ch; margin: -0.35rem 0 0.25rem; line-height: 1.5; }}
.af-id {{ font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: 0.8rem; color: var(--af-muted); }}
.af-muted {{ color: var(--af-muted); }}
.af-value {{ font-size: 1.3rem; font-weight: 600; line-height: 1.3; margin: 0.1rem 0 0.15rem; }}

/* A quote from a source document: square corners and a serif, like the label it came from. */
.af-excerpt {{ border: 1px solid var(--af-line); border-radius: 2px; background: #fff; margin: 0.25rem 0 0.5rem; }}
.af-excerpt-src {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.25rem 1rem;
  padding: 0.4rem 0.8rem; background: #F5F7F8; border-bottom: 1px solid var(--af-line);
  font-size: 0.8rem; color: var(--af-muted); }}
.af-excerpt-src a {{ color: var(--af-accent); text-decoration: none; }}
.af-excerpt-src a:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
.af-excerpt blockquote {{ margin: 0; padding: 0.75rem 0.9rem 0.85rem; border: 0;
  font-family: "IBM Plex Serif", Georgia, serif; font-size: 0.98rem; line-height: 1.55; color: var(--af-ink);
  max-width: 76ch; }}

/* Label / value pairs. */
.stHtml dl.af-facts {{ display: grid; grid-template-columns: minmax(8rem, max-content) 1fr;
  gap: 0.45rem 1.5rem; margin: 0; padding: 0; }}
.af-facts dt {{ color: var(--af-muted); font-size: 0.87rem; padding-top: 0.05rem; }}
.af-facts dd {{ margin: 0; line-height: 1.45; }}

/* Per-feature score breakdown. */
.af-bars {{ display: grid; grid-template-columns: minmax(7.5rem, max-content) minmax(5rem, 1fr) 2.75rem 4.25rem;
  align-items: center; gap: 0.4rem 0.75rem; font-size: 0.86rem; }}
.af-bar {{ height: 0.45rem; background: var(--af-tint); border-radius: 999px; overflow: hidden; }}
.af-bar > span {{ display: block; height: 100%; background: var(--af-accent); border-radius: 999px; }}
.af-num {{ text-align: right; }}
.af-off {{ color: var(--af-muted); }}

/* Alike / different lists on a candidate card. */
.stHtml ul.af-pointlist {{ margin: 0.15rem 0 0; padding-left: 1.1rem; line-height: 1.45; }}
.af-pointlist li {{ margin: 0.15rem 0; }}
.af-pointlist li::marker {{ color: var(--af-muted); }}
.af-pointlist.af-small {{ font-size: 0.87rem; color: #3F5257; line-height: 1.45; }}
.af-label {{ font-size: 0.8rem; font-weight: 600; color: var(--af-muted); margin: 0.25rem 0 0.1rem; }}

/* Small read-only tables (key quarters, Bass fits): rules between rows, figures right-aligned. */
.stHtml table.af-table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; margin: 0; }}
.af-table th {{ font-weight: 500; color: var(--af-muted); font-size: 0.8rem; text-align: left;
  padding: 0.3rem 0.5rem; border-bottom: 1px solid var(--af-line); }}
.af-table td {{ padding: 0.45rem 0.5rem; border-bottom: 1px solid #E6ECEE; }}
.af-table tr:last-child td {{ border-bottom: 0; }}
.af-table th:first-child, .af-table td:first-child {{ padding-left: 0; }}
.af-table th.af-num {{ text-align: right; }}

/* A side panel that stays in view while a long list scrolls past it. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-sticky"]) {{ position: sticky; top: 3.75rem; }}

/* Rows of the overview's work list: a rule between rows, not a box around each. */
[class*="st-key-step-"]:not(.st-key-step-1) {{ border-top: 1px solid var(--af-line); padding-top: 0.9rem; }}
.af-step-title {{ font-weight: 600; margin: 0 0 0.1rem; }}
.af-step-body {{ color: var(--af-ink); margin: 0; line-height: 1.5; }}
.af-step-note {{ color: var(--af-muted); font-size: 0.87rem; margin: 0.15rem 0 0; }}
</style>
"""


def esc(text):
    """Text as HTML: source text is shown as written, never as markup."""
    return html.escape("" if text is None else str(text))


def style():
    """The stylesheet; call once per run (Home.py does, and each page for when it runs on its own)."""
    st.html(CSS)


def header(title, lede=None):
    st.title(title, anchor=False)
    if lede:
        st.html(f'<p class="af-lede">{lede}</p>')


def excerpt(quote, source, url=None, meta=None, list_breaks=False):
    """A quote from a source document with its source line: the app's one signature element.

    list_breaks: start each inline list item (" - ", as the indication text stores the label's bullets) on its own
    line. The words are unchanged. Only an http(s) url becomes a link (review.link), so a hand-typed one can't
    break the page or run script."""
    url = review.link(url)
    link = f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(source)}</a>' if url else esc(source)
    right = f"<span>{esc(meta)}</span>" if meta else ""
    text = esc(quote)
    if list_breaks:
        text = text.replace(" - ", "<br>- ")
    st.html(f'<figure class="af-excerpt" style="margin:0"><div class="af-excerpt-src"><span>{link}</span>{right}</div>'
            f"<blockquote>{text}</blockquote></figure>")


def facts(pairs):
    """A definition list from (label, value) pairs; values may hold HTML that was escaped by the caller."""
    rows = "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in pairs if v not in (None, ""))
    st.html(f'<dl class="af-facts">{rows}</dl>')


def score_bars(breakdown, labels, unscored=()):
    """The per-feature breakdown of a similarity score ({feature: {score, weight}}, as on a summary card): bar =
    feature score, then score and weight. Weighted features that weren't scored are listed after, without a bar."""
    def label(f):
        text = labels.get(f, f)
        return text[:1].upper() + text[1:]
    cells = []
    for f, v in breakdown.items():
        pct = max(0.0, min(1.0, v["score"])) * 100
        cells.append(f'<span>{esc(label(f))}</span>'
                     f'<span class="af-bar"><span style="width:{pct:.0f}%"></span></span>'
                     f'<span class="af-num">{v["score"]:.2f}</span>'
                     f'<span class="af-num af-off">× {v["weight"]:g}</span>')
    for f in unscored:
        cells.append(f'<span class="af-off">{esc(label(f))}</span><span class="af-off" style="grid-column: span 3">'
                     "not scored</span>")
    st.html(f'<div class="af-bars">{"".join(cells)}</div>')


def points(label, items, small=False):
    """A short bulleted list, with a small label above it when one is given; small: muted secondary text."""
    if items:
        lis = "".join(f"<li>{esc(x)}</li>" for x in items)
        head = f'<div class="af-label">{esc(label)}</div>' if label else ""
        st.html(f'{head}<ul class="af-pointlist{" af-small" if small else ""}">{lis}</ul>')


# --- status badges ----------------------------------------------------------------------------------------------

REVIEW_STATUS = {"waiting": ("Waiting", "orange", ":material/schedule:"),
                 "approved": ("Approved", "green", ":material/check:"),
                 "rejected": ("Rejected", "red", ":material/close:")}
QUOTE_CHECK = {"verbatim": ("Quote verbatim", "green", ":material/check:"),
               "partial": ("Quote partial", "orange", ":material/rule:"),
               "not_checked": ("Quote not checked", "gray", ":material/remove:"),
               "": ("Quote not checked", "gray", ":material/remove:")}
DECISION = {"shown": ("To decide", "orange", ":material/schedule:"),
            "confirmed": ("Confirmed", "green", ":material/check:"),
            "rejected": ("Rejected", "red", ":material/close:")}


def badge(kind, key, where=st):
    label, color, icon = kind.get(key, (str(key).replace("_", " ").capitalize(), "gray", None))
    where.badge(label, color=color, icon=icon)


def share(value, bounded=False):
    """A share of peak as text: '0.48', or '≤ 0.48' when it's an upper bound; '' for no value."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return f"{'≤ ' if bounded else ''}{value:.2f}"
