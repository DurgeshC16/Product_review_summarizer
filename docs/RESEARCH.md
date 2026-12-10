# Research methodology

## Literature

- MeanSum studies unsupervised abstractive summarization from sets of reviews. FewSum studies how reference summaries improve opinion summarization with small labelled samples. These studies motivate baselines for opinion coverage and minority mentions. [Chu and Liu](https://proceedings.mlr.press/v97/chu19b.html), [Bražinskas et al.](https://aclanthology.org/2020.emnlp-main.337/)
- Ott et al. study elicited deceptive hotel opinions. He et al. study observed purchases of Amazon reviews at the product level. Their designs supply different label meanings and units of evaluation. [Ott et al.](https://aclanthology.org/P11-1032/), [He et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC9704690/)
- GraphSAGE aggregates neighborhoods to represent unseen nodes. CARE-GNN addresses unreliable relations in graph-based fraud detection. Calibrated probabilities need validation even when discrimination is good. [Hamilton et al.](https://arxiv.org/abs/1706.02216), [Dou et al.](https://arxiv.org/abs/2008.08692), [Guo et al.](https://proceedings.mlr.press/v70/guo17a.html)
- MAMS isolates cases with multiple, differing aspect polarities. SemEval 2016 Task 5 provides cross-domain and cross-language task definitions. XLM-R provides a multilingual encoder candidate. [Jiang et al.](https://aclanthology.org/D19-1654/), [Pontiki et al.](https://aclanthology.org/S16-1002/), [Conneau et al.](https://arxiv.org/abs/1911.02116)
- Multilingual E5 and BGE-M3 motivate stronger embedding comparisons. ALCE motivates assessing citation correctness and completeness alongside text similarity. [E5](https://arxiv.org/abs/2402.05672), [BGE-M3](https://arxiv.org/abs/2402.03216), [Gao et al.](https://aclanthology.org/2023.emnlp-main.398/)
- Robust statistics motivates comparing bounded weighting with trimming, medians and other estimators under contamination. Weighted effective sample sizes depend on assumptions about the sample and weights. [Hampel](https://doi.org/10.1080/01621459.1974.10482962), [effective sample size discussion](https://academic.oup.com/jssam/article/11/4/829/7198195)

## Paper methodology draft

The unit of analysis is a source-preserving product variant snapshot. We analyze the complete rated corpus separately from the subset selected for evidence. We use product-local sparse retrieval, optional normalized dense embeddings, reciprocal rank fusion and a token overlap penalty to reduce repetitive evidence. Aspect summaries aggregate review-level rule predictions tied to exact review spans. Statistical fields are computed deterministically. An optional language model selects evidence identifiers from a fixed candidate set. Its output is constrained and verified before rendering.

For controlled manipulation experiments, we generate review cohorts with varying prevalence, direction, duplication, coordination and missing metadata. We split entire cohorts with fixed seeds and check reviewer, product, review and text separation. We train XGBoost component models on training examples and the missingness-aware logistic fusion on validation predictions. We report the performance of isolated models, simple averaging and learned fusion on held-out cohorts. For the temporal graph experiment, we only aggregate prior-day edges when classifying the current event. We compare separate reviewer and product mean aggregations with Louvain density and product-degree baselines on the same graph-covered test records.

To estimate a rating, we bound how far a review's contribution can move, shrink weighting for small covered samples, and abstain when scored coverage is insufficient. The approximate conditional interval describes variation in observed ratings under fixed weights. It excludes missing-marketplace uncertainty, label uncertainty and dependence induced by coordination. We report error against known simulated clean averages, with raw means and medians as controls.

## Reproduce the experiments

For CPU-only Linux or Windows, install a compatible CPU torch build before the research requirements to avoid unnecessary GPU dependencies. Supply a trusted local safetensors checkpoint for embedding and transformer experiments.

~~~sh
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1
python -m pip install -r requirements-research.txt -r requirements-embeddings.txt
python -m eval.controlled --seed 2026
python -m eval.temporal_graph --seed 2026
python -m eval.retrieval_benchmark --model-path /path/to/minilm-snapshot --family minilm --revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41 --backend faiss
python -m eval.transformer --simulate --checkpoint /path/to/minilm-snapshot --revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41 --max-per-split 240 --max-tokens 64 --epochs 2 --batch-size 24
python -m eval.plot_reports
python -m eval.profile_api --reviews 2000 --runs 7
~~~

The supervised transformer runner accepts locally supplied JSONL via `--input`. Each record requires `review_id`, `product`, `cohort`, `text`, `label` and `label_provenance`. Supply stable mapped `reviewer_id` where available. Build cohorts that do not share reviewers, variants or duplicate text, and preserve label meanings by dataset. For aspect sentiment, use `--task aspect-sentiment` with an annotated `aspect` and one of negative, neutral, positive or mixed. Full fine-tuning is opt-in.

~~~sh
python -m eval.transformer --input data/labelled/approved-risk.jsonl --checkpoint /path/to/xlm-roberta-snapshot --revision PINNED_REVISION --finetune --device cuda --output data/experiments/xlmr-risk
~~~

## Research questions and next evaluation

- Test fusion calibration across missingness rates, languages and prevalence. Repeat with reviewer-, product- and time-isolated splits and confidence intervals over independent cohorts. The controlled run shows that ranking and calibration can move differently.
- Test temporal graph signal on independent historic events. Use a product-level benchmark for a product-level question and independently reviewed labels for review-level detection. Matched market activity and legitimate repeated buying warrant dedicated error analysis.
- Evaluate multilingual semantic coordination with bilingual annotations. Separate equivalent meaning, copied text and manipulation intent.
- Compare BM25, dense, hybrid, rerankers and deduplication using independent relevance judgements. Evaluate citation entailment and recall with manually annotated claims. Report per-language and minority-coverage metrics.
- Evaluate rating robustness with real timestamps, more realistic contamination, clean-product bias, robust estimators and empirical interval coverage.

These are candidate research directions. The experiments establish repeatable comparisons within their respective fixtures. Novelty, multilingual generalization and marketplace efficacy remain open.

## Reproduce the published-data benchmarks

Use the pinned multilingual E5-small repository revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`. The verified weights file SHA-256 was `1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477`. Keep the checkpoint outside version control. [Model card](https://huggingface.co/intfloat/multilingual-e5-small)

~~~sh
hf download intfloat/multilingual-e5-small config.json modules.json 1_Pooling/config.json sentence_bert_config.json sentencepiece.bpe.model special_tokens_map.json tokenizer.json tokenizer_config.json model.safetensors --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 --local-dir data/models/multilingual-e5-small
python -m eval.amazon_pilot --raw data/amazon/digital-music-10000.jsonl --model-path data/models/multilingual-e5-small --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3
python -m eval.public_aspects --input data/research/mams --model-path data/models/multilingual-e5-small --batch-size 48
~~~

The Amazon run requires the imported SQLite pilot from [data preparation](DATA.md). For MAMS, obtain train.xml, val.xml and test.xml from the authors' MAMS-ATSA raw directory, pinned at `cddcdb0f423b3fdb2c76b70744737abed3a00d17`, and place them in `data/research/mams/`. The benchmark checks term offsets and normalized data overlap and records file hashes. [MAMS source](https://github.com/siat-nlp/MAMS-for-ABSA/tree/cddcdb0f423b3fdb2c76b70744737abed3a00d17/data/MAMS-ATSA/raw)

For permitted offline use, download the Ott archive into ignored `data/research/ott/`. The verified archive SHA-256 was `e3a61b3709ccaca842aeec7f525e273988cf3b1bab35151712cf89759a6724fa`. The benchmark reads reviews directly from the archive and writes aggregate results. [Author source](https://myleott.com/op_spam_v1.4.zip), [dataset license](https://creativecommons.org/licenses/by-nc-sa/3.0/)

~~~sh
python -m eval.public_risk --archive data/research/ott/deceptive.zip --model-path data/models/multilingual-e5-small
~~~
