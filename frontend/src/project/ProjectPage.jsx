import React, { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  FolderOpen,
  Languages,
  Loader2,
  Plus,
  Telescope,
  XCircle,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { PlatformHeader } from "@/components/PlatformHeader";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { getPlatformProject } from "@/platformApi";
import { platformStore } from "@/platformStore";
import { getRun } from "../api";

/**
 * Project detail: the tasks this project produced. Route: #/p/{projectId}.
 * Each task is one unit of agent work — "research" (deep-research run) or
 * "translation" (a translation job).
 */
export default function ProjectPage({ projectId }) {
  const [project, setProject] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (projectId) platformStore.setProject(projectId);
  }, [projectId]);

  const load = useCallback(async () => {
    if (!projectId) return;
    try {
      setProject(await getPlatformProject(projectId));
    } catch (err) {
      setError(String(err.message || err));
    }
  }, [projectId]);

  useEffect(() => {
    setProject(null);
    setError(null);
    load();
  }, [load]);

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <PlatformHeader
        items={[
          { label: "Projects", href: "#/" },
          { label: project?.name || "…" },
        ]}
      />
      {error && (
        <div className="border-b bg-destructive/10 px-5 py-2 text-xs text-destructive">{error}</div>
      )}
      <main className="min-h-0 flex-1 overflow-y-auto p-5 [scrollbar-width:thin]">
        {!projectId ? (
          <EmptyState />
        ) : !project ? (
          error ? (
            <EmptyState />
          ) : (
            <div className="grid place-items-center py-20">
              <Loader2 className="size-6 animate-spin text-muted-foreground" />
            </div>
          )
        ) : (
          <div className="mx-auto flex max-w-4xl flex-col gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <NewTaskDialog projectId={projectId} />
              <span className="ms-auto font-mono text-xs text-muted-foreground">
                since {project.created_at}
              </span>
            </div>
            <TasksCard projectId={projectId} tasks={project.tasks || []} />
            <BooksCard books={project.books || []} />
          </div>
        )}
      </main>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="grid place-items-center py-20 text-center">
      <FolderOpen className="size-10 text-muted-foreground/40" />
      <p className="mt-3 text-sm font-medium">Project not found</p>
      <Button size="sm" variant="outline" className="mt-3" onClick={() => (window.location.hash = "#/")}>
        Back to projects
      </Button>
    </div>
  );
}

function NewTaskDialog({ projectId }) {
  const [open, setOpen] = useState(false);

  const go = (hash) => {
    setOpen(false);
    window.location.hash = hash;
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm"><Plus data-icon="inline-start" /> New task</Button>} />
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>New task</DialogTitle>
          <DialogDescription>Choose what this task should run.</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={() => go(`#/p/${projectId}/research`)}
            className="flex items-center gap-3 rounded-lg border px-3 py-2.5 text-start transition-colors hover:bg-muted"
          >
            <Telescope className="size-4 shrink-0 text-primary" />
            <span className="min-w-0">
              <span className="block text-sm font-medium">Deep research</span>
              <span className="block text-xs text-muted-foreground">
                Multi-agent web research with a cited report
              </span>
            </span>
          </button>
          <button
            type="button"
            onClick={() => go(`#/p/${projectId}/translation`)}
            className="flex items-center gap-3 rounded-lg border px-3 py-2.5 text-start transition-colors hover:bg-muted"
          >
            <Languages className="size-4 shrink-0 text-primary" />
            <span className="min-w-0">
              <span className="block text-sm font-medium">Translation</span>
              <span className="block text-xs text-muted-foreground">
                Author-aware translation with review and versioned exports
              </span>
            </span>
          </button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function TasksCard({ projectId, tasks }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <FolderOpen className="size-4 text-primary" />
          Tasks
          <Badge variant="outline" className="text-[10px] font-normal">
            {tasks.length}
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent>
        {tasks.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            No tasks yet. Start a deep research run or a translation job — both land here.
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Type</TableHead>
                <TableHead className="w-full">Task</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tasks.map((t) => (
                <TaskRow key={t.id} projectId={projectId} task={t} />
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}

function TaskRow({ projectId, task }) {
  const [open, setOpen] = useState(false);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);

  const isResearch = task.type === "research";
  const isOpen = isResearch && open;

  const toggle = async () => {
    if (!isResearch) return;
    const next = !open;
    setOpen(next);
    if (next && !report) {
      setLoading(true);
      try {
        const snap = await getRun(task.ref_id);
        setReport(snap.report || "(no report yet)");
      } catch {
        setReport("(could not load report)");
      } finally {
        setLoading(false);
      }
    }
  };

  return (
    <>
      <TableRow
        className={cn("hover:bg-muted/50", isResearch && "cursor-pointer")}
        onClick={isResearch ? toggle : () => (window.location.hash = `#/p/${projectId}/translation/${task.ref_id}`)}
      >
        <TableCell>
          <Badge variant="outline" className="gap-1 text-[10px] font-normal">
            {isResearch ? <Telescope className="size-3" /> : <Languages className="size-3" />}
            {isResearch ? "deep research" : "translation"}
          </Badge>
        </TableCell>
        <TableCell className="max-w-[340px] whitespace-normal" title={task.title}>
          {task.title}
        </TableCell>
        <TableCell>
          <StatusBadge status={task.status} />
        </TableCell>
        <TableCell className="font-mono text-xs text-muted-foreground">
          {task.created_at?.slice(0, 16).replace("T", " ")}
        </TableCell>
      </TableRow>
      {isOpen && (
        <TableRow className="hover:bg-transparent">
          <TableCell colSpan={4} className="bg-muted/30">
            {loading ? (
              <Loader2 className="size-4 animate-spin text-muted-foreground" />
            ) : (
              <div className="prose-sm max-w-none [&_a]:text-primary [&_h1]:mb-1.5 [&_h1]:mt-2 [&_h1]:text-sm [&_h1]:font-semibold [&_h2]:mb-1.5 [&_h2]:mt-2 [&_h2]:text-sm [&_h2]:font-semibold [&_h3]:mb-1 [&_h3]:mt-2 [&_h3]:text-xs [&_h3]:font-semibold [&_li]:my-0.5 [&_p]:my-1.5 [&_ul]:list-disc [&_ul]:ps-4">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{report}</ReactMarkdown>
              </div>
            )}
          </TableCell>
        </TableRow>
      )}
    </>
  );
}

function StatusBadge({ status }) {
  const ok = status === "done" || status === "completed";
  const bad = status === "error" || status === "missing";
  return (
    <Badge variant="outline" className="gap-1 text-[10px] font-normal">
      {ok && <CheckCircle2 className="size-3 text-emerald-500" />}
      {bad && <XCircle className="size-3 text-destructive" />}
      {status}
    </Badge>
  );
}

function BooksCard({ books }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <BookOpen className="size-4 text-primary" />
          Books
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-1.5">
        {books.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No books imported into this project yet — import one from a translation task.
          </p>
        )}
        {books.map((b) => (
          <div key={b.id} className="flex items-center justify-between gap-2 text-xs">
            <span className="min-w-0 truncate font-medium">{b.title}</span>
            <span className="shrink-0 text-muted-foreground">
              {b.language || "??"} · {b.passage_count} passages
            </span>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
