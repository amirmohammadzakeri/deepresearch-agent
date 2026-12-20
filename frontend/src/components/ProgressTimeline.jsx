import React from "react";
import {
  Circle,
  FileText,
  Loader2,
  Search,
  CheckCircle2,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import SidebarCard from "@/components/SidebarCard";

function StatusDot({ status }) {
  if (status === "done") return <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-500" />;
  if (status === "running")
    return <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-primary motion-reduce:animate-none" />;
  return <Circle className="mt-0.5 size-4 shrink-0 text-muted-foreground/50" />;
}

function host(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function ActionRow({ action }) {
  if (action.kind === "search") {
    return (
      <li className="flex items-start gap-2">
        <Search className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
        <span className="min-w-0 flex-1 text-xs">
          <span className="text-foreground/80">{action.label}</span>
          {action.count != null && (
            <span className="text-muted-foreground"> · {action.count} results</span>
          )}
        </span>
      </li>
    );
  }
  return (
    <li className="flex items-start gap-2">
      {action.done ? (
        <FileText className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
      ) : (
        <Loader2
          className="mt-0.5 size-3.5 shrink-0 animate-spin text-primary motion-reduce:animate-none"
          aria-hidden="true"
        />
      )}
      <span className="min-w-0 flex-1 text-xs">
        <span className="line-clamp-1 text-foreground/80">{action.title || host(action.url)}</span>
        <span className="line-clamp-1 font-mono text-[10px] text-muted-foreground">{action.url}</span>
      </span>
    </li>
  );
}

function Subagent({ subtopic }) {
  return (
    <div
      className={cn(
        "rounded-lg border bg-background/40 p-3",
        subtopic.status === "running" && "border-primary/40",
        subtopic.status === "done" && "border-border",
      )}
    >
      <div className="flex items-start gap-2">
        <StatusDot status={subtopic.status} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <Badge variant="outline" className="font-mono text-[10px] font-normal">
              {subtopic.id}
            </Badge>
            <span className="truncate text-sm font-medium">{subtopic.title}</span>
          </div>
          {subtopic.objective && (
            <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-muted-foreground">
              {subtopic.objective}
            </p>
          )}
        </div>
        {subtopic.status === "done" && subtopic.chars != null && (
          <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
            {subtopic.chars}c
          </span>
        )}
      </div>
      {subtopic.actions.length > 0 && (
        <ul className="mt-2.5 flex flex-col gap-1.5 border-l border-border ps-3">
          {subtopic.actions.map((action, i) => (
            <ActionRow action={action} key={i} />
          ))}
        </ul>
      )}
    </div>
  );
}

export default function ProgressTimeline({ run }) {
  const { subtopics, sections = [], phase } = run;

  return (
    <SidebarCard
      title="Research progress"
      contentClassName="flex flex-col gap-3"
      meta={
        subtopics.length > 0 ? (
          <Badge variant="secondary" className="font-normal">
            {subtopics.length} topics
          </Badge>
        ) : null
      }
    >
      {subtopics.length === 0 && phase === "running" && (
        <div className="flex flex-col gap-2">
          <div className="h-3 w-11/12 animate-pulse rounded-full bg-muted motion-reduce:animate-none" />
          <div className="h-3 w-3/5 animate-pulse rounded-full bg-muted motion-reduce:animate-none" />
        </div>
      )}
      {subtopics.length === 0 && phase !== "running" && (
        <p className="text-sm text-muted-foreground">
          Topics appear here once the agent has planned its research.
        </p>
      )}
      <div className="flex flex-col gap-3">
        {subtopics.map((subtopic) => (
          <Subagent subtopic={subtopic} key={subtopic.id} />
        ))}
      </div>

      {sections.length > 0 && (
        <div className="mt-1 flex flex-col gap-3 border-t pt-3">
          <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Report sections
          </span>
          {sections.map((section) => (
            <Subagent
              subtopic={{ ...section, objective: section.focus }}
              key={section.id}
            />
          ))}
        </div>
      )}
    </SidebarCard>
  );
}
