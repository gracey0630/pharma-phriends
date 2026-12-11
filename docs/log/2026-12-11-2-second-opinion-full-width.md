# 2026-12-11: The AI second opinion spans the page

Gabrielle (with Claude Code), `main`

On Find analogs the second-opinion panel sat in the left column, about 600 px wide beside the analog set: the chart's legend was cut off ("Within 2 place…") and each reason in the differences and the side-by-side table wrapped to three lines. It now sits above both columns, across the full page width (about 970 px at a 1440 px window): the legend fits and reasons take a line or two. Only its place changed (`views/finder.py`); spec `app.md`. Nothing inside the panel scrolls since 2026-12-10, so an app showing a scrollbar there was started before that: restart it.

Checked in the browser with a made-up AI ranking (FakeLLM fixture, no Gemini call); 531 tests pass.
