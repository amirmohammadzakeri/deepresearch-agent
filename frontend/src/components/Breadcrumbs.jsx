import { ChevronRight } from "lucide-react";
import { cn } from "cn";

/**
 * Breadcrumb navigation — the platform's single navigation mechanism
 * (Projects → project → task). Items without an `href` render as the
 * current page.
 */
function Breadcrumbs({ items, className }) {
  return (
    <nav
      aria-label="Breadcrumb"
      data-slot="breadcrumbs"
      className={cn("flex min-w-0 items-center gap-0.5 text-xs", className)}
    >
      {items.map((item, i) => {
        const current = i === items.length - 1;
        return (
          <span key={i} className="flex min-w-0 items-center gap-0.5">
            {i > 0 && (
              <ChevronRight aria-hidden="true" className="size-3 shrink-0 text-muted-foreground" />
            )}
            {item.href && !current ? (
              <a
                href={item.href}
                className="max-w-48 truncate rounded-md px-1.5 py-0.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                {item.label}
              </a>
            ) : (
              <span
                aria-current={current ? "page" : undefined}
                className="max-w-48 truncate px-1.5 py-0.5 font-medium text-foreground"
              >
                {item.label}
              </span>
            )}
          </span>
        );
      })}
    </nav>
  );
}

export { Breadcrumbs };
