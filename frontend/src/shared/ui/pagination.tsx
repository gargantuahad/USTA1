import Link from "next/link"

import { cn } from "@/shared/lib/utils"
import { buttonVariants } from "@/shared/ui/button"

/** Previous / next links that keep the other query parameters. */
function Pagination({
  page,
  totalPages,
  hrefFor,
  labels,
}: {
  page: number
  totalPages: number
  hrefFor: (page: number) => string
  labels: { prev: string; next: string; page: string }
}) {
  if (totalPages <= 1) return null
  return (
    <nav aria-label="pagination" className="flex items-center justify-center gap-3 pt-6">
      {page > 1 ? (
        <Link className={buttonVariants({ variant: "outline" })} href={hrefFor(page - 1)} rel="prev">
          {labels.prev}
        </Link>
      ) : null}
      <span className="text-muted-foreground text-sm">{labels.page}</span>
      {page < totalPages ? (
        <Link className={cn(buttonVariants({ variant: "outline" }))} href={hrefFor(page + 1)} rel="next">
          {labels.next}
        </Link>
      ) : null}
    </nav>
  )
}

export { Pagination }
