import React, { useCallback, useEffect, useState } from "react";
import { ArrowRight, FolderOpen, Languages, Loader2, Plus, Telescope } from "lucide-react";

import { PlatformHeader } from "@/components/PlatformHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { createPlatformProject, listPlatformProjects } from "@/platformApi";
import { platformStore } from "@/platformStore";

/**
 * Platform landing page: the projects list. Pick a project or create one —
 * every task (research / translation) lives inside a project.
 */
export default function ProjectsPage() {
  const [projects, setProjects] = useState(null); // null = still loading
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const { projects: rows } = await listPlatformProjects();
      setProjects(rows);
    } catch (err) {
      setError(String(err.message || err));
      setProjects([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="flex h-dvh flex-col bg-background text-foreground">
      <PlatformHeader items={[{ label: "Projects" }]} />
      {error && (
        <div className="border-b bg-destructive/10 px-5 py-2 text-xs text-destructive">{error}</div>
      )}
      <main className="min-h-0 flex-1 overflow-y-auto p-5 [scrollbar-width:thin]">
        <div className="mx-auto flex max-w-4xl flex-col gap-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-xl font-semibold tracking-tight">Projects</h2>
            <NewProjectDialog onCreated={load} />
          </div>
          {!projects ? (
            <div className="grid place-items-center py-20">
              <Loader2 className="size-6 animate-spin text-muted-foreground" />
            </div>
          ) : projects.length === 0 ? (
            <EmptyState />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {projects.map((p) => (
                <ProjectCard key={p.id} project={p} />
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

function ProjectCard({ project }) {
  const open = () => {
    platformStore.setProject(project.id);
    window.location.hash = `#/p/${project.id}`;
  };

  const tasks = project.tasks || [];
  const research = tasks.filter((t) => t.type === "research").length;
  const translation = tasks.filter((t) => t.type === "translation").length;

  return (
    <Card className="transition-colors hover:border-ring">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <FolderOpen className="size-4 text-primary" />
          <button type="button" onClick={open} className="min-w-0 truncate text-start hover:underline">
            {project.name}
          </button>
        </CardTitle>
        <CardAction>
          <Button size="icon-sm" variant="ghost" aria-label={`Open ${project.name}`} onClick={open}>
            <ArrowRight />
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent className="flex items-center gap-2">
        <Badge variant="outline" className="gap-1 text-[10px] font-normal">
          <Telescope className="size-3" /> {research} research
        </Badge>
        <Badge variant="outline" className="gap-1 text-[10px] font-normal">
          <Languages className="size-3" /> {translation} translation
        </Badge>
        <Badge variant="outline" className="gap-1 text-[10px] font-normal">
          {(project.book_ids || []).length} books
        </Badge>
        <span className="ms-auto font-mono text-[10px] text-muted-foreground">
          {project.created_at?.slice(0, 10)}
        </span>
      </CardContent>
    </Card>
  );
}

function NewProjectDialog({ onCreated }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const create = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const project = await createPlatformProject(name.trim());
      setOpen(false);
      setName("");
      onCreated?.();
      platformStore.setProject(project.id);
      window.location.hash = `#/p/${project.id}`;
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !busy && setOpen(v)}>
      <DialogTrigger render={<Button size="sm"><Plus data-icon="inline-start" /> New project</Button>} />
      <DialogContent className="sm:max-w-sm">
        <DialogHeader>
          <DialogTitle>New project</DialogTitle>
          <DialogDescription>
            Projects group your books, research runs, and translation tasks.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={create} className="flex flex-col gap-3">
          <Input
            autoFocus
            placeholder="Project name…"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          {error && <p className="text-xs text-destructive">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy || !name.trim()}>
              {busy && <Loader2 className="size-3.5 animate-spin" />}
              Create
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function EmptyState() {
  return (
    <div className="grid place-items-center rounded-xl border border-dashed py-16 text-center">
      <FolderOpen className="size-10 text-muted-foreground/40" />
      <p className="mt-3 text-sm font-medium">No projects yet</p>
      <p className="mt-1 max-w-xs text-xs leading-relaxed text-muted-foreground">
        Create your first project above, then run deep research or expert translation inside it.
      </p>
    </div>
  );
}
