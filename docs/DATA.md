# Data preparation and dataset cards

## Input contract

CSV headers and JSONL objects use the same review schema. Each upload is associated with one product variant. Research adapters can write batches across multiple variants.

| Field | Rule |
| --- | --- |
| `text` | Required source review text, up to 12,000 characters |
| `review_id` | Optional original review ID. The canonical database stores a hashed ID and a source-local locator |
| `reviewer_id` | Optional stable source account identifier. The corpus stores a keyed pseudonym. Browser capture supplies none |
| `rating` | Optional numeric value on the 1–5 scale |
| `timestamp` | Optional ISO 8601 instant with explicit time zone. Converted to UTC |
| `language` | Optional source language tag. Without a supplied tag, available detection is used or the language is `und` |
| `helpful_votes` | Optional nonnegative count |
| `verified_purchase` | Optional boolean. Absence is preserved |
| `locator`, `url` | Optional original record locator and credential-free HTTPS source link |

For automatic language tagging, install `langid==1.1.6` in the serving environment. Preserve supplied language tags for Hindi, Marathi and code-mixed research samples. The default script check identifies Devanagari and mixed-script text, with `und` when a reliable language tag is unavailable.

Canonical product identifiers use `platform:market:identifier`. Amazon uses the individual ASIN. Amazon Reviews 2023 has its own collection namespace because its records lack a verified storefront market for every row. The importer never substitutes a parent ASIN for a missing variant ASIN. Flipkart uses a product variant PID. Manual and research imports use an explicit collection market and identifier. The comparisons keep variants separate.

User provides source name and optionally a version and HTTPS source URL. CSV and JSONL supply file line locators by default. A link is a recorded source reference supplied by the source reader or by the user, with no independent verification through browser requests. Records keep collection time and original event time separately. Store input filenames or export versions as source names when importing multiple distinct files.

## Amazon Reviews 2023

Use the bounded prefix downloader for an initial, nonrepresentative pilot. It pins a release revision and records the downloaded SHA-256. The steps require permitted access and enough space for the stated byte budget.

~~~powershell
python -m eval.prepare_amazon --category Digital_Music --rows 2000 --output data/amazon/digital-music.jsonl
$manifest = Get-Content data/amazon/digital-music.jsonl.manifest.json | ConvertFrom-Json
python -m src.intelligence.ingestion data/amazon/digital-music.jsonl --category Digital_Music --source-url $manifest.source_url --source-revision $manifest.revision --sha256 $manifest.sha256 --limit 2000
~~~

For a permitted local raw JSONL or JSONL.gz archive, use the same importer with the corresponding source URL. `--start` and `--limit` select a stable window of original line numbers. `--asin` restricts processing within that window. If you downloaded different prefixes of the same source file, use the same verified upstream revision. Keep source archives, manifests with private paths, and the corpus database in local ignored `data/`.

Amazon Reviews 2023 provides product review text, ratings, user identifiers and related metadata. The publisher states it made the data available primarily for research and cannot assign a dataset license. Confirm usage rights before redistribution or production use. The review records lack independently adjudicated manipulation labels. [Dataset documentation](https://amazon-reviews-2023.github.io/), [license discussion](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/discussions/1).

A single excerpt from the publisher's Quick Start example was validated through normalization, persistent ingest, analysis and Q&A in ignored local storage. The analysis returned one recorded rating (3.0/5), insufficient coverage, and a source-linked excerpt. The raw category download remained blocked in the execution environment.

After network access was restored, the following research pilot completed. It uses an independent SQLite database from the default user workspace. The verified preparation manifest and measured counts are in [the pilot report](results/amazon-pilot.json).

~~~powershell
python -m eval.prepare_amazon --category Digital_Music --rows 10000 --output data/amazon/digital-music-10000.jsonl
$manifest = Get-Content data/amazon/digital-music-10000.jsonl.manifest.json | ConvertFrom-Json
python -m src.intelligence.ingestion data/amazon/digital-music-10000.jsonl --category Digital_Music --source-url $manifest.source_url --source-revision $manifest.revision --sha256 $manifest.sha256 --limit 10000 --database-url sqlite:///data/amazon-pilot.sqlite
$env:REVIEW_DATABASE_URL = "sqlite:///data/amazon-pilot.sqlite"
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8095
~~~

## Other research sources

| Source | Appropriate task and caveat |
| --- | --- |
| Deceptive Opinion Spam (Ott et al.) | Commissioned deceptive hotel review text against platform-collected hotel reviews. The verified author archive declares CC BY-NC-SA 3.0. The benchmark uses disjoint hotels and remains offline. [Paper](https://aclanthology.org/P11-1032/), [author archive](https://myleott.com/op_spam_v1.4.zip) |
| YelpChi / Yelp fraud-detector benchmarks | Use only with the required terms, review-level graph alignment and available labels. Platform filtering is weak supervision, and the research graph may omit raw text. [Graph benchmark context](https://arxiv.org/abs/2008.08692) |
| He et al. Amazon study | Direct observation of sellers buying reviews supports product-level research. Review-level labels require independent evidence. [PNAS paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC9704690/) |
| MAMS | Multi-aspect English sentence data with distinct aspect polarities. Check the release terms before distribution. [MAMS](https://aclanthology.org/D19-1654/) |
| SemEval 2016 Task 5 | Domain- and language-specific aspect annotations. Verify access, task-specific label mapping and licensing by corpus before running comparisons. [Task paper](https://aclanthology.org/S16-1002/) |
| Controlled simulations | Generated manipulation labels and a known clean rating reference. Use for testing assumptions and implementation. Keep out of serving and separate from human or platform labels. |

Amazon and Flipkart acquisition intentionally avoids server-side browsing and requests to review pages. Official marketplace APIs can be added only with a documented review access contract. The extension collects from the currently open tab after user action when matching visible markup exists.
