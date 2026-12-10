# Shopping copilot implementation plan

| Order | Milestone | Acceptance evidence |
| --- | --- | --- |
| 1 | Amazon India browser capture | Extract only the current, attributable variant. Verify date precision, visible badges, review links, duplicate handling, navigation and missing metadata against labelled fixture HTML. Preserve the conservative Flipkart adapter. Show page scope and marketplace counts only when explicit. |
| 2 | Extension side panel | Install as unpacked MV3 on Chrome 116+. A click opens the panel. Connect a selected loopback or HTTPS backend, explicitly collect, render partial coverage and navigate to evidence. Preserve state per tab across panel sessions and keep the dashboard available. Load the actual extension in browser tests. |
| 3 | Personalized review intelligence | Parse editable priorities from natural language, test retrieval and evidence ordering across shopping scenarios, expose verified-purchase and review-detail signals separately from credibility, abstain when fit evidence is scarce and keep adverse reports visible. |
| 4 | Consumer evaluation and release preparation | Exercise browser-to-API journeys, compare labelled diagnostic ranking baselines, profile local and real dataset runs, document hosting and privacy controls. Live acquisition requires applicable marketplace authorization. Paid services and public publication require separate approval. |

Keep the existing corpus, review APIs and dashboard. Use a dedicated hosting deployment and credentials per user or trusted household until the corpus has tenant-level isolation. Keep optional embeddings and Ollama behind existing configuration, and preserve research classifier abstention in serving.

Test whether aspect coverage and explicit user priorities improve nDCG@5 and the visibility of critical evidence over BM25. Measure latency separately from relevance. Treat early authored fixtures as regression diagnostics and reserve any generalization claims for independent human judgements and permitted live validation.
