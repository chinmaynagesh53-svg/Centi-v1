# Centi V1 — Using the web application

Centi classifies English comments as **positive**, **negative**, **neutral** or **mixed**, one comment at a time or every comment in a CSV file. The web application runs on your own computer. Nothing is sent to the internet, and nobody else on your network can open it.

> **Provisional candidate, research only (updated 2026-11-30):** no production model is installed or selected (`backend\trained_models\` is empty). Centi runs the XLM-RoBERTa candidate `xlmr_tv_v1_en_01` (epoch 8) on this computer as a **provisional candidate**. Its independent P5 evaluation (2026-11-29) **did not meet its target**, so it is not independently validated and not selected. It has no production training record, so it loads only when Centi is started with `--research` (step 3). Every result is then marked **"Research only"** and carries the provisional-candidate notice. Without `--research`, the page says **"Model not approved for production"** and classification stays switched off.

## 1. What you need

- This project folder: `D:\Centi-v1`, with its Python environment (`.venv`).
- The application packages, installed once (step 2).
- A modern browser (Edge, Chrome or Firefox).
- The model folder `artifacts\evaluations\xlmr_tv_v1_en_01\model` (the XLM-RoBERTa epoch 8 candidate, kept on this computer only).

## 2. Install the application packages (once)

Open PowerShell and run:

```powershell
Set-Location "D:\Centi-v1"
.venv\Scripts\python.exe -m pip install -r requirements-app.txt
```

This installs FastAPI, Uvicorn, python-multipart and httpx at fixed versions. It does not change the machine-learning packages.

## 3. Start Centi

```powershell
Set-Location "D:\Centi-v1"
.venv\Scripts\python.exe scripts\serve_app.py --model-type xlmr --model-dir artifacts\evaluations\xlmr_tv_v1_en_01\model --research
```

- `--model-type xlmr` says the folder holds an XLM-RoBERTa model (the other choice, `tfidf`, is the TF-IDF baseline).
- `--model-dir` is the folder that holds the model.
- `--research` is required for this model, because it has no production training record. It is never switched on by default. Every result is then marked "Research only" and must not be used for production decisions.
- Optional: `--port 8001` if port 8000 is already in use.

Loading the model takes a little while and needs memory. When you see `Centi is running at http://127.0.0.1:8000`, leave the window open. Centi listens only on `127.0.0.1` (this computer); there is no option to open it to other computers.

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

The line under the status explains why in plain English. Under it, an orange notice from the server always says that the model is a **provisional candidate only**: no model is independently validated or selected, and the XLM-R epoch 8 candidate's independent P5 evaluation did not meet its target. The bottom of the page shows which model is loaded: its type, the start of its file fingerprint (hash), the training date when known, and a note that "ready" means the checks passed, not that someone selected the model.

"Model ready" means the files and training record passed their checks. It is not, on its own, a decision that this model is the right one for production. With the research model and `--research`, expect **Research only** (orange).

## 6. Classify one comment

1. Type or paste an English comment into the **Comment** box. The counter under it shows how many characters you have used, out of **5,000**. Over the limit, the counter turns red and says how many to remove.
2. Click **Classify comment**. The button is greyed out while there is no usable model, while the box is empty or over the limit, and while another classification is running.
3. The result shows:
   - an orange **Research only** banner when the model is not approved for production;
   - the orange **provisional candidate** notice (the same text as in the status box);
   - the **sentiment** and its **confidence** (the model's probability for that label, as a percentage);
   - the probability of **each of the four labels** (positive, negative, neutral, mixed);
   - a **Long comment** warning when the model read only the beginning of the comment (the XLM-RoBERTa model reads the first 128 tokens). The rest of the comment did not affect the result. No warning appears when the whole comment was read;
   - the data-use notice from the server.

The comment is not stored. Centi does one classification at a time, so a comment waits for a running CSV file and the other way round.

## 7. Upload and classify a CSV

Your file must:
- be a `.csv` file of at most 50 MB and at most **5,000 records**, saved as **CSV UTF-8** (in Excel: *Save As → CSV UTF-8*);
- have a column with the comment text (named `text`, or type its name in the box);
- have a `language` column containing `en`. Centi V1 accepts **English only**: rows with any other value are kept in the results and marked `unsupported language`, but are not classified. Centi trusts the value you give and does not check the text itself (see section 13);
- optionally have a `comment_id` column. Without one, Centi numbers the rows `row_2`, `row_3`, …;
- not already contain Centi's result columns (`overall_sentiment`, `confidence`, `breakdown_status`, `sentiment_breakdown`, `breakdown_note`, `processing_error`, `data_use_notice`).

Then:
1. Click **Choose file** and pick the CSV.
2. Check the text column name.
3. Click **Classify**. The page shows "Classifying… One file at a time." Large files can take a long time: a full 5,000-record file is estimated at roughly 18 minutes on this computer (an estimate, not a measured run). Nothing else, neither a comment nor another file, can be classified until it finishes. Keep the page open. If you need results sooner, split the file into smaller files.

## 8. Understand the results

- **Summary:** total records, how many were classified, how many could not be (invalid or failed), and the count of each sentiment, with a coloured bar showing the split.
- **Table:** 50 rows per page. Use **Previous / Next**, the **Sentiment** filter, or **Errors only**.
- **Rows with problems** are shown in red with the reason, for example `empty text`, `duplicate comment_id` or `unsupported language`. They are never hidden or dropped, and they are never given a made-up label.
- **Details:** click **Details** on a row to see the full comment, its sentiment and confidence (the model's probability for that label, 0 to 1), and any error.
- **Data-use notice:** shown under the results and at the bottom of the page. It says how the data behind the models may be used; keep it with any results you share.
- **Mixed comments:** Centi should eventually show the positive and negative parts of a mixed comment. That part is not built yet, so mixed comments show **"Breakdown not available yet."**

## 9. Download the results

Click **Download classified CSV**. The file has all your original columns, unchanged and in the same order, followed by Centi's result columns. The last column, `data_use_notice`, repeats the data-use notice on every row. It opens correctly in Excel, including Hindi and Russian text.

## 10. Results are kept for 24 hours

Centi keeps each result on this computer, in `artifacts\app_jobs\`, for **24 hours** after you classified it, so you can page through it and download it. After that, the result disappears and the page says it is no longer available; classify the file again if needed. Your uploaded file itself is deleted as soon as classification finishes. Only the classified output is kept for the 24 hours.

## 11. Common messages

| Message | What to do |
|---|---|
| Classification is switched off because no usable model is loaded | See the model status box. Check the `--model-dir` folder, and that `--research` was given for the research model (step 3). |
| Only .csv files are accepted | Save the file as CSV UTF-8 and try again. |
| The file is larger than 50 MB | Split it into smaller files. |
| The file has … records; the limit is 5,000 | Split it into files of at most 5,000 records. Nothing was classified. |
| The file could not be read: … | The rest of the message says why: empty file, not UTF-8, a missing `language` or text column, a repeated column name, or result columns already present. Fix the file and try again. |
| Another classification is running | Centi does one classification (a comment or a file) at a time. Wait, then try again. |
| Enter a comment to classify | The comment box is empty or only spaces. |
| The comment is longer than 5,000 characters | Shorten it, or put long comments in a CSV file. |
| The model could not classify this comment | Nothing was saved. Try again; if it repeats, report it. |
| Classification could not produce a verified output | Something went wrong while checking the result. Nothing was saved. Try again; if it repeats, report it. |
| These results are no longer available | More than 24 hours have passed, or the server was cleaned up. Classify the file again. |
| Cannot reach the Centi server | The PowerShell window was closed or the server stopped. Start it again (step 3). |

## 12. Stop Centi

Click the PowerShell window running Centi and press **Ctrl+C**. Closing the window also stops it.

## 13. Current limitations

- **Provisional candidate, research only. No production model is installed or selected.** The XLM-RoBERTa candidate (epoch 8) runs only with `--research`, and every result is marked as research. Its independent P5 evaluation (2026-11-29) did not meet its target, and its validation accuracy is not an independent estimate. Do not treat its results as validated. The TF-IDF candidate passes the loader's checks but is below the 0.90 accuracy target.
- **Mixed breakdown** is not built yet ("Breakdown not available yet."). Out of scope for now.
- **No Supabase connection.** Out of scope for now.
- **One classification at a time** (a comment or a file). Files: at most 50 MB and 5,000 records. Comments: at most 5,000 characters, and the model reads only the first 128 tokens. A full 5,000-record file is estimated at roughly 18 minutes on this computer (an estimate, not a measured run), and nothing else can be classified meanwhile.
- **English only; the declared language is trusted.** Hindi, Spanish and Russian are in the project's scope but are not supported by the web application. In a CSV file, only rows whose `language` column says `en` are classified; rows declared with any other language are kept and marked `unsupported language`. Centi V1 does not detect language automatically: a row marked `en` is classified even if its text is in another language or mixes languages. A typed comment is not language-checked either, so enter English only. Automatic language detection may be considered in a future version.
- **No login.** Anyone who can use this Windows account on this computer can open Centi. It cannot be reached from other computers.
- **No database.** Results live only in `artifacts\app_jobs\` for 24 hours.
- Comments starting with `=`, `+`, `-` or `@` are exported exactly as written; Excel may treat them as formulas.
- **Not for public or commercial release.** Run Centi on this computer only. Do not host it for others or share the model folder: the data-use restriction below applies to the model too, whether its files are shared or it is served to others.
- Data use, for models trained on project data collected so far: *permission not obtained; used under the project owner's accepted risk for non-commercial education*. State this wherever their results are used, and do not redistribute them (see `docs/decisions/permission_workflow_removal.md`). The page, the API, the downloaded CSV and the command-line summary all carry this notice.
