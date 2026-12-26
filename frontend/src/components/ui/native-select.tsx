import * as React from "react"
import { ChevronDownIcon } from "lucide-react"
import { cn } from "cn"

function NativeSelect({ className, children, ...props }: React.ComponentProps<"select">) {
  return (
    <div
      data-slot="native-select-wrapper"
      className="relative flex w-fit items-center has-[[data-slot=native-select]]:w-full"
    >
      <select
        data-slot="native-select"
        className={cn(
          "flex h-8 w-full min-w-0 appearance-none items-center justify-between gap-2 rounded-lg border border-border bg-transparent px-2.5 py-1 pe-7 text-sm shadow-xs transition-[color,box-shadow] outline-none select-none",
          "placeholder:text-muted-foreground",
          "focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50",
          "disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50",
          "aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40",
          className
        )}
        {...props}
      >
        {children}
      </select>
      <ChevronDownIcon
        aria-hidden="true"
        className="pointer-events-none absolute end-2 size-4 text-muted-foreground"
      />
    </div>
  )
}

export { NativeSelect }
