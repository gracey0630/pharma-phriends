"""The app's shared look: one stylesheet and the few components every page uses, so a value, a status or a quote
looks the same on every screen. Colours and type are set in .streamlit/config.toml; this adds what the theme can't
(source excerpts, fact lists, score bars, tabular figures, selection colour).

Design system: analog_explorer/docs/components/app.md
"""
import html
import math

import pandas

import streamlit as st

from analog_explorer.research import review

INK, MUTED, LINE, TINT, ACCENT = "#17262B", "#5B6B70", "#D3DCDF", "#EEF2F3", "#0B6E80"
GREEN, AMBER, RED, VIOLET = "#1E7A4C", "#A35A08", "#B42318", "#5B4C9A"
# One colour per confirmed analog on the curve chart, in confirmation order (so a colour stays with its analog when
# weights change). Checked like the dataviz palette rules: each neighbouring pair is >= 15 OKLab dE apart for normal
# vision and >= 8 under protan / deutan / tritan simulation, and each is >= 6 from the teal ACCENT (the weighted curve,
# which is also thicker). No green or aqua (too close to the teal under CVD). Analogs past the 5th are drawn in
# ANALOG_EXTRA, never a cycled hue; the legend, end labels and hover still name them.
ANALOG_COLORS = ["#257DE0", "#F47230", "#6A4CE2", "#F2A600", "#EC4647"]
ANALOG_EXTRA = "#93A6AC"
# The model's second opinion: a pale violet panel; rows tinted blue (model only), burgundy (score only), amber (moved)
SO_BG, SO_LINE, SO_MODEL, SO_SCORE, SO_MOVED = "#F4F2FA", "#DDD8EE", "#DDE7F7", "#F5E4E9", "#FBF1E4"
BURGUNDY = "#8E1B3F"   # the recommender's pick only (2026-12-12: was the teal ACCENT, too close to the AI's blue)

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
.af-excerpt-src a {{ color: var(--af-accent); font-weight: 500; text-decoration: underline;
  text-decoration-color: rgba(11, 110, 128, .35); text-underline-offset: 2px; }}
.af-excerpt-src a::after {{ content: " ↗"; }}
.af-excerpt-src a:hover {{ text-decoration-color: currentColor; }}

/* Who read a value and from where, next to the "Open source" button on the review page. */
.af-prov {{ font-size: 0.85rem; line-height: 1.35; color: var(--af-ink); }}
.af-prov-by {{ color: var(--af-muted); }}
.af-prov-by b {{ font-weight: 600; color: var(--af-ink); }}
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

/* Characteristics and their data: each similarity feature with the data its value came from. */
.af-chars td {{ vertical-align: top; }}
.af-chars .af-src {{ font-size: 0.84rem; line-height: 1.4; }}
.af-chars .af-src a {{ color: var(--af-accent); text-decoration: none; }}
.af-chars .af-src a:hover {{ text-decoration: underline; text-underline-offset: 2px; }}
.af-chars .af-src-detail {{ display: block; color: var(--af-muted); font-size: 0.78rem; }}
.af-chars details summary {{ cursor: pointer; color: var(--af-accent); font-size: 0.78rem; }}
.af-chars blockquote {{ margin: 0.3rem 0 0; padding: 0.4rem 0.6rem; border-left: 2px solid var(--af-line);
  font-family: "IBM Plex Serif", Georgia, serif; font-size: 0.86rem; line-height: 1.5; }}
.af-chars .af-bar {{ display: inline-block; width: 3.5rem; vertical-align: middle; margin-right: 0.35rem; }}
.af-chars .af-waiting {{ color: var(--af-amber); }}

/* A chart's reading key (ui.key): the term, then what it means, one line each. */
.stHtml dl.af-key {{ display: grid; grid-template-columns: max-content 1fr; gap: 0.3rem 1rem; margin: 0.1rem 0 0;
  font-size: 0.87rem; line-height: 1.45; max-width: 78ch; }}
