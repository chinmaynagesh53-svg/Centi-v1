// Centi V1 browser interface. Talks only to this server's /api endpoints.
// Uploaded text is only ever written with textContent, never as HTML, and is never logged.
"use strict";

const MAX_BYTES = 50 * 1024 * 1024;
const MAX_TEXT_CHARS = 5000;
const PAGE_SIZE = 50;
const LABELS = ["positive", "negative", "neutral", "mixed"];

const STATUS_TEXT = {
  ready: "Model ready",
  research_only: "Research only: this model is NOT approved for production",
  unavailable: "No model available: classification is switched off",
  invalid: "Model invalid: classification is switched off",
  not_production: "Model not approved for production: classification is switched off",
};

const REASON_TEXT = {
  unknown_model_type: "The server was started with an unknown model type.",
  model_dir_missing: "The model folder does not exist. No trained model has been installed yet.",
  metadata_missing: "The model folder has no metadata.json, so it is not a saved Centi model.",
  metadata_unreadable: "The model's metadata.json cannot be read.",
  model_type_mismatch: "The model folder holds a different model type than the one requested.",
  provenance_missing: "The model has no training record, so it cannot be used for production.",
  provenance_invalid: "The model's training record is incomplete or does not match the model.",
  provenance_mismatch: "The model's training record does not match the saved model files.",
  provenance_unreadable: "The model's training record cannot be read.",
  checkpoint_invalid: "The saved model files are incomplete or damaged.",
  weights_incomplete: "The saved model weights are incomplete.",
  load_failed: "The model could not be loaded.",
};

const ERROR_TEXT = {
  model_unavailable: "Classification is switched off because no usable model is loaded.",
  not_csv: "Only .csv files are accepted.",
  too_large: "The file is larger than 50 MB.",
  too_many_rows: "The file has more than 5,000 records. Split it into smaller files.",
  ingestion_error: "The file could not be read",
  busy: "Another classification is running (Centi does one at a time). Please wait for it to finish, then try again.",
  output_failed: "Classification could not produce a verified output. Nothing was saved.",
  empty_text: "Enter a comment to classify.",
  text_too_long: "The comment is longer than 5,000 characters. Shorten it and try again.",
  prediction_failed: "The model could not classify this comment. Try again; if it repeats, report it.",
  job_not_found: "These results are no longer available (they are kept for 24 hours). Please classify the file again.",
  not_found: "Not found.",
  invalid_request: "The request was not valid.",
  forbidden_origin: "This request did not come from the Centi page.",
  internal_error: "Unexpected server error. Nothing was saved.",
  network: "Cannot reach the Centi server. Is it still running?",
};

const $ = (id) => document.getElementById(id);
const state = { canClassify: false, busy: false, jobId: null, offset: 0, total: 0, rows: [] };

// One place that calls the server. Returns parsed JSON or throws {code, message}.
async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch (e) {
    throw { code: "network", message: ERROR_TEXT.network };
  }
  let body = null;
  try { body = await response.json(); } catch (e) { body = null; }
  if (!response.ok) {
    const code = (body && body.error) || "internal_error";
    throw { code: code, message: errorMessage(code, body && body.message) };
  }
  return body;
}

function errorMessage(code, serverMessage) {
  if (code === "ingestion_error" && serverMessage) return ERROR_TEXT.ingestion_error + ": " + serverMessage;
  if (code === "too_many_rows" && serverMessage) return serverMessage; // states the file's record count
  return ERROR_TEXT[code] || serverMessage || ERROR_TEXT.internal_error;
}

function setMessage(id, text, kind) {
  const el = $(id);
  el.textContent = text || "";
  el.className = "message" + (kind ? " " + kind : "");
}

// ---- Model status -------------------------------------------------------------------------------------------

function renderModel(status) {
  const section = $("model-section");
  section.className = "card status status-" + status.status;
  $("model-status").textContent = STATUS_TEXT[status.status] || "Model status unknown";
  let reason = "";
  if (status.status === "ready") reason = "Comments and uploaded files will be classified with the model below.";
  else if (status.reason) reason = REASON_TEXT[status.reason] || status.message || status.reason;
  else reason = status.message || "";
  if (status.status === "research_only") reason = "Results are for research only. " + reason;
  $("model-reason").textContent = reason;
  state.canClassify = status.status === "ready" || status.status === "research_only";
  $("research-banner").hidden = status.status !== "research_only";
  renderIdentity(status.model);
  $("data-use-notice").textContent = status.data_use_notice || ""; // the server's text, shown as given
  showEvaluation("model-evaluation", status.evaluation_status);
  updateClassifyButton();
}

