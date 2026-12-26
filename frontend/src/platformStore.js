import { useSyncExternalStore } from "react";

// Tiny external store for the current platform project, shared by every
// agent view (research, translation, overview) without prop drilling.
const KEY = "platform.projectId";

let snapshot = { projectId: typeof localStorage !== "undefined" ? localStorage.getItem(KEY) : null };
const listeners = new Set();

function emit() {
  snapshot = { projectId: localStorage.getItem(KEY) };
  listeners.forEach((l) => l());
}

export const platformStore = {
  get: () => snapshot,
  subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  setProject(projectId) {
    if (projectId) localStorage.setItem(KEY, projectId);
    else localStorage.removeItem(KEY);
    emit();
  },
};

export function usePlatformProject() {
  return useSyncExternalStore(platformStore.subscribe, platformStore.get, platformStore.get);
}
