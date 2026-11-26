# Centi V1 — Using the web application

Centi classifies every comment in a CSV file as **positive**, **negative**, **neutral** or **mixed**. The web application runs on your own computer. Nothing is sent to the internet, and nobody else on your network can open it.

> **Current limitation (2026-11-23):** no model is installed or selected (`backend\trained_models\` is empty). Two English candidate models exist, but neither is installed. Centi starts and shows the model status, but classification stays switched off until a model is selected and installed. Until then, the page correctly says **"No model available"**.

## 1. What you need

- This project folder, with its Python environment (`.venv`). In the commands below, replace `<project folder>` with its location.
- The application packages, installed once (step 2).
- A modern browser (Edge, Chrome or Firefox).
- A trained model folder, for example `backend\trained_models\xlmr_v1`, before you can classify.

## 2. Install the application packages (once)

Open PowerShell and run:

```powershell
Set-Location "<project folder>"
.venv\Scripts\python.exe -m pip install -r requirements-app.txt
```

This installs FastAPI, Uvicorn, python-multipart and httpx at fixed versions. It does not change the machine-learning packages.

## 3. Start Centi

```powershell
Set-Location "<project folder>"
.venv\Scripts\python.exe scripts\serve_app.py --model-type xlmr --model-dir backend\trained_models\xlmr_v1
```

- `--model-type` is `xlmr` (XLM-RoBERTa) or `tfidf` (TF-IDF baseline). Use the type of the model you were told was selected.
- `--model-dir` is the folder that holds that model.
- Optional: `--port 8001` if port 8000 is already in use.
- `--research` is **only** for testing a model that is not approved for production. Every result is then marked "Research only". Do not use it for real work.

When you see `Centi is running at http://127.0.0.1:8000`, leave the window open.

## 4. Open Centi

Open **http://127.0.0.1:8000** in your browser.

## 5. Check the model status

The box at the top always shows the model status:

| Status shown | What it means | Can you classify? |
|---|---|---|
| **Model ready** (green) | The model loaded and its training record checks out | Yes |
| **Research only** (orange) | Started with `--research`; NOT approved for production | Yes, but results are marked as research |
| **No model available** (red) | The model folder or its files are missing | No |
| **Model invalid** (red) | The model files are damaged, incomplete or the wrong type | No |
| **Model not approved for production** (red) | The model has no valid training record | No |

The line under the status explains why in plain English. The bottom of the page shows which model is loaded: its type, the start of its file fingerprint (hash), the training date when known, and a note that "ready" means the checks passed, not that someone selected the model.

"Model ready" means the files and training record passed their checks. It is not, on its own, a decision that this model is the right one for production.

## 6. Upload and classify a CSV

Your file must:
- be a `.csv` file of at most 50 MB, saved as **CSV UTF-8** (in Excel: *Save As → CSV UTF-8*);
- have a column with the comment text (named `text`, or type its name in the box);
- have a `language` column containing `en`, `hi`, `es` or `ru`;
- optionally have a `comment_id` column. Without one, Centi numbers the rows `row_2`, `row_3`, …;
- not already contain Centi's result columns (`overall_sentiment`, `confidence`, `breakdown_status`, `sentiment_breakdown`, `breakdown_note`, `processing_error`, `data_use_notice`).

Then:
1. Click **Choose file** and pick the CSV.
2. Check the text column name.
3. Click **Classify**. The page shows "Classifying… One file at a time." Large files can take several minutes on this computer; keep the page open.

## 7. Understand the results

- **Summary:** total records, how many were classified, how many could not be (invalid or failed), and the count of each sentiment, with a coloured bar showing the split.
- **Table:** 50 rows per page. Use **Previous / Next**, the **Sentiment** filter, or **Errors only**.
- **Rows with problems** are shown in red with the reason, for example `empty text`, `duplicate comment_id` or `unsupported language`. They are never hidden or dropped, and they are never given a made-up label.
- **Details:** click **Details** on a row to see the full comment, its sentiment and confidence (the model's probability for that label, 0 to 1), and any error.
- **Data-use notice:** shown under the results and at the bottom of the page. It says how the data behind the models may be used; keep it with any results you share.
- **Mixed comments:** Centi should eventually show the positive and negative parts of a mixed comment. That part is not built yet, so mixed comments show **"Breakdown not available yet."**

## 8. Download the results

Click **Download classified CSV**. The file has all your original columns, unchanged and in the same order, followed by Centi's result columns. The last column, `data_use_notice`, repeats the data-use notice on every row. It opens correctly in Excel, including Hindi and Russian text.

## 9. Results are kept for 24 hours

Centi keeps each result on this computer, in `artifacts\app_jobs\`, for **24 hours** after you classified it, so you can page through it and download it. After that, the result disappears and the page says it is no longer available; classify the file again if needed. Your uploaded file itself is deleted as soon as classification finishes. Only the classified output is kept for the 24 hours.

## 10. Common messages

| Message | What to do |
|---|---|
| Classification is switched off because no usable model is loaded | See the model status box. A model must be installed (or the right `--model-dir` given). |
| Only .csv files are accepted | Save the file as CSV UTF-8 and try again. |
| The file is larger than 50 MB | Split it into smaller files. |
| The file could not be read: … | The rest of the message says why: empty file, not UTF-8, a missing `language` or text column, a repeated column name, or result columns already present. Fix the file and try again. |
| Another file is being classified | Centi does one file at a time. Wait, then try again. |
| Classification could not produce a verified output | Something went wrong while checking the result. Nothing was saved. Try again; if it repeats, report it. |
| These results are no longer available | More than 24 hours have passed, or the server was cleaned up. Classify the file again. |
| Cannot reach the Centi server | The PowerShell window was closed or the server stopped. Start it again (step 3). |

## 11. Stop Centi

Click the PowerShell window running Centi and press **Ctrl+C**. Closing the window also stops it.

## 12. Current limitations

- **No production model installed or selected.** Real classification is not available until a model is selected and installed. The TF-IDF candidate passes the loader's checks but is below the 0.90 accuracy target; the XLM-RoBERTa candidate is research only.
- **Mixed breakdown** is not built yet ("Breakdown not available yet."). Out of scope for now.
- **No Supabase connection.** Out of scope for now.
- **One file at a time**, at most 50 MB. Large files on this computer may be slow.
- **No login.** Anyone who can use this Windows account on this computer can open Centi. It cannot be reached from other computers.
- **No database.** Results live only in `artifacts\app_jobs\` for 24 hours.
- Comments starting with `=`, `+`, `-` or `@` are exported exactly as written; Excel may treat them as formulas.
- Data use, for models trained on project data collected so far: *permission not obtained; used under the project owner's accepted risk for non-commercial education*. State this wherever their results are used, and do not redistribute them (see `docs/decisions/permission_workflow_removal.md`). The page, the API, the downloaded CSV and the command-line summary all carry this notice.
