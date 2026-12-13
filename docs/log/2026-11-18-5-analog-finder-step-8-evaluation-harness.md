# 2026-11-18: Analog Finder step 8, evaluation harness

Grace, `gy/step-08-09`

`analog_explorer/evaluate.py` (`python -m analog_explorer.evaluate`): leave-one-out over 258 usable analogs, TF-IDF hybrid and structured only vs the all-analog and ATC 4 medians, all within the held-out analog's route group; spec `evaluate.md`. First result: nothing beats the typical-drug guess (hybrid 0.173, structured 0.181, ATC 4 0.174, all-analog 0.169; the last is the measuring-tool check vs the EDA's 0.18). Weights unchanged. 9 new tests (164).
