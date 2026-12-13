# 2026-12-13: The tool is "Analog Explorer" on screen and in the docs; memo edits

Christina (with Claude Code), `jm/final-deliverables` (PR #37)

- **Name:** the tool is **Analog Explorer** (the slides' and the Lucid diagram's name); where the docs name Stage 2 it's **the Analog Recommender**. Changed: the browser tab, the sign-in heading, the sidebar logo (wordmark redrawn in IBM Plex Sans SemiBold 19 px, as before), the header of drugs saved from the app, the README title, current docs, specs, docstrings and comments.
- **Not changed:** the code keeps its name: the `analog_finder/` folder and every command (`python -m analog_finder.finder`, `streamlit run analog_finder/app/Home.py`, ...). `decisions.md`, `docs/log/` and dated changelog rows keep "Analog Finder" as written then. Renaming the folder is possible (about 360 references in 107 files) but collides with every open branch; if the team wants it, do it as one PR when nothing else is open.
- Drugs saved from the app before the rename still count as made in the app: `drugs.made_in_app` reads the `saved_in_app` key, not the header line.
- **Executive memo** (team write-up, re-exported): the name; the comparison summary is displayed (template cards), not written by an agent; the curve has "a range from the analogs", not a confidence band; the ceiling limitation says market sizing is a separate input out of scope; added the AI second opinion (Approach; on Torevia 4 of the top 5, 8 of the top 10, Nuplazid 3rd to 6th) and step 15 (label facts didn't measurably change accuracy on 44 launches).

554 tests pass offline; the notebook matches 47 of 47 checks.
