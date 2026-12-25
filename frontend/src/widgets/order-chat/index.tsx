"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Attachments, ImageUploader } from "@/entities/media";
import { ReportButton } from "@/features/report";
import { api, unwrap, type Order } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { formatDate } from "@/shared/lib/dates";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { FormMessage } from "@/shared/ui/field";
import { Textarea } from "@/shared/ui/textarea";

/** The order's conversation. Polls every 10 s (WebSockets come after launch). */
export function OrderChat({ order, userId }: { order: Order; userId: number }) {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [content, setContent] = useState("");
  const [images, setImages] = useState<string[]>([]);
  const key = ["order", order.id, "messages"];
  const otherId = userId === order.buyer_id ? order.seller_id : order.buyer_id;
  const names: Record<number, string> = { [order.buyer_id]: order.buyer.full_name, [order.seller_id]: order.seller.full_name };

  const messages = useQuery({
    queryKey: key,
    refetchInterval: 10_000,
    queryFn: async () => unwrap(await api.GET("/api/v1/messages/order/{order_id}", { params: { path: { order_id: order.id } } })),
  });
  const send = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/messages", { body: { order_id: order.id, receiver_id: otherId, content: content.trim(), attachments: images } }), t.common.error),
    onSuccess: () => {
      setContent("");
      setImages([]);
      void queryClient.invalidateQueries({ queryKey: key });
    },
  });

  return (
    <section aria-labelledby="chat-title" className="space-y-3 rounded-xl border p-4">
      <h2 id="chat-title" className="font-semibold">{t.orders.messages}</h2>
      <ol className="max-h-96 space-y-2 overflow-y-auto" aria-live="polite">
        {messages.data?.length ? (
          [...messages.data]
            .sort((a, b) => a.created_at.localeCompare(b.created_at))
            .map((message) => {
              const mine = message.sender_id === userId;
              return (
                <li key={message.id} className={cn("flex flex-col items-start", mine && "items-end")}>
                  <div className={cn("max-w-[80%] rounded-xl px-3 py-2 text-sm", mine ? "bg-primary text-primary-foreground" : "bg-muted")}>
                    <p className="text-xs opacity-75">
                      {names[message.sender_id] ?? ""} · {formatDate(message.created_at, lang, true)}
                    </p>
                    {message.kind === "delivery" || message.kind === "revision" ? (
                      <p className="font-semibold">{message.kind === "delivery" ? t.orders.kindDelivery : t.orders.kindRevision}</p>
                    ) : null}
                    <p className="break-words whitespace-pre-line">{message.content}</p>
                    <Attachments urls={message.attachments ?? []} />
                    {message.contacts_hidden ? <p className="mt-1 text-xs opacity-75">{t.orders.contactsHidden}</p> : null}
                  </div>
                  <ReportButton type="message" id={message.id} ownerId={message.sender_id} />
                </li>
              );
            })
        ) : (
          <li className="text-muted-foreground text-sm">{messages.isPending ? t.common.loading : t.orders.noMessages}</li>
        )}
      </ol>
      <form
        aria-label={t.orders.messages}
        className="space-y-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (content.trim()) send.mutate();
        }}
      >
        <div className="flex items-end gap-2">
        <label htmlFor="chat-input" className="sr-only">{t.orders.messagePlaceholder}</label>
        <Textarea id="chat-input" className="min-h-10" rows={2} maxLength={5000} placeholder={t.orders.messagePlaceholder} value={content} onChange={(e) => setContent(e.target.value)} />
        <Button type="submit" disabled={send.isPending || !content.trim()}>{t.orders.send}</Button>
        </div>
        <ImageUploader id="chat-images" value={images} onChange={setImages} />
      </form>
      <FormMessage>{errorText(send.error, t)}</FormMessage>
    </section>
  );
}
