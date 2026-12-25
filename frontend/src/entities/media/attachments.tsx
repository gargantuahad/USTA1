"use client";

import { fmt, useI18n } from "@/shared/i18n";

const IMAGE = /\.(webp|png|jpe?g|gif)$/i;

function isImage(url: string): boolean {
  try {
    return IMAGE.test(new URL(url, "https://x.invalid").pathname);
  } catch {
    return false;
  }
}

/** Files sent with a message: pictures as thumbnails, anything else as a link. */
export function Attachments({ urls }: { urls: string[] }) {
  const { t } = useI18n();
  if (!urls.length) return null;
  return (
    <ul className="mt-2 flex flex-wrap gap-2">
      {urls.map((url, index) => {
        const name = fmt(t.orders.attachment, { n: index + 1 });
        return (
          <li key={url}>
            <a href={url} target="_blank" rel="noopener noreferrer" className="block underline underline-offset-2">
              {isImage(url) ? (
                // eslint-disable-next-line @next/next/no-img-element -- our own uploads, already sized down
                <img src={url} alt={name} loading="lazy" className="bg-muted size-24 rounded-md object-cover" />
              ) : (
                name
              )}
            </a>
          </li>
        );
      })}
    </ul>
  );
}
