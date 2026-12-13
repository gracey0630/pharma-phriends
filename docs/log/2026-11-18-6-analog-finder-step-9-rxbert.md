# 2026-11-18: Analog Finder step 9, RxBERT

Grace, `gy/step-08-09`; steps 8 and 9 on one branch to close Phase B

`RxBertEmbedder` in `embed.py` (`seldas/rxbert-v1`; mean pooling, 128 tokens, centered on the candidates' mean; cached); torch 2.15.0 and transformers 5.23.0 pinned. License: none stated, used on the reasoning in decisions.md. `python -m analog_explorer.evaluate --embedders tfidf rxbert`: RxBERT hybrid 0.177 vs TF-IDF 0.173 (paired −0.002, interval spans 0), short of the margin, so TF-IDF stays the default. The finder core (Phase B) is done. 169 tests.
