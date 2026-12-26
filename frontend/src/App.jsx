import React, { useEffect, useMemo, useReducer, useRef, useState } from "react";
import {
  AssistantRuntimeProvider,
  AuiConfig,
  Suggestions,
  Tools,
  useLocalRuntime,
} from "@assistant-ui/react";
import { Activity, CheckCircle2, XCircle } from "lucide-react";

import { createResearchAdapter } from "./researchAdapter.js";
import { CLARIFY_TOOL_NAME, clarifyToolkit } from "./components/clarify-tool.aui";
import { Thread } from "./components/thread.aui";
import { PlatformHeader } from "./components/PlatformHeader.jsx";
import ProgressTimeline from "./components/ProgressTimeline.jsx";
import SidebarCard from "./components/SidebarCard.jsx";
import SourcesPanel from "./components/SourcesPanel.jsx";
import TranslationPage from "./translation/TranslationPage.jsx";
import ProjectsPage from "./project/ProjectsPage.jsx";
import ProjectPage from "./project/ProjectPage.jsx";
import { getPlatformProject } from "./platformApi.js";
import { platformStore } from "./platformStore.js";

const EXAMPLES = [
  "What are best practices for building multi-agent deep-research systems?",
  "Compare the current leading approaches to agentic web browsing.",
  "State of the art in retrieval-augmented generation for long documents.",
];

const SUGGESTIONS_CONFIG = AuiConfig({
  suggestions: Suggestions(EXAMPLES),
  tools: Tools({ toolkit: clarifyToolkit }),
});

// The clarification step is a human-in-the-loop tool call: the run pauses on
// `ask_clarifications` until the rendered form supplies its result.
const RUNTIME_OPTIONS = { unstable_humanToolNames: [CLARIFY_TOOL_NAME] };

const initialState = {
  query: "",
  phase: "idle", // idle | clarifying | running | done | error
  stage: "",
  clarification: null, // { query, questions } while awaiting the user's guidance
  subtopics: [],
  sections: [],
  sources: [],
  caveats: [], // reviewer caveats flagged between research rounds
  error: null,
  warnings: [],
};

function upsert(list, id, patch) {
  const idx = list.findIndex((s) => s.id === id);
  if (idx === -1) return [...list, { id, actions: [], status: "pending", ...patch }];
  const next = list.slice();
  next[idx] = { ...next[idx], ...patch };
  return next;
}

// Section writers reuse the "subtopic" field for their search/read events, so
// route an event id to whichever list actually owns it.
function listKey(state, id) {
  if (state.subtopics.some((s) => s.id === id)) return "subtopics";
  if (state.sections.some((s) => s.id === id)) return "sections";
  return null;
}

function patchItem(state, id, patch) {
  const key = listKey(state, id);
  if (!key) return state;
  return { ...state, [key]: upsert(state[key], id, patch) };
}

function findItem(state, id) {
  return (
    state.subtopics.find((s) => s.id === id) ||
    state.sections.find((s) => s.id === id) ||
    null
  );
}

function reducer(state, ev) {
  switch (ev.type) {
    case "run_reset":
      return { ...initialState, query: ev.query || "", phase: "running", stage: "Starting research run" };
    case "clarify_start":
      return {
        ...initialState,
        query: ev.query || "",
        phase: "clarifying",
        stage: "Preparing questions",
        clarification: null,
      };
    case "clarifying":
      return {
        ...initialState,
        query: ev.query || "",
        phase: "clarifying",
        stage: "Waiting for your guidance",
        clarification: { query: ev.query || "", questions: ev.questions || [] },
      };
    case "status":
      return { ...state, stage: ev.message || state.stage };
    case "plan":
      return {
        ...state,
        subtopics: (ev.subtopics || []).map((s) => ({ ...s, actions: [], status: "pending" })),
      };
    case "followup_plan": {
      // The critic's follow-up topics join the round-1 ones in the timeline;
      // append (deduped by id) instead of replacing.
      const additions = (ev.subtopics || [])
        .filter((s) => s?.id && !state.subtopics.some((t) => t.id === s.id))
        .map((s) => ({ ...s, actions: [], status: "pending" }));
      return additions.length
        ? { ...state, subtopics: [...state.subtopics, ...additions] }
        : state;
    }
    case "critique":
      return { ...state, caveats: [...state.caveats, ...(ev.caveats || [])] };
    case "outline":
      return {
        ...state,
        sections: (ev.sections || []).map((s) => ({ ...s, actions: [], status: "pending" })),
      };
    case "subagent_start":
      return { ...state, subtopics: upsert(state.subtopics, ev.id, { ...ev, status: "running" }) };
    case "section_start":
      return { ...state, sections: upsert(state.sections, ev.section, { ...ev, status: "running" }) };
    case "section_done":
      return patchItem(state, ev.section, { status: "done", chars: ev.chars });
    case "search": {
      const st = findItem(state, ev.subtopic);
      if (!st) return state;
      const actions = [...st.actions, { kind: "search", label: ev.query, count: null }];
      return patchItem(state, ev.subtopic, { actions });
    }
    case "search_results": {
      const st = findItem(state, ev.subtopic);
      if (!st) return state;
      const actions = st.actions.map((a, i) =>
        i === st.actions.length - 1 && a.kind === "search" && a.count === null
          ? { ...a, count: ev.count }
          : a,
      );
      return patchItem(state, ev.subtopic, { actions });
    }
    case "read": {
      const st = findItem(state, ev.subtopic);
      if (!st) return state;
      const actions = [...st.actions, { kind: "read", label: ev.url, url: ev.url, done: false }];
      return patchItem(state, ev.subtopic, { actions });
    }
    case "read_done": {
      const st = findItem(state, ev.subtopic);
      if (!st) return state;
      const actions = st.actions.map((a) =>
        a.kind === "read" && a.url === ev.url ? { ...a, done: true, title: ev.title } : a,
      );
      return patchItem(state, ev.subtopic, { actions });
    }
    case "subagent_done":
      return {
        ...state,
        subtopics: upsert(state.subtopics, ev.subtopic, { status: "done", chars: ev.chars }),
      };
    case "warning":
      return { ...state, warnings: [...state.warnings, ev.message] };
    case "sources":
      return { ...state, sources: ev.sources || [] };
    case "done": {
      // The run is over: settle anything still marked running (a lost/missing
      // completion event must not leave a spinner next to a published report).
      const settle = (list) =>
        list.map((s) =>
          s.status === "done"
            ? s
            : {
                ...s,
                status: "done",
                actions: s.actions.map((a) =>
                  a.kind === "read" && !a.done ? { ...a, done: true } : a,
                ),
              },
        );
      return {
        ...state,
        phase: "done",
        stage: "Complete",
        subtopics: settle(state.subtopics),
        sections: settle(state.sections),
        sources: ev.sources || state.sources,
      };
    }
    case "error":
      return { ...state, phase: "error", error: ev.message || "Unknown error" };
    default:
      return state;
  }
}

