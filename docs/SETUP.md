# Run Review Intelligence and the Shopping Copilot extension

This guide uses Windows PowerShell and Chrome. The backend, dashboard and Chrome side panel work with the default SQLite setup. Docker, model downloads, API keys and paid services are optional for local use.

## 1. Start the backend

Install [Git](https://git-scm.com/downloads), [Python 3.12](https://www.python.org/downloads/), and Chrome 116 or newer. Python 3.10 and 3.12 are covered by the project's test matrix. Run the commands from the directory where you want the checkout. If you already have the repository, open PowerShell in its root and start at the virtual environment command.

```powershell
git clone https://github.com/DurgeshC16/Product_review_summarizer.git
cd Product_review_summarizer
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.intelligence.migrate
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8080
```

If you have Python 3.10, use `py -3.10 -m venv .venv`. Keep the backend terminal open while using the project. In a second PowerShell window, check that the API reports `status: ok`.

```powershell
Invoke-RestMethod http://127.0.0.1:8080/healthz
```

Open the [dashboard](http://127.0.0.1:8080/) or [API reference](http://127.0.0.1:8080/docs). By default, the app stores the corpus in `data/corpus.sqlite`. Restarting the backend retains your imports.

## 2. Load and connect the Chrome extension

1. Enter `chrome://extensions` in Chrome's address bar and turn on **Developer mode**.
2. Select **Load unpacked** and choose the repository's **`extension` folder**. It contains `manifest.json`.
3. Open Chrome's **Extensions** menu and pin **Review Intelligence · Shopping Copilot**. Click its toolbar icon to open the side panel. [Chrome's unpacked extension instructions](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world#load-unpacked)
4. Expand **Connection and marketplace access** in the side panel. Set **Backend origin** to `http://127.0.0.1:8080`. Leave **Backend token** empty for the default local server. Select **Connect** and look for **Backend connected**.

The field expects just the origin. Use the same port as Uvicorn, without `/docs` or `/api`. For an operator-managed backend, enter its HTTPS origin and bearer token and grant access to that host when Chrome prompts you. The extension asks for the token again in a new browser session.

## 3. Run a complete demo with a small review file

A fresh installation starts with an empty catalog. Use a CSV or JSONL export you have permission to process, or create this clearly labelled fixture in PowerShell from the repository root. All three reviews below are invented for the demo.

```powershell
New-Item -ItemType Directory -Force data | Out-Null
@'
text,rating
The noise cancellation is excellent for studying in a noisy hostel.,5
After 4 months the noise isolation was poor near the window.,2
The noise isolation was good during evening study sessions.,5
'@ | Set-Content -Encoding utf8 data/demo-headphones.csv
```

1. In the [dashboard](http://127.0.0.1:8080/), select **Import reviews**. Choose **Manual** as the platform and keep **Market** as `local`. Set **Product identifier** to `demo-headphones`, **Product title** to `Demo Headphones`, and **Source name** to `Synthetic setup demo`.
2. Choose `data/demo-headphones.csv` under **Review file** and select **Import file**. The dashboard should show **3 collected reviews** with a **4.00 / 5** raw rating. An unavailable trust-adjusted rating is expected when there are no assessed reviews.
3. In the extension side panel, expand **Browse collected products**, search for `demo-headphones`, and select **Open Demo Headphones**. Both interfaces are reading the same local corpus.
4. Under **What matters to you?**, enter `I need headphones for studying in a noisy hostel.` Select **Find priorities**, review **Noise isolation**, then select **Apply priorities**. Open the supporting review under the suitability finding or use **Find useful reviews**. Under **Ask about this product**, try `What do the reviews say about noise isolation?`

For a real local dataset, follow [data preparation](DATA.md). If you start a separate pilot database on port `8095`, connect the extension to `http://127.0.0.1:8095` to see that catalog.

## 4. Use a permitted marketplace page

1. Open a product on Amazon India, or a Flipkart page whose review markup identifies the exact variant. Open the panel from that tab. Use **Allow Amazon India** or **Allow Flipkart** in the connection section if Chrome needs site access.
2. Check that the selected variant and backend destination are correct. If you are authorized to collect and send the rendered reviews, check the confirmation box and click **Analyze this page**.
3. Read the collected count and review evidence. Follow **Open marketplace reviews** or **Open next review page** when the panel shows it. Approve and capture each new page yourself. The backend deduplicates previously collected review IDs.

Marketplace adapters are validated on fixtures. Live markup can vary, and some pages may expose no attributable reviews. If live collection is unavailable, use a permitted file import and the panel's catalog. See the [marketplace validation procedure](SHOPPING_RELEASE.md#browser-coverage-and-live-validation) for current coverage and release limits.

## 5. Optional backend configurations

| Setup | Run it this way |
| --- | --- |
| Docker Desktop | Stop any Uvicorn instance on port 8080. Run `docker compose up --build -d --wait` in the repository root, then connect the dashboard and extension to the same local origin. `docker compose down` stops it and retains the corpus volume. |
| PostgreSQL and Redis or hosted HTTPS | Follow [operations](OPERATIONS.md#verify-postgresql-and-redis) and the [shopping release guide](SHOPPING_RELEASE.md#installation). The extension connects to the configured HTTPS service. |
| Ollama or multilingual embeddings | Copy `.env.example` to `.env` if you have no local configuration file. Configure the optional settings and restart the server. See [research setup](RESEARCH.md#reproduce-the-published-data-benchmarks) for a pinned E5 checkpoint. For Ollama, start the configured Ollama service and make its model available. The local backend's default evidence retrieval requires neither service. |

## 6. Verify, stop or troubleshoot

Run the API tests from the repository root when you want to verify the installation.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The [browser tests](OPERATIONS.md#run-smoke-tests) require Node.js 22 and Playwright. With that test server running on port 8091, `node tests/browser/shopping.cjs` exercises the actual MV3 worker and panel against authored fixtures in a separate profile.

| Symptom | What to check |
| --- | --- |
| **Backend unreachable** | Keep Uvicorn running, check `/healthz`, and compare the origin and port in the panel. If 8080 is occupied, start Uvicorn with `--port 8081` and update the panel origin and browser URL. |
| **Backend rejected the access token** | For an authenticated backend, use its current token. With the default unauthenticated local setup, leave the token field empty. |
| **Analyze this page** is disabled | Reopen the panel from the marketplace tab or click **Check current tab**. Look for the variant heading and check the collection confirmation if you have permission. |
| Catalog is empty | Import a review file first. Check that the dashboard and side panel are using the same backend and database. |
| Chrome still shows an older extension | Reload the unpacked extension in `chrome://extensions`, then close and reopen the side panel. |

Press **Ctrl+C** in the Uvicorn terminal to stop the local backend. Keep local review files, datasets, model weights, tokens and databases out of Git.
