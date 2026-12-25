import React, { useState } from "react";
import { ChevronDown } from "lucide-react";

import { cn } from "@/lib/utils";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { collapsePanel } from "@/components/surfaces";
import {
  CollapsibleContent,
  CollapsibleRoot,
  CollapsibleTrigger,
} from "@/components/collapsible-root";

const ANIMATION_DURATION = 200;

/**
 * A sidebar box with a clickable header that expands/collapses its body.
 *
 * `title` and `meta` render on the header row (meta sits next to the chevron,
 * on the right). The body is a normal shadcn `CardContent`, so it is not part
 * of the flex column's gap while collapsed.
 */
export default function SidebarCard({
  title,
  meta,
  defaultOpen = true,
  className,
  cardClassName,
  contentClassName,
  children,
}) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <CollapsibleRoot
      open={open}
      onOpenChange={setOpen}
      className={cn("group/section block shrink-0", className)}
      style={{ "--animation-duration": `${ANIMATION_DURATION}ms` }}
    >
      <Card className={cn("gap-0 transition-[box-shadow,ring-color] duration-200", cardClassName)}>
        <CardHeader>
          <CardTitle>
            <CollapsibleTrigger className="group/trigger -mx-1 flex w-full cursor-pointer items-center justify-between gap-2 rounded-md px-1 py-0.5 text-start outline-none transition-colors focus-visible:ring-1 focus-visible:ring-ring/50">
              <span className="flex min-w-0 items-center gap-2">{title}</span>
              <span className="flex shrink-0 items-center gap-2 text-muted-foreground">
                {meta}
                <ChevronDown
                  aria-hidden="true"
                  className={cn(
                    "size-4 shrink-0 transition-transform duration-(--animation-duration) ease-[cubic-bezier(0.32,0.72,0,1)] motion-reduce:transition-none",
                    "-rotate-90",
                    "group-data-panel-open/trigger:rotate-0",
                  )}
                />
              </span>
            </CollapsibleTrigger>
          </CardTitle>
        </CardHeader>
        <CollapsibleContent
          className={cn(
            collapsePanel,
            "outline-none",
            "data-closed:pointer-events-none",
            "[--tw-duration:var(--animation-duration)]",
          )}
        >
          <CardContent className={cn("pt-(--card-spacing)", contentClassName)}>
            {children}
          </CardContent>
        </CollapsibleContent>
      </Card>
    </CollapsibleRoot>
  );
}