function renderIdentity(model) {
  const footer = $("model-identity");
  if (!model) { footer.textContent = "No model loaded."; return; }
  const parts = ["Model: " + model.model_type + (model.model_name ? " (" + model.model_name + ")" : "")];
  if (model.weights_sha256) parts.push("weights " + String(model.weights_sha256).slice(0, 12) + "…");
  if (model.provenance && model.provenance.created_utc) parts.push("trained " + model.provenance.created_utc);
  parts.push(model.production ? "production provenance valid" : "NOT production");
  if (model.selection_note) parts.push(model.selection_note);
  footer.textContent = parts.join(" · ");
}

async function loadModel() {
  try {
    renderModel(await api("/api/model"));
  } catch (err) {
    $("model-section").className = "card status status-error";
    $("model-status").textContent = "Model status unavailable";
    $("model-reason").textContent = err.message;
    state.canClassify = false;
    updateClassifyButton();
  }
}

// ---- Upload and classification ------------------------------------------------------------------------------

// Returns an error message, or "" when the chosen file can be sent.
function checkFile(file) {
  if (!file) return "Choose a CSV file first.";
  if (!file.name.toLowerCase().endsWith(".csv")) return ERROR_TEXT.not_csv;
  if (file.size > MAX_BYTES) return ERROR_TEXT.too_large;
  if (file.size === 0) return "The file is empty.";
  return "";
}

// Both buttons: the server classifies one request at a time, so either running request disables both.
function updateClassifyButton() {
  const file = $("file-input").files[0];
  $("classify-button").disabled = state.busy || !state.canClassify || checkFile(file) !== "";
  $("text-button").disabled = state.busy || !state.canClassify || checkText() !== "";
}

function onFileChosen() {
  const file = $("file-input").files[0];
  const problem = file ? checkFile(file) : "";
  if (problem) setMessage("upload-message", problem, "error");
  else if (file && !state.canClassify) setMessage("upload-message", "Classification is switched off: see the model status above.", "error");
  else if (file) setMessage("upload-message", "Ready to classify (" + (file.size / 1048576).toFixed(1) + " MB).", "");
  else setMessage("upload-message", "");
  updateClassifyButton();
}

async function classify(event) {
  event.preventDefault();
  const file = $("file-input").files[0];
  const problem = checkFile(file);
  if (problem) { setMessage("upload-message", problem, "error"); return; }
  if (state.busy || !state.canClassify) return;
  state.busy = true;
  updateClassifyButton();
  setMessage("upload-message", "Classifying… One file at a time.", "");
  const form = new FormData();
  form.append("file", file);
  form.append("text_column", $("text-column").value.trim() || "text");
  try {
    const result = await api("/api/classify", { method: "POST", body: form });
    setMessage("upload-message", "Done.", "ok");
    showResults(result);
  } catch (err) {
    setMessage("upload-message", err.message, "error");
  } finally {
    state.busy = false;
    updateClassifyButton();
  }
}

// ---- Single comment -----------------------------------------------------------------------------------------

const textLength = () => [...$("text-input").value].length; // Unicode code points, as the server counts them

// Returns an error message, or "" when the comment can be sent.
function checkText() {
  if (!$("text-input").value.trim()) return ERROR_TEXT.empty_text;
  if (textLength() > MAX_TEXT_CHARS) return ERROR_TEXT.text_too_long;
  return "";
}

function onTextInput() {
  const n = textLength();
  const counter = $("text-counter");
  counter.textContent = n.toLocaleString("en") + " / " + MAX_TEXT_CHARS.toLocaleString("en") + " characters"
    + (n > MAX_TEXT_CHARS ? ": too long, remove " + (n - MAX_TEXT_CHARS).toLocaleString("en") : "");
  counter.className = "hint" + (n > MAX_TEXT_CHARS ? " over" : "");
  updateClassifyButton();
}

