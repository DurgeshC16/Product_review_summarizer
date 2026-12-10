# Shopping Copilot pilot

## Installation

Install the unpacked extension from `extension/` on Chrome 116 or newer. Use the action button to open the side panel. Sign in to a private backend by entering its HTTPS origin and bearer token under **Connection and marketplace access**. The local development endpoint is `http://127.0.0.1:8080`, started with `python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8080`. Backends can be operated by a trusted organization or household so shoppers do not each need a local server.

For the production Compose overlay, set `REVIEW_API_KEY`, `REVIEW_POSTGRES_PASSWORD` and the public hostname in `REVIEW_ALLOWED_HOSTS`, then run the authenticated stack in [OPERATIONS.md](OPERATIONS.md). Terminate TLS with a trusted certificate at your reverse proxy. Restrict direct access to the upstream API and keep PostgreSQL and Redis private. The current authorization model treats the backend token as corpus-wide access. Run a separate deployment and cache/database for each trust boundary. Public shared-account hosting requires tenant-scoped authorization and data management first.

Use a permitted import through the full dashboard and find the variant with **Browse collected products**. If you are authorized to collect from a marketplace page, open the product and approve the named data destination before selecting **Analyze this page**. On a permitted review listing, repeat the capture after selecting the marketplace's next-page control or the panel's **Open next review page** link when it is present. The panel derives the link from a visible same-variant Amazon control and removes tracking parameters. Repeated stable review IDs are deduplicated in the backend. The page count, when explicitly present, can include reviews of other variants. The collected and rated counts always come from the variant corpus. A sample of collected reviews does not establish the platform-wide rating, credibility or product failure rates.

## Browser coverage and live validation

Amazon India fixtures cover product and review-list paths, repeated review IDs, variant mismatch, hidden blocks, review title, badges, positive/critical reports, English and Devanagari dates, helpful votes and media presence. Flipkart fixtures cover attributable structured review blocks and rejection of unknown or different PIDs. These are authored layout fixtures. No live review HTML was saved or republished. Marketplace markup and permissions can change. Use the published dataset or a permitted export if browser collection is unavailable.

For a live compatibility check, obtain permission for the marketplace and scope first. In a clean browser profile, use an isolated backend and verify the exact variant, collection status and known review samples on a product page and a permitted review listing. Observe metadata, evidence URLs, a variant switch, and a repeated import. Record the date, locale, eligible visible review count, extracted count, misattributed records and discrepancies. Redact account identifiers, review text and credentials from public logs. Stop collection if the site presents an access check, sign-in requirement or unsupported layout. Review the applicable store terms before distribution. [Amazon policy context](https://trustworthyshopping.aboutamazon.com/eu-dsa-audit-implementation-report-amazon-pdf#page=14), [Flipkart seller terms](https://seller.flipkart.com/sell-online/terms-of-use).

## Personalization and evaluation

Intent parsing and the rules-based aspect baseline support editable product priorities. Priority fit uses distinct collected texts and abstains with fewer than three evaluative mentions. A required priority is visually labelled and sorted first. It does not override contradictory evidence or substitute for a verified specification. Review detail uses a transparent content-word threshold. Reported-use cohorts require explicit use or a nearby observed product outcome. Warranty, delivery and speculative durations are excluded from inferred use. Calendar dates retain their original precision. The assistant uses exact review excerpts and optional Ollama evidence selection. The default panel request is retrieval-first, with an opt-in provider pass and a bounded fallback.

| Four authored shopping scenarios | nDCG@5 | Recall@5 | MRR@5 | Relevant critical review in top 5 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | .5639 | .6250 | .7500 | 2/4 |
| Shopping ranker with priorities | .6871 | .6250 | .8750 | 2/4 |
| E5-small only | .9098 | .9167 | 1.0000 | 4/4 |
| BM25 + E5 with RRF | .6834 | .7083 | 1.0000 | 3/4 |
| Priority-aware ranker with E5-small | .9346 | 1.0000 | 1.0000 | 4/4 |

These four scenarios contain seven authored candidates each. They are regression diagnostics with authored labels. E5 encoding includes model/embedding work; reranker times in the JSON exclude that work. The published Amazon Reviews 2023 smoke checked 29 exact excerpts across 15 requests for five variants (20–30 reviews per variant). Median local TestClient latency was 14.59 ms and maximum was 120.50 ms during the recorded run. Relevance was unlabelled in that smoke. A fixture browser run measured 116 ms from the capture interaction through visible overview, excluding installation, permission decisions and network marketplace loading. See [raw aggregate outputs](results/shopping.json).

The browser catalogue also rendered source-linked reviews and an editable sound priority from the published dataset. The Chrome fixture suite separately exercised Amazon India capture, Flipkart variant attribution, exact evidence, saved comparison, a refused connection and authenticated HTTPS. The HTTPS test uses an ephemeral local fixture certificate and token. A hosted deployment must use a trusted certificate.

~~~powershell
python -m pytest -q
python -m eval.shopping --amazon-database data/amazon-pilot.sqlite --e5-path data/models/multilingual-e5-small --e5-revision 614241f622f53c4eeff9890bdc4f31cfecc418b3
~~~

Use [DATA.md](DATA.md) to recreate the optional Amazon pilot database. Omit the dataset and E5 flags to run the authored CPU-only baseline. To collect independent judgements, sample shopping intents and marketplace variants across product categories. Have at least two judges rate each candidate for relevance (0–3), informativeness (0–3) and evidence accuracy while blinded to the ranker. Resolve disagreements and reserve separate products for final evaluation. Measure minority-opinion retrieval, latency, task completion and satisfaction as separate outcomes. Keep the existing experiment artifacts isolated from serving.

## Privacy disclosure draft

The extension reads supported product metadata and rendered review content when the shopper requests capture and authorizes the destination. It sends the attributable reviews, variant identity, visible metadata and source references to the chosen backend. It does not capture reviewer names, account profiles, payment information, cookies, or media files. Hosted operators control their corpus storage and retention. Configure retention, deletion and contact details before distributing the service. The browser stores selected backend origin, saved variants, theme and edited priorities locally and stores access tokens for the browser session, scoped to the selected origin. A connected optional Ollama provider receives bounded review excerpts and the shopper's question for evidence selection. Review the provider's retention terms before enabling hosted model inference.

The installation requests side-panel, scripting, storage and active-tab capabilities. Loopback access supports development. HTTPS host permissions are requested for the chosen backend or supported marketplace when explicitly selected. Removing the extension clears its extension-local data. Contact the backend operator to request deletion from a hosted corpus.

## Packaging and release gates

The MV3 manifest, side-panel files and 16/32/48/128 px icons are in `extension/`. Package the folder contents with `manifest.json` at the ZIP root. Review the privacy disclosure, operator contact, screenshots, exact supported locales, and Chrome Web Store requirements before distribution. The included development package has no configured hosted origin, bundled data or credentials.

~~~powershell
Compress-Archive -Path extension\* -DestinationPath data\shopping-copilot-v3.0.0.zip
~~~

Remaining release gates include permitted live marketplace verification, a provisioned HTTPS service for intended users, privacy and Web Store review, independent relevance/informativeness labelling, broader localization, and human evaluation. Variant entity resolution remains exact by platform and market. Captured Amazon India buy-box prices are displayed as dated observations. Live price tracking, cross-lingual duplicate scoring, learned informativeness, calibrated in-domain review risk and cross-encoder reranking are unavailable in this release.
