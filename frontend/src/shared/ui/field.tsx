import * as React from "react"

import { cn } from "@/shared/lib/utils"
import { Label } from "@/shared/ui/label"

/** A label, a control and an optional hint or error, wired together for screen readers. */
function Field({
  label,
  hint,
  error,
  htmlFor,
  className,
  children,
}: {
  label: React.ReactNode
  htmlFor: string
  hint?: React.ReactNode
  error?: string | null
  className?: string
  children: React.ReactNode
}) {
  return (
    <div className={cn("grid gap-1.5", className)}>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && !error ? <p id={`${htmlFor}-hint`} className="text-muted-foreground text-xs">{hint}</p> : null}
      {error ? <p id={`${htmlFor}-error`} role="alert" className="text-destructive text-xs">{error}</p> : null}
    </div>
  )
}

/** A form-level error or success message. */
function FormMessage({ tone = "error", children }: { tone?: "error" | "success" | "info"; children: React.ReactNode }) {
  if (!children) return null
  return (
    <p
      role={tone === "error" ? "alert" : "status"}
      className={cn(
        "rounded-lg px-3 py-2 text-sm",
        tone === "error" && "bg-destructive/10 text-destructive",
        tone === "success" && "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400",
        tone === "info" && "bg-muted text-muted-foreground"
      )}
    >
      {children}
    </p>
  )
}

export { Field, FormMessage }
