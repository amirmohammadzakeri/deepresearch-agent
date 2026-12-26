// HTTP client for platform-level projects (shared across agents).

async function request(path, options = {}) {
  const res = await fetch(path, options);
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

const JSON_HEADERS = { "Content-Type": "application/json" };
const post = (path, body) =>
  request(path, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) });

export const listPlatformProjects = () => request("/api/platform/projects");

export function createPlatformProject(name) {
  return post("/api/platform/projects", { name });
}

export const getPlatformProject = (projectId) =>
  request(`/api/platform/projects/${projectId}`);

export const renamePlatformProject = (projectId, name) =>
  post(`/api/platform/projects/${projectId}/rename`, { name });

export const deletePlatformProject = (projectId) =>
  request(`/api/platform/projects/${projectId}`, { method: "DELETE" });

export function addPlatformTask(projectId, { type, title, refId }) {
  return post(`/api/platform/projects/${projectId}/tasks`, {
    type,
    title,
    ref_id: refId,
  });
}
