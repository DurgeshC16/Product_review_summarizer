# 04. Published-data benchmarks

[Reading order](00-READING-ORDER.md) · [Previous: controlled experiments](03-controlled-experiments.md) · [Next: production validation](05-production-validation.md)

Network access enabled a real Amazon Reviews 2023 pilot and separate supervised experiments on MAMS and Ott. The aggregate results and comparison figure landed in `4ef6a06`.

## Amazon Reviews 2023 pilot

A pinned 10,000-row Digital Music prefix yielded **9,997 reviews across 8,103 ASINs**. The importer omitted two records above the text limit and one empty review. The benchmark resolved 354 reviews to original record locators and verified five cited excerpts on a 30-review product.

The retrieval test used 75 title-derived queries from 25 product variants. The known-item judgments use source identity and collapse identical text. Titles can repeat text from their review, and this benchmark treats other relevant reviews as misses when their title source differs.

| Retriever | Recall@5 | MRR@5 | nDCG@5 |
| --- | ---: | ---: | ---: |
| BM25 | .5900 | .4649 | .4908 |
| Multilingual E5-small | .6933 | .5098 | .5474 |
| Hybrid with diversity | .7467 | .5451 | .5877 |

The published prefix is a historical sample. It carries neither independent relevance judgments nor manipulation labels. The pilot validates search and provenance on the collected sample. [Publisher](https://amazon-reviews-2023.github.io/), [manifest and result](results/amazon-pilot.json)

## MAMS aspect extraction and sentiment

MAMS supplied 4,297 training, 500 validation and 500 test sentences. The English restaurant test set held 1,336 annotated aspect terms.

| Task | Baseline | Trained model |
| --- | --- | --- |
| Exact aspect span extraction | Serving lexicon F1 .018 | Supervised token model F1 .715, precision .610, recall .863 |
| Polarity given an annotated span | Serving rules macro-F1 .358, accuracy .511 | Frozen E5-small with a linear head, macro-F1 .592, accuracy .606 |
| End-to-end exact span plus polarity | — | F1 .442, precision .377, recall .534 |

The benchmark tests annotated English restaurant reviews. The encoder is multilingual, and these measurements cover the English split only. [MAMS study](https://aclanthology.org/D19-1654/), [split hashes and confusion matrices](results/mams.json)

## Ott hotel deception

The verified author's release contained 1,600 reviews. Four normalized duplicates were removed from training. The official hotel-disjoint folds contained 956 training reviews from 12 hotels, 320 calibration reviews from four hotels and 320 test reviews from four hotels. The modelling used held-out calibration.

| Model | Average precision | Macro-F1 | Brier |
| --- | ---: | ---: | ---: |
| Training prevalence | .5000 | .3333 | .2500 |
| Calibrated character n-grams | .9534 | .8937 | .0828 |
| Calibrated frozen E5-small | .9091 | .8468 | .1179 |
| Equal-weight fusion | .9555 | .8812 | .0872 |

Fusion ranked examples slightly better. Character n-grams provided the best macro-F1 and lowest Brier score. The approximate hotel-bootstrap AP intervals were .934–.973 for character n-grams and .937–.978 for fusion, based on just four test hotels.

The corpus labels distinguish commissioned deceptive hotel text from platform-collected comparison reviews. Source-style differences can affect the scores. The archive declares CC BY-NC-SA 3.0 and this benchmark remains offline. Marketplace detection requires in-domain assessments. [Study](https://aclanthology.org/P11-1032/), [results by model and polarity](results/ott.json)

## Local provider and source validation

Local Ollama with llama3.2 selected evidence in both Amazon smoke requests. All six returned excerpts matched stored reviews and source references. The calls took 11.36 and 0.76 seconds, recording prompt/output token counts of 396/38 and 225/15. An additional live API check combined E5 hybrid retrieval with local Ollama, verified four excerpts from a 27-review variant, and took 17.65 seconds in that run. These are integration measurements from individual requests. [Ollama smoke](results/ollama-pilot.json), [published-data comparison figure](results/figures/published-pilots.svg)

[Dataset preparation](DATA.md) · [Benchmark commands and checkpoint revisions](RESEARCH.md)
