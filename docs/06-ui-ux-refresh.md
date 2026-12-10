# 06. UI and UX refresh

[Reading order](00-READING-ORDER.md) · [Previous: production validation](05-production-validation.md) · [Next: final project report](07-final-project-report.md)

## Workspace changes

The dashboard had a long two-column layout with browsing, analysis, forms and evidence exposed at the same time. The refresh gives the catalog and selected product a clear starting point, then presents the work in five persistent tabs.

| View or control | New behavior |
| --- | --- |
| Catalog | Search by title, ASIN or product ID. The shortlist shows real collected counts. A catalog card starts analysis directly, and a previously selected variant remains available during searches. |
| Overview | A selected-product summary sits above the workspace. Dedicated cards distinguish collected reviews, recorded ratings and trust-adjusted rating availability. The panel shows the full stored distribution, assessment coverage and linked polarity findings. |
| Evidence | Text, language and rating filters remain available. Pagination displays the visible range. A citation opens the exact review in Evidence, with an explicit route back to the prior filtered list. |
| Assistant | Questions have an announced waiting state. Findings and cited excerpts link to the exact review, and a stale response cannot overwrite a different product analysis. The view reports when the model provider is unavailable. |
| Compare | Side-by-side cards show variant identity, collected count and both rating fields. Each variant retains its own review cohort. The request and button state track changes to the product selection. |
| Activity | The timeline presents up to eight recent observed dates, with low and high ratings and activity signals. The JSON export contains the full dated series. Reviewer history remains interactive. |
| Import, settings and export | Import and API settings open as native dialogs. Analysis export includes the selected product in its filename. The history control shows products previously analyzed in the current tab. |
| Workspace links and extension handoff | A successful extension import links to its variant. The dashboard validates the variant key, selects it for analysis, and keeps the address aligned with the last completed analysis. |

## Design and accessibility

The same-origin workspace uses local CSS and system typography. Layout tokens define a readable results hierarchy and consistent controls in light and dark themes. The header and product controls adapt to narrow screens, and the tabs stay available when scrolling through long evidence lists.

The tab strip supports arrow keys, Home and End. Page sections expose explicit accessible names, and pressing Escape closes dialogs. Review citations move focus to the correct results view. Status regions announce analysis, retrieval and import progress. Review text remains text in the DOM.

## Verification of this refresh

- **20 Python tests passed** in the repository environment. The test client emitted a Starlette deprecation warning about its HTTPX integration.
- **Chromium dashboard and extension-capture smoke tests passed.** The dashboard fixture covered import, keyboard tabs, analysis, exact citations, search, comparison, export, settings, appearance, and 320 px and 390 px layouts.
- **Live pilot browser verification passed.** The workspace URL selected ASIN `B0000041CD`, displayed its 27 collected reviews, opened an exact citation from source-linked Q&A, and retained a fitting layout in dark mode at 320 px and 390 px.
- Desktop and mobile snapshots were inspected locally. The narrow header overflow detected during review was fixed and rerun. The live marketplace DOM remains outside the browser fixture.
- No benchmark was rerun for the visual refresh. Earlier measured results are recorded in [controlled experiments](03-controlled-experiments.md), [published-data benchmarks](04-published-data-benchmarks.md), and [production validation](05-production-validation.md).

Main workspace files are in `dashboard/web/`. The extension handoff is in `extension/popup.js`. Browser verification is in `tests/browser/`.