.af-key dt {{ font-weight: 600; color: var(--af-ink); }}
.af-key dd {{ margin: 0; color: #3F5257; }}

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

/* A pick list: an st.radio in a container keyed picklist-*, drawn as rows. The label's ::after covers the whole row
   (the caption too), so a click anywhere opens it; the arrow keys move between rows. The picked row is tinted and
   bold, never only coloured. (Streamlit 1.67: radiogroup > option div > label[stRadioOption] + caption div.) */
[class*="st-key-picklist"] [data-testid="stElementContainer"], [class*="st-key-picklist"] [data-testid="stRadio"] {{
  width: 100% !important; }}
[class*="st-key-picklist"] [data-testid="stRadioGroup"] {{ gap: 0; flex-wrap: nowrap; width: 100%; }}
[class*="st-key-picklist"] [data-testid="stRadioGroup"] > div {{ position: relative; width: 100%; margin: 0;
  padding: 0.45rem 0.65rem; border-bottom: 1px solid #E6ECEE; border-radius: 4px; cursor: pointer; }}
[class*="st-key-picklist"] [data-testid="stRadioOption"] {{ width: 100%; cursor: pointer; }}
[class*="st-key-picklist"] [data-testid="stRadioOption"]::after {{ content: ""; position: absolute; inset: 0;
  z-index: 1; }}
[class*="st-key-picklist"] [data-testid="stRadioOption"] > div > div:not([data-testid]) {{ display: none; }}
[class*="st-key-picklist"] [data-testid="stRadioCaption"] {{ padding-left: 0; margin: 0.05rem 0 0; }}
[class*="st-key-picklist"] [data-testid="stRadioGroup"] > div:hover {{ background: var(--af-tint); }}
[class*="st-key-picklist"] [data-testid="stRadioGroup"] > div[data-selected="true"] {{
  background: rgba(11, 110, 128, .11); }}
[class*="st-key-picklist"] [data-testid="stRadioGroup"] > div[data-selected="true"] [data-testid="stRadioOption"] p {{
  font-weight: 600; }}
[class*="st-key-picklist"] [data-testid="stRadioGroup"] > div:has(input:focus-visible) {{
  outline: 2px solid var(--af-accent); outline-offset: -2px; }}

/* A side panel that stays in view while a long list scrolls past it. */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-sticky"]) {{ position: sticky; top: 3.75rem; }}

/* Rows of the overview's work list: a rule between rows, not a box around each. */
[class*="st-key-step-"]:not(.st-key-step-1) {{ border-top: 1px solid var(--af-line); padding-top: 0.9rem; }}
.af-step-title {{ font-weight: 600; margin: 0 0 0.1rem; }}
.af-step-body {{ color: var(--af-ink); margin: 0; line-height: 1.5; }}
.af-step-note {{ color: var(--af-muted); font-size: 0.87rem; margin: 0.15rem 0 0; }}

/* The AI's second opinion (llm_rank.md): an add-on, so its own pale violet ground. */
.st-key-second-opinion {{ background: {SO_BG}; border-color: {SO_LINE} !important; }}
.af-so-title {{ font-weight: 600; font-size: 1.05rem; margin: 0; }}
.af-so-meta {{ color: var(--af-muted); font-size: 0.87rem; margin: 0.1rem 0 0.5rem; line-height: 1.5; max-width: 90ch; }}
.af-so-stats {{ display: flex; flex-wrap: wrap; gap: 0.5rem 1.75rem; margin: 0 0 0.25rem; }}
.af-so-stats div {{ display: flex; flex-direction: column; }}
.af-so-stats b {{ font-size: 1.15rem; font-weight: 600; line-height: 1.2; }}
.af-so-stats span {{ font-size: 0.78rem; color: var(--af-muted); }}
.af-so-item {{ display: grid; grid-template-columns: 1fr; gap: 0.1rem; padding: 0.5rem 0.65rem;
  border-radius: 4px; margin: 0.15rem 0 0.4rem; line-height: 1.45; }}
.af-so-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0 0.75rem; }}
.af-so-name {{ font-weight: 600; }}
.af-so-ranks {{ color: #3F5257; font-size: 0.82rem; }}
.af-so-reason {{ font-size: 0.87rem; color: #3F5257; }}
.af-so-badge {{ display: inline-block; font-size: 0.75rem; font-weight: 600; padding: 0.05rem 0.5rem;
  border-radius: 999px; background: #FFFFFF; border: 1px solid currentColor; white-space: nowrap; }}
.af-so-line {{ font-size: 0.9rem; margin: 0.15rem 0 0.5rem; line-height: 1.6; }}
.af-so-model {{ background: {SO_MODEL}; }}
.af-so-score {{ background: {SO_SCORE}; }}
.af-so-moved {{ background: {SO_MOVED}; }}
.af-so-all summary {{ cursor: pointer; color: var(--af-accent); font-size: 0.87rem; margin: 0.4rem 0; }}
.af-so-all table.af-table td {{ vertical-align: top; }}
.af-so-all tr.af-so-model td {{ background: {SO_MODEL}; }}
.af-so-all tr.af-so-score td {{ background: {SO_SCORE}; }}
.af-so-all tr.af-so-moved td {{ background: {SO_MOVED}; }}
</style>
"""


# The "Demo data" badge's tooltip, the same on every page that shows it
DEMO_HELP = "A sandbox copy with a fixed set of label reads; the team's files aren't changed."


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


def reader_name(by):
    """The reader as shown: an agent's model name alone ('agent:gemini:gemini-4-hydrogen' -> 'gemini-4-hydrogen');
    the file keeps the full extracted_by."""
    return by.split(":")[-1] if by.startswith("agent:") else by


def provenance(source, by, when=None):
    """Two short lines: the source ('SEC filing · sec.gov'), then who read it ('Read by gemini-4-hydrogen on
    2026-11-19'); the reader's name is set apart, as the reviewer judges an agent's read differently from a person's."""
    who = f"<b>{esc(reader_name(by))}</b>" if by else "unknown"
    on = f" on {esc(when)}" if when else ""
    st.html(f'<div class="af-prov"><div>{esc(source)}</div><div class="af-prov-by">Read by {who}{on}</div></div>')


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


def characteristics(rows, target_name):
    """The similarity characteristics as a table (state.characteristics): the target's value, the analog's, how it
    scored, and the data the analog's value comes from, with its quote when it's a label read."""
    def cap(x):
        return x[:1].upper() + x[1:]
    body = []
    for r in rows:
        if r["score"] is None:
            scored = f'<span class="af-off">{"not counted" if r.get("note") else "not scored"}</span>'
        else:
            pct = max(0.0, min(1.0, r["score"])) * 100
            scored = (f'<span class="af-bar"><span style="width:{pct:.0f}%"></span></span>'
                      f'{r["score"]:.2f} <span class="af-off">× {r["weight"]:g}</span>')
        url = review.link(r["url"])
        src = f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(r["source"])}</a>' if url else esc(r["source"])
        detail = esc(r["detail"])
        if r["status"] == "waiting":
            detail = f'<span class="af-waiting">{detail}</span>'
        tags, words = review.split_tags(r["quote"])  # "[derived, verify each date] ..." -> the words, tags apart
        tagline = f'<span class="af-src-detail">{esc(", ".join(tags))}</span>' if tags else ""
        quote = (f'<details><summary>Quote</summary><blockquote>{esc(words)}</blockquote>{tagline}</details>'
                 if r["quote"] else "")
        analog = esc(r["analog"]) if r["analog"] != "none" else '<span class="af-off">none</span>'
        body.append(f'<tr><td>{esc(cap(r["label"]))}</td><td>{esc(r["target"]) or "<span class=af-off>none</span>"}'
                    f"</td><td>{analog}</td><td>{scored}</td>"
                    f'<td class="af-src">{src}<span class="af-src-detail">{detail}</span>{quote}</td></tr>')
    st.html('<table class="af-table af-chars"><tr><th>Characteristic</th>'
            f"<th>{esc(target_name)}</th><th>This analog</th><th>Score × weight</th><th>Data</th></tr>"
            f'{"".join(body)}</table>')


def key(pairs):
    """A chart's reading key: short (term, what it means) lines, as a compact grid."""
    rows = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in pairs)
    st.html(f'<dl class="af-key">{rows}</dl>')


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


# A quote's leading tag (review.split_tags) as a badge. "verify ..." asks the reviewer to do something, so it takes the
# accent, the colour kept for actions; the others describe the value and stay gray.
VERIFY_HELP = {"verify each date": "Each date comes from Drugs@FDA's approval history: open the source and check every "
                                   "one before you approve.",
               "verify": "Taken from a statement made before launch: check it against the source before you "
                         "approve."}


def tag_badge(tag, source_type="", where=st):
    t = str(tag).strip()
    low = t.lower()
    if low.startswith("verify"):
        where.badge(t[:1].upper() + t[1:], color="primary", icon=":material/task_alt:",
                    help=VERIFY_HELP.get(low, "Check this against the source before you approve."))
    elif low == "derived" and "derived" in str(source_type).lower():
        return  # the source badge already says "Derived from ..."
    else:
        where.badge(t[:1].upper() + t[1:], color="gray")


LABEL_GAP = 0.04  # share of peak between two line-end names: about one 11 px line on the curve page's 420 px chart


def spread(v, gap=LABEL_GAP):
    """Label heights for line ends in one quarter: as close to each line as they can be, at least gap apart, within
    0-1. Keeps the order of the lines."""
    order = v.sort_values().index
    y = v.loc[order].tolist()
    for i in range(1, len(y)):
        y[i] = max(y[i], y[i - 1] + gap)
    top = 1.0
    for i in reversed(range(len(y))):  # pushed above the axis: come back down, keeping the gaps
        y[i] = min(y[i], top)
        top = y[i] - gap
    return pandas.Series(y, index=order).reindex(v.index)


def share(value, bounded=False):
    """A share of peak as text: '0.48', or '≤ 0.48' when it's an upper bound; '' for no value."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return f"{'≤ ' if bounded else ''}{value:.2f}"


# --- the AI's second opinion (llm_rank.md); on screen: "AI" for the model, "recommender" for the score ---------------

# kind -> (row class, words, line colour). Words everywhere (cards, table, chart legend), so colour is never the only
# signal; no symbols: + / \u25b2 / \u25bc / \u2212 read as expand and collapse controls (2026-12-11, 2026-12-12). Lines:
# gray agrees, amber moved, blue AI only, burgundy recommender only (the row tints' strong forms).
SO_KINDS = {"model only": ("af-so-model", "AI's pick only", "#257DE0"),
            "moved up": ("af-so-moved", "AI ranks it higher", AMBER),
            "moved down": ("af-so-moved", "AI ranks it lower", AMBER),
            "score only": ("af-so-score", "recommender's pick only", BURGUNDY),
            "agrees": ("", "within 2 places", "#93A6AC")}


def _rank(r):
    return "\u2013" if pandas.isna(r) else f"#{int(r)}"


def so_stats(summary):
    """The comparison in three figures: the two top lists' overlap and the rank correlation."""
    rho = "n/a" if summary["spearman"] is None else f"{summary['spearman']:+.2f}"
    cells = [(f"{summary['overlap_top_k']} / {summary['top_k']}", f"in both top {summary['top_k']}s"),
             (f"{summary['overlap_top_n']} / {summary['n']}", f"in both top {summary['n']}s"),
             (rho, "rank correlation of the AI's picks")]
    return ('<div class="af-so-stats">' + "".join(f"<div><b>{esc(v)}</b><span>{esc(k)}</span></div>"
                                                  for v, k in cells) + "</div>")


ROW_PX = 38   # the slope chart's height per rank: room for 14 px names without crowding (2026-12-10: was 24)


def rank_chart(table, names, n):
    """The two rankings as a slope chart, the full width of the panel: the recommender's top n on the left, the AI's
    on the right, a line joining each analog (colour and dash by kind; hover for both ranks and the AI's reason). An analog in only one top n
    leaves the other side from a row below #n. table: llm_rank.compare's."""
    import altair as alt
    out = n + 1.6
    rows = []
    for r in table.itertuples(index=False):
        _, words, _ = SO_KINDS[r.kind]
        name = names.get(r.analog_id, r.analog_id)
        model = None if pandas.isna(r.model_rank) else int(r.model_rank)
        common = {"analog": name, "how": words[:1].upper() + words[1:], "rec": _rank(r.score_rank),
                  "ai": f"#{model}" if model else f"not in its top {n}", "reason": r.reason or "",
                  "similarity": round(float(r.similarity), 2)}
        rows.append({**common, "side": 0, "y": int(r.score_rank) if r.score_rank <= n else out,
                     "label": f"#{int(r.score_rank)}  {name}" if r.score_rank <= n else ""})
        rows.append({**common, "side": 1, "y": model or out, "label": f"{name}  #{model}" if model else ""})
    df = pandas.DataFrame(rows)
    order = [k for k in SO_KINDS if k in set(table.kind)]
    hows = [SO_KINDS[k][1][:1].upper() + SO_KINDS[k][1][1:] for k in order]
    legend = alt.Legend(title=None, orient="bottom", direction="horizontal", columns=4, symbolType="stroke",
                        symbolStrokeWidth=3, symbolSize=300, labelFontSize=13, labelColor="#3F5257",
                        columnPadding=24, padding=12)
    scale = alt.Scale(domain=hows, range=[SO_KINDS[k][2] for k in order])
    color = alt.Color("how:N", scale=scale, legend=legend)
    dash = alt.StrokeDash("how:N", scale=alt.Scale(domain=hows, range=[[4, 3] if k in ("model only", "score only")
                                                                       else [1, 0] for k in order]), legend=legend)
    x = alt.X("side:Q", scale=alt.Scale(domain=[-0.8, 1.8]), axis=None)
    y = alt.Y("y:Q", scale=alt.Scale(domain=[out + 0.6, -0.4]), axis=None)
    hover = alt.selection_point(name="so_hover", fields=["analog"], on="pointerover", clear="pointerout")
    faded = alt.condition(hover, alt.value(1), alt.value(0.18))
    tip = [alt.Tooltip("analog:N", title="Analog"), alt.Tooltip("how:N", title="How"),
           alt.Tooltip("rec:N", title="Recommender"), alt.Tooltip("ai:N", title="AI"),
           alt.Tooltip("similarity:Q", title="Similarity", format=".2f"), alt.Tooltip("reason:N", title="AI's reason")]
    base = alt.Chart(df)
    lines = base.mark_line(strokeWidth=2.75).encode(x=x, y=y, detail="analog:N", color=color, strokeDash=dash,
                                                     opacity=faded)
    dots = base.mark_circle(size=90).encode(x=x, y=y, color=alt.Color("how:N", scale=scale, legend=None),
                                            opacity=faded, tooltip=tip)
    hit = base.mark_line(strokeWidth=16, opacity=0.001).encode(x=x, y=y, detail="analog:N",
                                                               tooltip=tip).add_params(hover)
    text = base.transform_filter(alt.datum.label != "")
    left = text.transform_filter(alt.datum.side == 0).mark_text(align="right", dx=-12, fontSize=14,
                                                                color=INK).encode(x=x, y=y, text="label:N",
                                                                                   opacity=faded)
    right = text.transform_filter(alt.datum.side == 1).mark_text(align="left", dx=12, fontSize=14,
                                                                 color=INK).encode(x=x, y=y, text="label:N",
                                                                                    opacity=faded)
    marks = pandas.DataFrame({"side": [0, 1], "y": [-0.4, -0.4], "label": ["Recommender", "AI"]})
    heads = alt.Chart(marks).mark_text(fontSize=13, fontWeight=600, color=MUTED, baseline="top").encode(
        x=x, y=y, text="label:N")
    below = []
    if (df.side.eq(0) & df.y.eq(out)).any():
        below.append({"side": 0, "y": out, "label": f"below #{n}"})
    if (df.side.eq(1) & df.y.eq(out)).any():
        below.append({"side": 1, "y": out, "label": "not picked"})
    layers = [lines, dots, left, right, heads]
    if below:
        layers.append(alt.Chart(pandas.DataFrame(below)).mark_text(fontSize=13, fontStyle="italic", color=MUTED,
                                                                   align="center", dy=18).encode(x=x, y=y,
                                                                                                 text="label:N"))
    return alt.layer(*layers, hit).properties(height=int(ROW_PX * (n + 3)), background="transparent").configure_view(
        strokeWidth=0)


def so_card(r, names):
    """One difference as a card: the analog, both ranks, a badge saying how they differ (in words, so colour is never
    the only signal) and the AI's reason."""
    cls, words, colour = SO_KINDS[r.kind]
    ranks = f"recommender {_rank(r.score_rank)} \u2192 AI {_rank(r.model_rank)}"
    return (f'<div class="af-so-item {cls}"><div class="af-so-head"><span class="af-so-name">'
            f'{esc(names.get(r.analog_id, r.analog_id))}</span><span class="af-so-ranks">{ranks} '
            f'<span class="af-so-badge" style="color:{colour}">{esc(words)}</span></span></div>'
            f'<div class="af-so-reason">{esc(r.reason)}</div></div>')


def so_details_label(table, n):
    """The Details disclosure's label: what it holds, so the forecaster can tell whether it's worth opening."""
    counts = [(table.kind == "model only").sum(), table.kind.isin(["moved up", "moved down"]).sum(),
              (table.kind == "score only").sum()]
    parts = [f"{c} {w}" for c, w in zip(counts, ["the AI would add", "ranked differently", f"not in its top {n}"])
             if c]
    return "Details: " + (" \u00b7 ".join(parts) if parts else "no differences") + ", and the full table"


def second_opinion(table, names, n, add_cards=True):
    """HTML for where the two rankings differ, grouped: what the AI would add, what it ranks differently (each with
    its reason in full), the recommender's picks it left out and what both rank alike (one line each), then the full
    side-by-side table behind a disclosure. table: llm_rank.compare's, in ranking order. add_cards=False leaves out
    "The AI would add", for a page that draws those cards itself (with a button each, views/finder.py)."""
    out = []
    groups = [("The AI would add", table[table.kind == "model only"]) if add_cards else ("", table.iloc[:0]),
              ("Ranked differently", table[table.kind.isin(["moved up", "moved down"])])]
    for title, rows in groups:
        if len(rows):
            out.append(f'<div class="af-label">{esc(title)} ({len(rows)})</div>')
            out += [so_card(r, names) for r in rows.itertuples(index=False)]
    left_out = table[table.kind == "score only"].sort_values("score_rank")
    if len(left_out):
        out.append(f'<div class="af-label">Not in the AI\'s top {n} ({len(left_out)})</div><p class="af-so-line">'
                   + " \u00b7 ".join(f"{esc(names.get(a, a))} <span class=\"af-muted\">{_rank(s)}</span>"
                                    for a, s in zip(left_out.analog_id, left_out.score_rank))
                   + ' <span class="af-muted">(recommender\'s ranks)</span></p>')
    agree = table[table.kind == "agrees"].sort_values("score_rank")
    if len(agree):
        out.append(f'<div class="af-label">Both rank alike ({len(agree)})</div><p class="af-so-line">'
                   + " \u00b7 ".join(f"{esc(names.get(a, a))} <span class=\"af-muted\">{_rank(s)} / {_rank(m)}</span>"
                                    for a, s, m in zip(agree.analog_id, agree.score_rank, agree.model_rank))
                   + ' <span class="af-muted">(recommender / AI)</span></p>')
    if not len(table[table.kind != "agrees"]):
        out.insert(0, '<p class="af-so-line">No differences: both top lists hold the same analogs, within 2 '
                      "places.</p>")
    body = "".join(
        f'<tr class="{SO_KINDS[r.kind][0]}"><td>{esc(SO_KINDS[r.kind][1][:1].upper() + SO_KINDS[r.kind][1][1:])}</td>'
        f"<td>{esc(names.get(r.analog_id, r.analog_id))}</td><td class=\"af-num\">{_rank(r.score_rank)}</td>"
        f'<td class="af-num">{_rank(r.model_rank)}</td><td class="af-num">{r.similarity:.2f}</td>'
        f"<td>{esc(r.reason)}</td></tr>"
        for r in table.itertuples(index=False))
    out.append(f'<details class="af-so-all"><summary>Full side-by-side table ({len(table)} rows)</summary>'
               '<table class="af-table"><tr><th>How</th><th>Analog</th><th class="af-num">Recommender</th>'
               '<th class="af-num">AI</th><th class="af-num">Similarity</th><th>AI\'s reason</th></tr>'
               f"{body}</table></details>")
    return "".join(out)