// Hash routes form a hierarchy: Projects → project → task.
//   #/                          projects landing
//   #/p/{projectId}             project detail (tasks + books)
//   #/p/{id}/research           research task workspace
//   #/p/{id}/translation        translation workspace
//   #/p/{id}/translation/{job}  translation job workspace
function parseRoute() {
  const h = window.location.hash;
  let m;
  if ((m = h.match(/^#\/p\/([^/]+)\/translation\/([^/]+)/))) {
    return { view: "translation", projectId: m[1], jobId: m[2] };
  }
  if ((m = h.match(/^#\/p\/([^/]+)\/translation/))) {
    return { view: "translation", projectId: m[1], jobId: null };
  }
  if ((m = h.match(/^#\/p\/([^/]+)\/research/))) {
    return { view: "research", projectId: m[1] };
  }
  if ((m = h.match(/^#\/p\/([^/]+)/))) {
    return { view: "project", projectId: m[1] };
  }
  if (h.startsWith("#/research") || h.startsWith("#/translation") || h.startsWith("#/project")) {
    return { view: "legacy" };
  }
  return { view: "projects" };
}

export default function App() {
  const [run, dispatch] = useReducer(reducer, initialState);
  const adapter = useMemo(() => createResearchAdapter(dispatch), []);
  const runtime = useLocalRuntime(adapter, RUNTIME_OPTIONS);
  // Lightweight hash routing: #/translation and #/project are the other views.
  const [route, setRoute] = useState(() => parseRoute());
  useEffect(() => {
    const onHash = () => setRoute(parseRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Old top-tab hashes fall back to the current project (or the landing page).
  useEffect(() => {
    if (route.view !== "legacy") return;
    const projectId = platformStore.get().projectId;
    window.location.hash = projectId ? `#/p/${projectId}` : "#/";
  }, [route]);

  if (route.view === "projects") {
    return <ProjectsPage />;
  }
  if (route.view === "translation") {
    return <TranslationPage projectId={route.projectId} jobId={route.jobId} />;
  }
  if (route.view === "project") {
    return <ProjectPage projectId={route.projectId} />;
  }
  if (route.view === "research") {
    return (
      <AssistantRuntimeProvider runtime={runtime} config={SUGGESTIONS_CONFIG}>
        <AppShell run={run} projectId={route.projectId} />
      </AssistantRuntimeProvider>
    );
  }
  return null; // legacy redirect in flight
}

function AppShell({ run, projectId }) {
  const elapsed = useElapsed(run.phase);

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <Header projectId={projectId} />
      <div className="flex min-h-0 flex-1">
        <main className="flex min-h-0 min-w-0 flex-1 flex-col">
          <Thread components={{ Welcome: ResearchWelcome }} />
        </main>
        <ResearchSidebar run={run} elapsed={elapsed} />
      </div>
    </div>
  );
}

function useElapsed(phase) {
  const [elapsed, setElapsed] = useState(0);
  const startRef = useRef(0);

  useEffect(() => {
    if (phase !== "running") return undefined;
    startRef.current = Date.now();
    setElapsed(0);
    const id = setInterval(() => setElapsed((Date.now() - startRef.current) / 1000), 500);
    return () => clearInterval(id);
  }, [phase]);

  return elapsed;
}

function Header({ projectId }) {
  const [project, setProject] = useState(null);

  // The run must attach to the project this workspace belongs to.
  useEffect(() => {
    if (projectId) platformStore.setProject(projectId);
  }, [projectId]);

  useEffect(() => {
    if (!projectId) return undefined;
    let alive = true;
    getPlatformProject(projectId)
      .then((p) => alive && setProject(p))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [projectId]);

  return (
    <PlatformHeader
      items={[
        { label: "Projects", href: "#/" },
        project ? { label: project.name, href: `#/p/${projectId}` } : null,
        { label: "Deep research" },
      ].filter(Boolean)}
    />
  );
}

function ResearchWelcome() {
  return (
    <div className="mb-6 flex flex-col gap-1.5 px-2">
      <p className="animate-in fade-in slide-in-from-bottom-1 fill-mode-both text-3xl font-semibold tracking-tight duration-200 motion-reduce:animate-none">
        Ask a{" "}
        <span className="bg-gradient-to-r from-primary to-[oklch(0.78_0.14_320)] bg-clip-text text-transparent">
          research question
        </span>
      </p>
      <p className="max-w-xl text-sm leading-relaxed text-muted-foreground">
        The agent asks a few clarifying questions, then plans subtopics, dispatches parallel
        researchers, and writes a cited report — progress and sources stream into the side panel.
      </p>
    </div>
  );
}

function ResearchSidebar({ run, elapsed }) {
  return (
    <aside className="hidden min-h-0 w-[360px] shrink-0 border-l bg-muted/20 lg:flex xl:w-[400px]">
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto overscroll-contain p-4 [scrollbar-gutter:stable] [scrollbar-width:thin] [&>*]:shrink-0">
        <RunSummary run={run} elapsed={elapsed} />
        <ClarificationCard clarification={run.clarification} />
        <CaveatsCard caveats={run.caveats} />
        <ProgressTimeline run={run} />
        <SourcesPanel sources={run.sources} />
      </div>
    </aside>
  );
}

function CaveatsCard({ caveats }) {
  if (!caveats?.length) return null;
  return (
    <SidebarCard title="Reviewer caveats" defaultOpen cardClassName="ring-amber-500/25">
      <div className="flex flex-col gap-2">
        <p className="text-xs text-muted-foreground">
          The reviewer flagged these gaps in the research so far; follow-up topics
          were dispatched to close them.
        </p>
        <ul className="flex list-disc flex-col gap-1.5 ps-4 text-xs">
          {caveats.map((caveat, i) => (
            <li key={i} className="leading-relaxed">
              {caveat}
            </li>
          ))}
        </ul>
      </div>
    </SidebarCard>
  );
}

function ClarificationCard({ clarification }) {
  if (!clarification?.questions?.length) return null;
  return (
    <SidebarCard title="Guidance needed" defaultOpen cardClassName="ring-primary/30">
      <div className="flex flex-col gap-2">
        <p className="text-xs text-muted-foreground">
          Answer the questions in the form in the chat to steer the research, or
          skip straight to researching.
        </p>
        <ol className="flex list-decimal flex-col gap-1.5 ps-4 text-xs">
          {clarification.questions.map((question, i) => (
            <li key={i} className="leading-relaxed">
              {question}
            </li>
          ))}
        </ol>
      </div>
    </SidebarCard>
  );
}

function RunSummary({ run, elapsed }) {
  const { phase, query, stage, error, clarification } = run;
  const icon =
    phase === "running" || phase === "clarifying" ? (
      <Activity className="size-4 animate-pulse text-primary" />
    ) : phase === "done" ? (
      <CheckCircle2 className="size-4 text-emerald-500" />
    ) : phase === "error" ? (
      <XCircle className="size-4 text-destructive" />
    ) : (
      <Activity className="size-4 text-muted-foreground" />
    );

  const label =
    phase === "idle"
      ? "Ready"
      : phase === "clarifying"
        ? clarification?.questions?.length
          ? "Awaiting your guidance"
          : "Preparing questions"
        : phase === "done"
          ? "Complete"
          : phase === "error"
            ? "Failed"
            : "Researching";

  return (
    <SidebarCard
      title={
        <>
          {icon}
          {label}
        </>
      }
      meta={
        phase === "running" ? (
          <span className="font-mono text-xs text-muted-foreground">
            {elapsed.toFixed(0)}s
          </span>
        ) : null
      }
      cardClassName={
        phase === "running" || phase === "clarifying"
          ? "ring-primary/30"
          : phase === "error"
            ? "ring-destructive/30"
            : undefined
      }
    >
      <div className="flex flex-col gap-1">
        {query ? (
          <p className="line-clamp-3 text-xs text-muted-foreground">{query}</p>
        ) : (
          <p className="text-xs text-muted-foreground">Ask a question to start a run.</p>
        )}
        {(phase === "running" || phase === "clarifying") && stage && (
          <p className="text-xs text-muted-foreground">{stage}</p>
        )}
        {error && <p className="text-xs text-destructive">{error}</p>}
      </div>
    </SidebarCard>
  );
}
