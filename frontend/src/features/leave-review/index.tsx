"use client";

import { useMutation } from "@tanstack/react-query";
import { StarIcon } from "lucide-react";
import { useState } from "react";

import { api, unwrap } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Textarea } from "@/shared/ui/textarea";

export function LeaveReview({ orderId }: { orderId: number }) {
  const { t } = useI18n();
  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");
  const submit = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/v1/reviews", { body: { order_id: orderId, rating, comment: comment.trim() || null } }), t.common.error),
  });

  if (submit.isSuccess) return <FormMessage tone="success">{t.orders.reviewThanks}</FormMessage>;
  return (
    <form
      aria-labelledby="review-title"
      className="space-y-3 rounded-xl border p-4"
      onSubmit={(event) => {
        event.preventDefault();
        submit.mutate();
      }}
    >
      <h2 id="review-title" className="font-semibold">{t.orders.leaveReview}</h2>
      <fieldset>
        <legend className="mb-1 text-sm font-medium">{t.orders.rating}</legend>
        <div className="flex gap-1">
          {[1, 2, 3, 4, 5].map((value) => (
            <label key={value} className="cursor-pointer rounded has-focus-visible:ring-3 has-focus-visible:ring-ring/50">
              <input type="radio" name="rating" value={value} checked={rating === value} onChange={() => setRating(value)} className="sr-only" />
              <StarIcon aria-hidden className={cn("size-6", value <= rating ? "fill-amber-400 text-amber-400" : "text-muted-foreground")} />
              <span className="sr-only">{value}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <Field label={t.orders.comment} htmlFor="review-comment">
        <Textarea id="review-comment" maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)} />
      </Field>
      <FormMessage>{errorText(submit.error, t)}</FormMessage>
      <Button type="submit" disabled={submit.isPending}>{t.common.submit}</Button>
    </form>
  );
}
