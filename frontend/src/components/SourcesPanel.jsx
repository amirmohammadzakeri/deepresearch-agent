import React from "react";

import { Badge } from "@/components/ui/badge";
import SidebarCard from "@/components/SidebarCard";

function domain(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export default function SourcesPanel({ sources }) {
  return (
    <SidebarCard
      title="Sources"
      meta={
        <Badge variant="secondary" className="font-normal">
          {sources.length}
        </Badge>
      }
    >
      {sources.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Sources appear here as pages are read.
        </p>
      ) : (
        <ol className="flex flex-col gap-1">
          {sources.map((source) => (
            <li key={source.url}>
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer noopener"
                className="block rounded-md px-2 py-1.5 transition-colors hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
              >
                <span className="line-clamp-2 text-sm">{source.title || source.url}</span>
                <span className="mt-0.5 block truncate font-mono text-[10px] text-muted-foreground">
                  {source.domain || domain(source.url)}
                </span>
              </a>
            </li>
          ))}
        </ol>
      )}
    </SidebarCard>
  );
}

