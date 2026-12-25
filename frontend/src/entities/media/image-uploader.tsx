"use client";

import { ImagePlus, X } from "lucide-react";
import { useId, useRef, useState } from "react";

import { api } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { Button } from "@/shared/ui/button";

import { shrinkImage } from "./shrink";

const ACCEPT = "image/jpeg,image/png,image/webp,image/gif";
/** The largest file people may pick. Big ones are scaled down here before they are sent. */
export const MAX_UPLOAD_MB = 20;

type Problem = "tooLarge" | "notAnImage" | "failed";

/** Send one file to the API, which checks it, strips its metadata and returns where it lives. */
export async function uploadImage(file: File): Promise<{ url: string } | { problem: Problem }> {
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return { problem: "tooLarge" };
  const image = await shrinkImage(file);
  if (!image) return { problem: "notAnImage" };
  const { data, response } = await api.POST("/api/v1/media/images", {
    body: image as unknown as string,
    bodySerializer: (body) => body,
    headers: { "Content-Type": "application/octet-stream" },
  });
  if (data) return { url: data.url };
  if (response.status === 413) return { problem: "tooLarge" };
  if (response.status === 422) return { problem: "notAnImage" };
  return { problem: "failed" };
}

/** Picks, uploads, previews and removes images. The value is the list of uploaded URLs, in
 * display order. */
export function ImageUploader({ id, value, onChange, max = 8 }: { id: string; value: string[]; onChange: (urls: string[]) => void; max?: number }) {
  const { t } = useI18n();
  const f = t.seller.form;
  const input = useRef<HTMLInputElement>(null);
  const statusId = useId();
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);

  async function add(files: File[]) {
    const room = max - value.length;
    const found: string[] = files.length > room ? [fmt(f.tooManyImages, { max })] : [];
    setProblems(found);
    setBusy(true);
    let urls = value;
    for (const file of files.slice(0, room)) {
      const result = await uploadImage(file);
      if ("url" in result) {
        urls = [...urls, result.url];
        onChange(urls);
      } else {
        const message = { tooLarge: f.imageTooLarge, notAnImage: f.notAnImage, failed: f.uploadFailed }[result.problem];
        found.push(fmt(message, { name: file.name, size: MAX_UPLOAD_MB }));
        setProblems([...found]);
      }
    }
    setBusy(false);
  }

  return (
    <div className="space-y-3">
      {value.length > 0 ? (
        <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {value.map((url, index) => (
            <li key={url} className="relative">
              {/* eslint-disable-next-line @next/next/no-img-element -- our own uploads, already sized down */}
              <img src={url} alt={fmt(f.imageAlt, { n: index + 1 })} className="bg-muted aspect-[4/3] w-full rounded-md object-cover" />
              <Button
                type="button"
                size="icon-sm"
                variant="secondary"
                className="absolute top-1 right-1"
                aria-label={fmt(f.removeImage, { n: index + 1 })}
                onClick={() => onChange(value.filter((other) => other !== url))}
              >
                <X aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      <input
        ref={input}
        id={id}
        type="file"
        accept={ACCEPT}
        multiple
        hidden
        onChange={(event) => {
          void add([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
      <Button
        type="button"
        variant="outline"
        disabled={busy || value.length >= max}
        aria-describedby={`${id}-hint ${statusId}`}
        onClick={() => input.current?.click()}
      >
        <ImagePlus aria-hidden data-icon="inline-start" />
        {f.addImages}
      </Button>
      <div id={statusId} aria-live="polite" className="space-y-1 text-sm">
        {busy ? <p className="text-muted-foreground">{f.uploading}</p> : null}
        {problems.map((problem) => (
          <p key={problem} className="text-destructive">{problem}</p>
        ))}
      </div>
    </div>
  );
}
