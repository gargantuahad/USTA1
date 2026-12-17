import { ImageIcon } from "lucide-react";

import { cn } from "@/shared/lib/utils";

/** Gig images are links sellers provide (hosts allowed by the API's MEDIA_ALLOWED_HOSTS), so a
 * plain lazy <img>: next/image would need every host listed at build time.
 * TODO(phase 5): serve uploads from our own storage/CDN and switch to next/image. */
export function GigImage({ src, alt, className }: { src?: string | null; alt: string; className?: string }) {
  if (!src) {
    return (
      <div className={cn("bg-muted text-muted-foreground flex items-center justify-center", className)}>
        <ImageIcon className="size-8" aria-hidden />
      </div>
    );
  }
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt={alt} loading="lazy" referrerPolicy="no-referrer" className={cn("bg-muted object-cover", className)} />;
}
