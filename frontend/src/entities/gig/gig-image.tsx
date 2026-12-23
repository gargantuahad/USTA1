import { ImageIcon } from "lucide-react";

import { cn } from "@/shared/lib/utils";

/** A plain lazy <img>. Uploads are already sized down and stored as WebP by the API, and older
 * gigs may link to other hosts (MEDIA_ALLOWED_HOSTS), which next/image would need listed at
 * build time. */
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
