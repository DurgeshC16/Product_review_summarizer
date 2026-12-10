# Shopping copilot implementation plan

| Order | Milestone | Acceptance evidence |
| --- | --- | --- |
| 1 | Amazon India browser capture | Extract only the current, attributable variant. Verify date precision, visible badges, review links, duplicate handling, navigation and missing metadata against labelled fixture HTML. Preserve the conservative Flipkart adapter. Show page scope and marketplace counts only when explicit. |
| 2 | Extension side panel | Install as unpacked MV3 on Chrome 116+. A click opens the panel. Connect a selected loopback or HTTPS backend, explicitly collect, render partial coverage and navigate to evidence. Preserve state per tab across panel sessions and keep the dashboard available. Load the actual extension in browser tests. |
| 3 | Personalized review intelligence | Parse editable priorities from natural language, test retrieval and evidence ordering across shopping scenarios, expose verified-purchase and review-detail signals separately from credibility, abstain when fit evidence is scarce and keep adverse reports visible. |
| 4 | Consumer evaluation and release preparation | Exercise browser-to-API journeys, compare labelled diagnostic ranking baselines, profile local and real dataset runs, document hosting and privacy controls. Live acquisition requires applicable marketplace authorization. Paid services and public publication require separate approval. |

Keep the existing corpus, review APIs and dashboard. Use a dedicated hosting deployment and credentials per user or trusted household until the corpus has tenant-level isolation. Keep optional embeddings and Ollama behind existing configuration, and preserve research classifier abstention in serving.

Test whether aspect coverage and explicit user priorities improve nDCG@5 and the visibility of critical evidence over BM25. Measure latency separately from relevance. Treat early authored fixtures as regression diagnostics and reserve any generalization claims for independent human judgements and permitted live validation.

## Readiness against the shopping scope

| Original task | Verified state | Remaining requirement |
| --- | --- | --- |
| 1. Repository audit | Complete for the available history and binaries | Repeat before publication if the remote changes. |
| 2. Acquisition | Variant-scoped Amazon India and conservative Flipkart fixture flows, explicit next-page links, deduplication and source metadata | Approved live layouts, authorized data interfaces and independently measured extraction coverage. |
| 3. Extension | Installed MV3 code exercised in Chromium with persisted settings, comparison state and narrow layouts | Release approval and live usability on supported shopping pages. |
| 4. Personalization | Editable rule-based intent, optional E5, priority-weighted qualitative fit and exact evidence | Independent shopper judgments, relevant cross-encoder comparisons and wider locale coverage. |
| 5. Review explorer | Filters, exact source navigation and same-language lexical duplicate suppression | Independently evaluated informativeness and safe cross-lingual duplicate handling. The offline pair diagnostic found contradictory claims among high-similarity pairs. |
| 6. Reliability | Reported-duration cohorts and recurring aspect reports scoped to the exact variant | Real-data annotation of reported use and defect clusters, plus broader language validation. |
| 7. Q&A | Product-scoped excerpts, bounded follow-up and optional Ollama evidence selection | Human evaluation of answer relevance, coverage and conversational usefulness. |
| 8. Comparison | Saved exact variants and shared priorities, with dated offer observations where available | Verified cross-platform entity mapping and retailer price availability. |
| 9. Research | Prior validated experiments retained. Offline bilingual comparison measured and blinded rating packs prepared | Independent shopping labels and calibrated in-domain credibility evaluation. |
| 10. Deployment | Private HTTPS path tested locally with authentication. Unpacked extension and ZIP available locally | Operator-managed backend, retention process, privacy and Web Store review. |
| 11. QA | Local API, Chromium and real-data catalogue smokes pass | Approved marketplace compatibility, comparative user testing and production latency. |