async function classifyText(event) {
  event.preventDefault();
  const problem = checkText();
  if (problem) { setMessage("text-message", problem, "error"); return; }
  if (state.busy || !state.canClassify) return;
  state.busy = true;
  updateClassifyButton();
  $("text-result").hidden = true;
  setMessage("text-message", "Classifying…", "");
  try {
    const result = await api("/api/classify-text", { method: "POST", headers: { "Content-Type": "application/json" },
                                                     body: JSON.stringify({ text: $("text-input").value }) });
    setMessage("text-message", "Done.", "ok");
    showTextResult(result);
  } catch (err) {
    setMessage("text-message", err.message, "error");
  } finally {
    state.busy = false;
    updateClassifyButton();
  }
}

// The server's evaluation status (provisional, not validated), shown as given; hidden only when absent.
function showEvaluation(id, text) {
  $(id).textContent = text || "";
  $(id).hidden = !text;
}

const percent = (p) => (typeof p === "number" ? (100 * p).toFixed(1) + "%" : "—");

function showTextResult(result) {
  const label = LABELS.includes(result.label) ? result.label : "";
  $("text-label").textContent = label || "—";
  $("text-label").className = label ? "label label-" + label : "";
  $("text-confidence").textContent = percent(result.confidence);
  const probabilities = result.probabilities || {};
  for (const l of LABELS) $("prob-" + l).textContent = percent(probabilities[l]);
  $("text-research").hidden = result.production === true; // shown unless the server says production
  // only true warns; false and null (a model without a token limit) say nothing
  $("text-truncated").hidden = result.truncated !== true;
  const read = Number.isInteger(result.max_tokens) ? result.max_tokens + " tokens" : "part";
  $("text-truncated").textContent = result.truncated === true
    ? "Long comment: the model read only its first " + read + ". The rest did not affect this result."
    : "";
  $("text-notice").textContent = result.data_use_notice || "";
  showEvaluation("text-evaluation", result.evaluation_status);
  $("text-result").hidden = false;
}

// ---- Results ------------------------------------------------------------------------------------------------

function showResults(result) {
  const s = result.summary;
  state.jobId = result.job_id;
  state.offset = 0;
  $("results-section").hidden = false;
  $("detail-section").hidden = true;
  $("research-banner").hidden = result.production !== false;
  $("results-warning").hidden = !result.warning;
  $("results-warning").textContent = result.warning || "";
  $("results-notice").textContent = result.data_use_notice || "";
  $("sum-rows").textContent = s.rows;
  $("sum-classified").textContent = s.classified;
  $("sum-invalid").textContent = s.invalid;
  for (const label of LABELS) $("sum-" + label).textContent = (s.overall_sentiment && s.overall_sentiment[label]) || 0;
  renderDistribution(s);
  $("expires").textContent = result.expires_utc ? new Date(result.expires_utc).toLocaleString() : "24 hours";
  $("sentiment-filter").value = "";
  $("errors-only").checked = false;
  setMessage("download-message", "");
  loadRows();
}

function renderDistribution(summary) {
  const bar = $("distribution");
  bar.replaceChildren();
  const counts = summary.overall_sentiment || {};
  const total = LABELS.reduce((n, l) => n + (counts[l] || 0), 0);
  const words = [];
  for (const label of LABELS) {
    const n = counts[label] || 0;
    if (!total || !n) continue;
    const part = document.createElement("span");
    part.className = "bar-" + label;
    part.style.width = (100 * n / total) + "%";
    part.title = label + ": " + n;
    bar.appendChild(part);
    words.push(label + " " + Math.round(100 * n / total) + "%");
  }
  bar.setAttribute("aria-label", total ? "Sentiment distribution: " + words.join(", ") : "No classified records");
}

function rowsQuery() {
  const params = new URLSearchParams({ offset: state.offset, limit: PAGE_SIZE });
  const sentiment = $("sentiment-filter").value;
  if (sentiment) params.set("sentiment", sentiment);
  if ($("errors-only").checked) params.set("errors_only", "true");
  return "/api/jobs/" + encodeURIComponent(state.jobId) + "/rows?" + params.toString();
}

