// HTTP client for the translation agent (backend: /api/translation/*).

async function request(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body?.detail?.message || body?.detail || detail;
      if (body?.detail?.remediation) detail += ` (${body.detail.remediation})`;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

const JSON_HEADERS = { "Content-Type": "application/json" };
const post = (path, body) =>
  request(path, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) });

// ------------------------------------------------------------------ books
export function importBook(file, meta = {}) {
  const form = new FormData();
  form.append("file", file);
  if (meta.projectId) form.append("project_id", meta.projectId);
  if (meta.language) form.append("language", meta.language);
  if (meta.role) form.append("role", meta.role);
  return request("/api/translation/books", { method: "POST", body: form });
}

export const listBooks = () => request("/api/translation/books");
export const getBook = (docId) => request(`/api/translation/books/${docId}`);
export const removeBook = (docId) =>
  request(`/api/translation/books/${docId}`, { method: "DELETE" });

// ------------------------------------------------------------------ projects
export function createProject(spec) {
  return post("/api/translation/projects", spec);
}

export const listProjects = () => request("/api/translation/projects");
export const getProject = (projectId) => request(`/api/translation/projects/${projectId}`);
export const listProjectExports = (projectId) =>
  request(`/api/translation/projects/${projectId}/exports`);

// ------------------------------------------------------------------ runs
export const startRun = (projectId, { dryRun = false } = {}) =>
  post(`/api/translation/projects/${projectId}/runs`, { dry_run: dryRun });

export const getRun = (runId) => request(`/api/translation/runs/${runId}`);

export function runEventStreamUrl(runId) {
  return `/api/translation/runs/${runId}/events`;
}

// ------------------------------------------------------------------ review
export function reviewQueue(status = "open") {
  return request(`/api/translation/review/queue?status=${encodeURIComponent(status)}`);
}

export const showReviewTask = (taskId) => request(`/api/translation/review/tasks/${taskId}`);

export function decideReview(taskId, action, version, { note = "", replacementText = "" } = {}) {
  return post(`/api/translation/review/tasks/${taskId}/decide`, {
    action,
    version,
    note,
    replacement_text: replacementText,
  });
}

// ------------------------------------------------------------------ glossary
export const listGlossary = () => request("/api/translation/glossary");
export function addGlossary(entry) {
  return post("/api/translation/glossary", entry);
}
export const approveGlossary = (id) =>
  post(`/api/translation/glossary/${id}/approve`, {});

// ------------------------------------------------------------------ one-call translation
export function translateBook({ documentId, projectId, targetLanguage, commentaryLanguage, outputs, provider }) {
  return post("/api/translation/translate", {
    document_id: documentId,
    project_id: projectId || null,
    target_language: targetLanguage,
    commentary_language: commentaryLanguage,
    outputs,
    provider,
  });
}

// ------------------------------------------------------------------ emerging terminology
export const listDecisions = (projectId) =>
  request(`/api/translation/projects/${projectId}/decisions`);

export const resolveDecision = (decisionId, action, reason) =>
  post(`/api/translation/decisions/${decisionId}/resolve`, { action, reason });

export const listProposals = (projectId) =>
  request(`/api/translation/projects/${projectId}/proposals`);

export const triageProposal = (proposalId, action, reason = "") =>
  post(`/api/translation/proposals/${proposalId}/triage`, { action, reason });

// ------------------------------------------------------------------ exports
export function createExport(projectId, { state = "reviewed", outputs, formats } = {}) {
  return post("/api/translation/exports", {
    project_id: projectId,
    state,
    outputs,
    formats,
  });
}

export const exportFileUrl = (projectId, dirName, fileName) =>
  `/api/translation/projects/${projectId}/exports/${encodeURIComponent(dirName)}/${encodeURIComponent(fileName)}`;
