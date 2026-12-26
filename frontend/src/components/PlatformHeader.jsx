import React, { useEffect, useState } from "react";
import { Breadcrumbs } from "@/components/Breadcrumbs";
import { Badge } from "@/components/ui/badge";
import { cn } from "cn";

/** Live LLM badge from the backend health endpoint. */
function ModelBadge() {
  const [info, setInfo] = useState(null);
  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then(setInfo)
      .catch(() => {});
  }, []);
  if (!info) return null;
  return (
    <Badge variant="outline" className="gap-1.5 font-mono font-normal" title={info.base_url}>
      <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
      {info.model}
    </Badge>
  );
}

/**
 * The platform navbar — identical on every page: brand mark, breadcrumbs,
 * live model badge. Sticky so it stays put while content scrolls.
 */
export function PlatformHeader({ items, className }) {
  return (
    <header
      className={cn(
        "sticky top-0 z-40 flex shrink-0 items-center justify-between gap-4 border-b bg-background/90 px-5 py-3 backdrop-blur",
        className,
      )}
    >
      <div className="flex min-w-0 items-center gap-3">
        <span
          aria-hidden="true"
          className="grid size-9 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-primary/25 to-primary/5 text-lg text-primary ring-1 ring-inset ring-primary/25"
        >
          ◈
        </span>
        <Breadcrumbs items={items} />
      </div>
      <ModelBadge />
    </header>
  );
}
