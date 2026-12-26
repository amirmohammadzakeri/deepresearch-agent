const JSON_HEADERS = { "Content-Type": "application/json" };

export async function createResearch(query, clarifications = [], projectId = null) {
  const res = await fetch("/api/research", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ query, clarifications, project_id: projectId }),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function requestClarifications(query) {
  const res = await fetch("/api/clarify", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ query }),
  });
  if (!res.ok) throw new Error("clarify request failed");
  return res.json();
}

export async function getRun(runId) {
  const res = await fetch(`/api/research/${runId}`);
  if (!res.ok) throw new Error("run not found");
  return res.json();
}

export function eventStreamUrl(runId) {
  return `/api/research/${runId}/events`;
}

export function downloadMarkdown(title, markdown) {
  const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${slug(title)}.md`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function slug(text) {
  return (
    (text || "research-report")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 60) || "research-report"
  );
}