async function loadRows() {
  if (!state.jobId) return;
  setMessage("rows-message", "Loading…", "");
  try {
    const page = await api(rowsQuery());
    state.total = page.total;
    state.rows = page.rows;
    renderRows(page);
    setMessage("rows-message", page.total ? "" : "No records match this filter.", "");
  } catch (err) {
    // the previous page stays visible; only the message changes
    setMessage("rows-message", err.message, "error");
  }
}

function cell(tr, text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  tr.appendChild(td);
  return td;
}

function renderRows(page) {
  const body = $("rows-body");
  body.replaceChildren();
  page.rows.forEach((row, i) => {
    const tr = document.createElement("tr");
    if (row.processing_error) tr.className = "has-error";
    cell(tr, row.row_number);
    cell(tr, row.comment_id);
    cell(tr, row.text, "text").title = row.text;
    cell(tr, row.language);
    cell(tr, row.overall_sentiment || "—", row.overall_sentiment ? "label label-" + row.overall_sentiment : "");
    cell(tr, row.confidence || "—");
    cell(tr, row.processing_error || "");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "link";
    button.textContent = "Details";
    button.addEventListener("click", () => showDetail(state.rows[i]));
    tr.appendChild(document.createElement("td")).appendChild(button);
    body.appendChild(tr);
  });
  const first = page.total ? page.offset + 1 : 0;
  const last = page.offset + page.rows.length;
  $("page-info").textContent = first + "–" + last + " of " + page.total;
  $("prev-page").disabled = page.offset === 0;
  $("next-page").disabled = last >= page.total;
}

function breakdownText(row) {
  if (row.overall_sentiment !== "mixed") return "Not applicable (only mixed comments are broken down).";
  if (row.breakdown_status === "ok" && row.sentiment_breakdown) return null; // rendered as a list
  return "Breakdown not available yet.";
}

function showDetail(row) {
  $("detail-id").textContent = row.comment_id;
  $("detail-language").textContent = row.language;
  $("detail-text").textContent = row.text;
  $("detail-sentiment").textContent = row.overall_sentiment || "Not classified";
  $("detail-confidence").textContent = row.confidence || "—";
  $("detail-error").textContent = row.processing_error || "None";
  const target = $("detail-breakdown");
  target.replaceChildren();
  const text = breakdownText(row);
  if (text !== null) {
    target.textContent = text;
  } else {
    let portions = [];
    try { portions = JSON.parse(row.sentiment_breakdown); } catch (e) { portions = []; }
    const list = document.createElement("ul");
    list.className = "portions";
    for (const p of portions) {
      const li = document.createElement("li");
      li.textContent = "“" + p.text + "” — " + p.sentiment;
      list.appendChild(li);
    }
    target.appendChild(list);
  }
  $("detail-section").hidden = false;
  $("detail-section").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function download() {
  if (!state.jobId) return;
  const button = $("download-button");
  button.disabled = true;
  setMessage("download-message", "Preparing download…", "");
  try {
    let response;
    try {
      response = await fetch("/api/jobs/" + encodeURIComponent(state.jobId) + "/download");
    } catch (e) {
      throw { message: ERROR_TEXT.network };
    }
    if (!response.ok) {
      let body = null;
      try { body = await response.json(); } catch (e) { body = null; }
      throw { message: errorMessage((body && body.error) || "internal_error", body && body.message) };
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "centi_classified_" + state.jobId.slice(0, 8) + ".csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setMessage("download-message", "Downloaded.", "ok");
  } catch (err) {
    setMessage("download-message", err.message, "error");
  } finally {
    button.disabled = false;
  }
}

function changeFilter() {
  state.offset = 0;
  loadRows();
}

document.addEventListener("DOMContentLoaded", () => {
  $("file-input").addEventListener("change", onFileChosen);
  $("upload-form").addEventListener("submit", classify);
  $("text-input").addEventListener("input", onTextInput);
  $("text-form").addEventListener("submit", classifyText);
  $("sentiment-filter").addEventListener("change", changeFilter);
  $("errors-only").addEventListener("change", changeFilter);
  $("prev-page").addEventListener("click", () => { state.offset = Math.max(0, state.offset - PAGE_SIZE); loadRows(); });
  $("next-page").addEventListener("click", () => { state.offset += PAGE_SIZE; loadRows(); });
  $("download-button").addEventListener("click", download);
  $("detail-close").addEventListener("click", () => { $("detail-section").hidden = true; });
  loadModel();
});
