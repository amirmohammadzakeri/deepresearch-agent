import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  Download,
  FileText,
  Languages,
  Loader2,
  Play,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { PlatformHeader } from "@/components/PlatformHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { getPlatformProject } from "@/platformApi";
import {
  createExport,
  decideReview,
  exportFileUrl,
  getProject,
  listDecisions,
  listProposals,
  listProjectExports,
  importBook,
  removeBook,
  resolveDecision,
  reviewQueue,
  runEventStreamUrl,
  showReviewTask,
  startRun,
  translateBook,
  triageProposal,
} from "../translationApi";

const LANGUAGES = ["de", "en", "fa", "fr", "es", "it", "ar", "tr"];
const SETTINGS_KEY = "platform.translationSettings";

function loadSettings() {
  try {
    return { ...defaultSettings(), ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") };
  } catch {
    return defaultSettings();
  }
}

function defaultSettings() {
  return { targetLanguage: "de", commentaryLanguage: "en", commentary: true, provider: "fixture" };
}

export default function TranslationPage({ projectId, jobId }) {
  const [project, setProject] = useState(null); // platform project detail (books + tasks)
  const [selectedBook, setSelectedBook] = useState(null); // document id
  const [settings, setSettings] = useState(loadSettings);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  const updateSettings = (patch) => {
    setSettings((s) => {
      const next = { ...s, ...patch };
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(next));
      return next;
    });
  };

  // Load this project's books + translation tasks (joined by the platform API).
  useEffect(() => {
    if (!projectId) {
      setProject(null);
      setSelectedBook(null);
      return undefined;
    }
    let alive = true;
    getPlatformProject(projectId)
      .then((p) => {
        if (!alive) return;
        setProject(p);
        // Keep the book selection valid within this project.
        setSelectedBook((cur) => (cur && p.books?.some((b) => b.id === cur) ? cur : null));
      })
      .catch((e) => alive && setError(String(e.message || e)));
    return () => {
      alive = false;
    };
  }, [projectId, reloadKey]);

  const refresh = () => setReloadKey((k) => k + 1);

  if (!projectId) {
    // Routes always carry the project; a missing one can only be a bad link.
    return null;
  }

  const translations = (project?.tasks || []).filter((t) => t.type === "translation");
  const books = project?.books || [];

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <PlatformHeader
        items={[
          { label: "Projects", href: "#/" },
          { label: project?.name || "…", href: `#/p/${projectId}` },
          { label: "Translation" },
        ]}
      />
      {error && (
        <div className="border-b bg-destructive/10 px-5 py-2 text-xs text-destructive">{error}</div>
      )}
      <div className="flex min-h-0 flex-1">
        <aside className="hidden min-h-0 w-[340px] shrink-0 flex-col gap-4 overflow-y-auto border-r bg-muted/20 p-4 [scrollbar-width:thin] md:flex">
          <BooksCard
            projectId={projectId}
            books={books}
            selectedBook={selectedBook}
            onSelectBook={setSelectedBook}
            onImported={refresh}
            onError={setError}
          />
          <JobsCard
            jobs={translations}
            onSelectJob={(id) => (window.location.hash = `#/p/${projectId}/translation/${id}`)}
          />
        </aside>

        <main className="min-h-0 min-w-0 flex-1 overflow-y-auto p-4 [scrollbar-width:thin]">
          {jobId ? (
            <JobWorkspace
              jobId={jobId}
              onBack={() => (window.location.hash = `#/p/${projectId}/translation`)}
              onRefresh={refresh}
              onError={setError}
            />
          ) : selectedBook ? (
            <TranslatePanel
              book={books.find((b) => b.id === selectedBook)}
              projectId={projectId}
              settings={settings}
              onSettings={updateSettings}
              onStarted={(newJobId) =>
                (window.location.hash = `#/p/${projectId}/translation/${newJobId}`)
              }
              onError={setError}
            />
          ) : (
            <EmptyWorkspace hasBooks={books.length > 0} />
          )}
        </main>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ left rail
function BooksCard({ projectId, books, selectedBook, onSelectBook, onImported, onError }) {
  const [file, setFile] = useState(null);
  const [language, setLanguage] = useState("en");
  const [busy, setBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef(null);

  const pickFile = (f) => {
    if (f && f.name.toLowerCase().endsWith(".docx")) setFile(f);
  };

  const submit = async () => {
    if (!file) return;
    setBusy(true);
    onError(null);
    try {
      await importBook(file, { language, role: "target", projectId });
      setFile(null);
      onImported();
    } catch (err) {
      onError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <BookOpen className="size-4 text-primary" />
          Books
        </CardTitle>
        <CardAction>
          <span className="text-[10px] text-muted-foreground">{books.length} in project</span>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div
          role="button"
          tabIndex={0}
          aria-label="Upload a .docx book"
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            pickFile(e.dataTransfer.files?.[0]);
          }}
          className={cn(
            "flex cursor-pointer flex-col items-center gap-1.5 rounded-xl border border-dashed px-3 py-5 text-center transition-colors",
            dragOver ? "border-primary bg-primary/10" : "border-border hover:bg-muted/60",
          )}
        >
          <Upload className={cn("size-5", dragOver ? "text-primary" : "text-muted-foreground")} />
          <span className="text-xs font-medium">
            {dragOver ? "Drop to import" : "Drop a .docx here"}
          </span>
          <span className="text-[11px] text-muted-foreground">or click to browse</span>
          <input
            ref={inputRef}
            type="file"
            accept=".docx"
            className="hidden"
            onChange={(e) => pickFile(e.target.files?.[0])}
          />
        </div>
        {file && (
          <div className="flex flex-col gap-2 rounded-lg border bg-background px-2.5 py-2">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="min-w-0 truncate font-medium">{file.name}</span>
              <button
                type="button"
                aria-label="Remove selected file"
                className="text-muted-foreground hover:text-destructive"
                onClick={() => setFile(null)}
              >
                <XCircle className="size-3.5" />
              </button>
            </div>
            <div className="flex items-center gap-2">
              <NativeSelect
                className="w-full"
                aria-label="Source language"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
              >
                {LANGUAGES.map((l) => (
                  <option key={l} value={l}>
                    Source: {l}
                  </option>
                ))}
              </NativeSelect>
              <Button size="sm" onClick={submit} disabled={busy}>
                {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Upload data-icon="inline-start" />}
                Import
              </Button>
            </div>
          </div>
        )}
        <div className="flex flex-col gap-1">
          {books.map((b) => (
            <div
              key={b.id}
              className={cn(
                "group flex cursor-pointer items-center justify-between gap-2 rounded-md px-2 py-1.5 text-xs transition-colors hover:bg-muted",
                b.id === selectedBook && "bg-muted font-medium",
              )}
              onClick={() => onSelectBook(b.id)}
            >
              <span className="min-w-0 truncate">
                {b.title}
                <span className="text-muted-foreground"> · {b.language || "??"}</span>
              </span>
              <button
                type="button"
                aria-label={`Remove ${b.title}`}
                className="shrink-0 text-muted-foreground opacity-0 transition-opacity hover:text-destructive group-hover:opacity-100"
                onClick={async (e) => {
                  e.stopPropagation();
                  try {
                    await removeBook(b.id);
                    if (b.id === selectedBook) onSelectBook(null);
                    onImported();
                  } catch (err) {
                    onError(String(err.message || err));
                  }
                }}
              >
                <Trash2 className="size-3.5" />
              </button>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function JobsCard({ jobs, onSelectJob }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <FileText className="size-4 text-primary" />
          Translation tasks
        </CardTitle>
        <CardAction>
          <span className="text-[10px] text-muted-foreground">{jobs.length}</span>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-1">
        {jobs.length === 0 && (
          <p className="text-xs text-muted-foreground">
            Nothing translated yet — pick a book and press Translate.
          </p>
        )}
        {jobs.map((j) => {
          // Platform task join: engine summary under `engine`, title on the task.
          const summary = j.engine || {};
          const name = summary.name || j.title;
          return (
            <button
              key={j.id}
              type="button"
              onClick={() => onSelectJob(j.ref_id)}
              className="flex flex-col gap-0.5 rounded-md px-2 py-1.5 text-start text-xs transition-colors hover:bg-muted"
            >
              <span className="flex w-full items-center justify-between gap-2">
                <span className="min-w-0 truncate">{name}</span>
                <Badge variant="outline" className="shrink-0 text-[10px] font-normal">
                  {j.status === "completed" ? "done" : j.status}
                </Badge>
              </span>
              {summary.coverage && (
                <span className="text-[10px] text-muted-foreground">
                  {Object.entries(summary.coverage)
                    .map(([k, v]) => `${v.groups_with_output}/${v.groups_total}`)
                    .join(" · ")}
                </span>
              )}
            </button>
          );
        })}
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ translate panel
function TranslatePanel({ book, projectId, settings, onSettings, onStarted, onError }) {
  const [starting, setStarting] = useState(false);

  const translate = async () => {
    setStarting(true);
    onError(null);
    try {
      const result = await translateBook({
        documentId: book.id,
        projectId,
        targetLanguage: settings.targetLanguage,
        commentaryLanguage: settings.commentaryLanguage,
        outputs: settings.commentary ? ["translation", "commentary"] : ["translation"],
        provider: settings.provider,
      });
      onStarted(result.project_id);
    } catch (err) {
      onError(String(err.message || err));
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <BookOpen className="size-4 text-primary" />
            {book.title}
          </CardTitle>
          <CardAction>
            <span className="text-xs text-muted-foreground">
              {book.passage_count} passages · {book.group_count} groups
            </span>
          </CardAction>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <p className="text-xs leading-relaxed text-muted-foreground">
            The engine drafts translation{settings.commentary ? " and commentary" : ""} group by
            group, runs deterministic quality checks, and opens review tasks wherever something
            needs a human decision. Terminology decisions the engine proposes appear under
            Terminology while it works.
          </p>
          <div className="grid grid-cols-2 gap-2">
            <NativeSelect
              aria-label="Target language"
              value={settings.targetLanguage}
              onChange={(e) => onSettings({ targetLanguage: e.target.value })}
            >
              {LANGUAGES.map((l) => (
                <option key={l} value={l}>
                  Target language: {l}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect
              aria-label="Commentary language"
              value={settings.commentaryLanguage}
              onChange={(e) => onSettings({ commentaryLanguage: e.target.value })}
            >
              {LANGUAGES.map((l) => (
                <option key={l} value={l}>
                  Commentary language: {l}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect
              aria-label="Provider"
              value={settings.provider}
              onChange={(e) => onSettings({ provider: e.target.value })}
            >
              <option value="fixture">provider: fixture (offline)</option>
              <option value="openai">provider: openai-compatible</option>
            </NativeSelect>
            <label className="flex h-8 items-center gap-1.5 rounded-lg border border-border bg-background px-2.5 text-sm text-muted-foreground">
              <input
                type="checkbox"
                checked={settings.commentary}
                onChange={(e) => onSettings({ commentary: e.target.checked })}
              />
              write commentary
            </label>
          </div>
          <Button size="lg" onClick={translate} disabled={starting} className="self-start">
            {starting ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Sparkles data-icon="inline-start" />
            )}
            Translate this book
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ job workspace
function JobWorkspace({ jobId, onBack, onRefresh, onError }) {
  const [status, setStatus] = useState(null);
  const [run, setRun] = useState(null);
  const [events, setEvents] = useState([]);
  const [starting, setStarting] = useState(false);

  const loadStatus = useCallback(async () => {
    try {
      const detail = await getProject(jobId);
      setStatus(detail.status);
    } catch (err) {
      onError(String(err.message || err));
    }
  }, [jobId, onError]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const start = async (dryRun) => {
    setStarting(true);
    onError(null);
    try {
      const result = await startRun(jobId, { dryRun });
      if (dryRun) {
        setEvents([
          { type: "plan", detail: `${result.plan.groups_pending}/${result.plan.groups_total} groups pending · ~${result.plan.estimated_model_calls} model calls` },
        ]);
      } else {
        setEvents([]);
        setRun({ run_id: result.run_id, state: "running" });
      }
    } catch (err) {
      onError(String(err.message || err));
    } finally {
      setStarting(false);
    }
  };

  const handleRunDone = useCallback(() => {
    setRun((r) => (r ? { ...r, state: "complete" } : r));
    loadStatus();
    onRefresh();
  }, [loadStatus, onRefresh]);

  return (
    <div className="flex min-h-0 flex-col gap-4">
      <div className="flex items-center gap-2">
        <Button size="xs" variant="ghost" onClick={onBack}>
          ← All books
        </Button>
      </div>
      {status && <CoverageCard status={status} />}
      <RunCard
        run={run}
        events={events}
        setEvents={setEvents}
        starting={starting}
        onStart={start}
        onDone={handleRunDone}
      />
      <ReviewCard jobId={jobId} onChanged={() => { loadStatus(); onRefresh(); }} onError={onError} />
      <TerminologyCard jobId={jobId} onChanged={() => { loadStatus(); onRefresh(); }} onError={onError} />
      <ExportsCard jobId={jobId} refreshSignal={run?.state === "complete"} onError={onError} />
    </div>
  );
}

function CoverageCard({ status }) {
  return (
    <Card>
      <CardContent className="flex flex-col gap-2 px-(--card-spacing) py-3">
        {Object.entries(status.coverage || {}).map(([outputType, cov]) => (
          <div key={outputType} className="flex items-center gap-3 text-xs">
            <span className="w-20 shrink-0 capitalize text-muted-foreground">{outputType}</span>
            <div className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary transition-[width] duration-500"
                style={{
                  width: `${cov.groups_total ? Math.round((cov.groups_with_output / cov.groups_total) * 100) : 0}%`,
                }}
              />
            </div>
            <span className="shrink-0 font-mono text-muted-foreground">
              {cov.groups_with_output}/{cov.groups_total}
              {cov.complete && <CheckCircle2 className="ml-1.5 inline size-3 text-emerald-500" />}
            </span>
          </div>
        ))}
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span>open reviews: {status.open_reviews}</span>
          <span>queued revisions: {status.open_work_items}</span>
          <span>model calls: {status.model_calls_used}</span>
        </div>
      </CardContent>
    </Card>
  );
}

function RunCard({ run, events, setEvents, starting, onStart, onDone }) {
  useEffect(() => {
    if (!run || run.state !== "running") return undefined;
    const es = new EventSource(runEventStreamUrl(run.run_id));
    es.onmessage = (m) => {
      let event;
      try {
        event = JSON.parse(m.data);
      } catch {
        return;
      }
      setEvents((prev) => [...prev, event]);
      if (event.type === "done" || event.type === "error") {
        es.close();
        onDone();
      }
    };
    es.onerror = () => {
      /* keepalive falls through; the run row refreshes on next visit */
    };
    return () => es.close();
  }, [run, setEvents, onDone]);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Play className="size-4 text-primary" />
          Run
          {run?.state === "running" && (
            <Loader2 className="size-3.5 animate-spin text-primary" aria-label="run in progress" />
          )}
        </CardTitle>
        <CardAction>
          <div className="flex gap-1.5">
            <Button size="xs" onClick={() => onStart(false)} disabled={starting}>
              {starting ? (
                <Loader2 className="size-3 animate-spin" />
              ) : (
                <Play data-icon="inline-start" />
              )}
              Continue run
            </Button>
          </div>
        </CardAction>
      </CardHeader>
      <CardContent>
        <div className="flex min-h-14 flex-col gap-1 rounded-lg bg-muted/40 p-2.5 font-mono text-[11px] leading-relaxed">
          {events.length === 0 && (
            <span className="text-muted-foreground">
              Run events stream here (start → progress → done). "Continue run" drafts remaining
              groups and processes approved revisions.
            </span>
          )}
          {events.map((e, i) => (
            <div key={i} className="flex gap-2">
              <span
                className={cn(
                  "shrink-0 font-semibold",
                  e.type === "done" && "text-emerald-500",
                  e.type === "error" && "text-destructive",
                  e.type === "progress" && "text-primary",
                )}
              >
                {e.type}
              </span>
              <span className="min-w-0 text-muted-foreground">
                {e.detail ||
                  (e.type === "progress"
                    ? Object.entries(e.coverage || {})
                        .map(([k, v]) => `${k} ${v.groups_with_output}/${v.groups_total}`)
                        .join(" · ")
                    : e.type === "error"
                      ? `${e.message}${e.remediation ? ` — ${e.remediation}` : ""}`
                      : e.result
                        ? `state=${e.result.state} groups=${e.result.groups_processed}`
                        : "")}
              </span>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ review
function ReviewCard({ jobId, onChanged, onError }) {
  const [tasks, setTasks] = useState([]);

  const load = useCallback(async () => {
    try {
      const { tasks: rows } = await reviewQueue("open");
      setTasks(rows || []);
    } catch (err) {
      onError(String(err.message || err));
    }
  }, [onError]);

  useEffect(() => {
    load();
  }, [load, jobId]);

  const decide = async (task, action, replacementText) => {
    onError(null);
    try {
      await decideReview(task.id, action, task.version, {
        note: action === "reject" || action === "dispute" ? action : "",
        replacementText,
      });
      await load();
      onChanged();
    } catch (err) {
      onError(String(err.message || err));
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          Review queue
          {tasks.length > 0 && (
            <Badge variant="outline" className="text-[10px] font-normal">
              {tasks.length}
            </Badge>
          )}
        </CardTitle>
        <CardAction>
          <Button size="xs" variant="ghost" onClick={load}>
            <RefreshCw className="size-3" />
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {tasks.length === 0 && (
          <p className="text-xs text-muted-foreground">
            Nothing waiting for you. Failed quality checks open review tasks automatically.
          </p>
        )}
        {tasks.map((t) => (
          <ReviewTaskRow key={t.id} task={t} onDecide={decide} />
        ))}
      </CardContent>
    </Card>
  );
}

function ReviewTaskRow({ task, onDecide }) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState(null);
  const [replacement, setReplacement] = useState("");
  const [editing, setEditing] = useState(false);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (next && !detail) {
      try {
        setDetail(await showReviewTask(task.id));
      } catch {
        setDetail(null);
      }
    }
  };

  const text = detail?.output?.text || "";

  return (
    <div className="rounded-lg border bg-background text-xs">
      <button
        type="button"
        onClick={toggle}
        className="flex w-full items-center justify-between gap-2 px-2.5 py-2 text-start"
      >
        <span className="min-w-0 truncate">
          <Badge variant="outline" className="mr-1.5 shrink-0 font-mono text-[10px] font-normal">
            {task.output_type}/{task.language} v{task.version}
          </Badge>
          <span className="text-muted-foreground">{task.reason || task.type}</span>
        </span>
        <span className="shrink-0 font-mono text-[10px] text-muted-foreground">{task.id}</span>
      </button>
      {open && (
        <div className="flex flex-col gap-2 border-t px-2.5 py-2">
          {text && <p className="max-h-40 overflow-y-auto whitespace-pre-wrap leading-relaxed">{text}</p>}
          {detail?.checks?.length > 0 && (
            <div className="flex flex-col gap-0.5 text-[11px] text-muted-foreground">
              {detail.checks.map((c, i) => (
                <span key={i} className={c.passed ? "" : "text-destructive"}>
                  {c.passed ? "✓" : "✗"} {c.name}: {c.details}
                </span>
              ))}
            </div>
          )}
          {editing && (
            <Textarea
              rows={6}
              value={editing ? replacement || text : replacement}
              onChange={(e) => setReplacement(e.target.value)}
              placeholder="Complete replacement content (creates a new version)"
            />
          )}
          <div className="flex flex-wrap gap-1.5">
            <Button size="xs" onClick={() => onDecide(task, "approve")}>
              <CheckCircle2 data-icon="inline-start" />
              Approve
            </Button>
            <Button size="xs" variant="outline" onClick={() => onDecide(task, "reject")}>
              <XCircle data-icon="inline-start" />
              Reject
            </Button>
            <Button size="xs" variant="outline" onClick={() => onDecide(task, "dispute")}>
              Dispute
            </Button>
            <Button
              size="xs"
              variant="ghost"
              onClick={() => {
                if (editing && replacement.trim()) {
                  onDecide(task, "edit", replacement.trim());
                  setEditing(false);
                } else {
                  setEditing((v) => !v);
                }
              }}
            >
              {editing ? "Save edit" : "Edit…"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ terminology
function TerminologyCard({ jobId, onChanged, onError }) {
  const [decisions, setDecisions] = useState([]);
  const [proposals, setProposals] = useState([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [d, p] = await Promise.all([listDecisions(jobId), listProposals(jobId)]);
      setDecisions(d.decisions || []);
      setProposals(p.proposals || []);
    } catch (err) {
      onError(String(err.message || err));
    } finally {
      setLoading(false);
    }
  }, [jobId, onError]);

  useEffect(() => {
    load();
  }, [load]);

  const resolve = async (id, action) => {
    onError(null);
    try {
      await resolveDecision(id, action, action === "accept" ? "approved in review UI" : "rejected in review UI");
      await load();
      onChanged();
    } catch (err) {
      onError(String(err.message || err));
    }
  };

  const triage = async (id, action) => {
    onError(null);
    try {
      await triageProposal(id, action, action === "accept" ? "accepted in review UI" : "rejected in review UI");
      await load();
      onChanged();
    } catch (err) {
      onError(String(err.message || err));
    }
  };

  const hasContent = decisions.length > 0 || proposals.length > 0;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Sparkles className="size-4 text-primary" />
          Terminology & revisions
          {loading && <Loader2 className="size-3.5 animate-spin text-muted-foreground" />}
        </CardTitle>
        <CardAction>
          <Button size="xs" variant="ghost" onClick={load}>
            <RefreshCw className="size-3" />
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        {!hasContent && (
          <p className="text-xs text-muted-foreground">
            As the engine translates it proposes terminology decisions and revision candidates —
            they appear here for you to resolve. Accepting one queues a revision of the affected
            passages.
          </p>
        )}
        {decisions.map((d) => (
          <div key={d.id} className="flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs">
            <span className="min-w-0 truncate">
              <Badge variant="outline" className="mr-1.5 shrink-0 font-mono text-[10px] font-normal">
                decision/{d.language}
              </Badge>
              <span className="font-medium">{d.key}</span>
              <span className="text-muted-foreground"> [{d.status}]</span>
            </span>
            {d.status === "proposed" && (
              <span className="flex shrink-0 gap-1.5">
                <Button size="xs" onClick={() => resolve(d.id, "accept")}>
                  Accept
                </Button>
                <Button size="xs" variant="outline" onClick={() => resolve(d.id, "reject")}>
                  Reject
                </Button>
              </span>
            )}
          </div>
        ))}
        {proposals.map((p) => (
          <div key={p.id} className="flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2 text-xs">
            <span className="min-w-0 truncate">
              <Badge variant="outline" className="mr-1.5 shrink-0 font-mono text-[10px] font-normal">
                {p.kind}
              </Badge>
              <span className="text-muted-foreground">{p.rationale || p.current_target_quote}</span>
              <span className="text-muted-foreground"> [{p.status}]</span>
            </span>
            {p.status === "open" && (
              <span className="flex shrink-0 gap-1.5">
                <Button size="xs" onClick={() => triage(p.id, "accept")}>
                  Accept
                </Button>
                <Button size="xs" variant="outline" onClick={() => triage(p.id, "reject")}>
                  Reject
                </Button>
              </span>
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ exports
function ExportsCard({ jobId, refreshSignal, onError }) {
  const [exports, setExports] = useState([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await listProjectExports(jobId);
      setExports(data.exports || []);
    } catch (err) {
      onError(String(err.message || err));
    }
  }, [jobId, onError]);

  useEffect(() => {
    load();
  }, [load, refreshSignal]);

  const doExport = async (state) => {
    setBusy(true);
    onError(null);
    try {
      await createExport(jobId, { state, outputs: ["translation", "commentary"], formats: ["md", "json"] });
      await load();
    } catch (err) {
      onError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Download className="size-4 text-primary" />
          Exports
        </CardTitle>
        <CardAction>
          <div className="flex gap-1.5">
            <Button size="xs" onClick={() => doExport("reviewed")} disabled={busy}>
              Export reviewed
            </Button>
            <Button size="xs" variant="outline" onClick={() => doExport("draft")} disabled={busy}>
              Draft
            </Button>
          </div>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-1.5">
        {exports.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No export bundles yet. Reviewed exports require every passage approved.
          </p>
        )}
        {exports.map((e) => (
          <div key={e.dir} className="flex items-center justify-between gap-2 text-xs">
            <span className="min-w-0 truncate font-mono text-muted-foreground">{e.dir}</span>
            <span className="flex shrink-0 items-center gap-2">
              <Badge variant="outline" className="text-[10px] font-normal">
                {e.state}
              </Badge>
              <a
                className="text-primary underline-offset-4 hover:underline"
                href={exportFileUrl(jobId, e.dir, "manifest.json")}
                target="_blank"
                rel="noreferrer"
              >
                manifest
              </a>
            </span>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ shared
function EmptyWorkspace({ hasBooks }) {
  return (
    <div className="grid h-full place-items-center">
      <div className="max-w-sm text-center">
        <Languages className="mx-auto size-10 text-muted-foreground/40" />
        <p className="mt-3 text-sm font-medium">
          {hasBooks ? "Select a book to translate it" : "Import a book to get started"}
        </p>
        <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
          {hasBooks
            ? "Pick a book on the left, choose target and commentary languages, and press Translate."
            : "Drop a .docx into the upload zone on the left — it lands in this project."}
        </p>
      </div>
    </div>
  );
}
