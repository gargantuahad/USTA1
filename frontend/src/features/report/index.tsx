"use client";

import { useMutation } from "@tanstack/react-query";
import { FlagIcon } from "lucide-react";
import { useId, useState } from "react";

import { useSession } from "@/entities/session";
import { api, unwrap, type Schemas } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { NativeSelect } from "@/shared/ui/native-select";
import { Textarea } from "@/shared/ui/textarea";

type Reason = Schemas["ReportReason"];

/** Report a gig, a person or a message to the administrators. Hidden from visitors who are not
 * signed in and from the owner of the thing itself. */
export function ReportButton({ type, id, ownerId, label }: { type: Schemas["ReportTarget"]; id: number; ownerId: number; label?: string }) {
  const { t } = useI18n();
  const session = useSession();
  const formId = useId();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<Reason>("fraud");
  const [comment, setComment] = useState("");
  const send = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/v1/reports", { body: { target_type: type, target_id: id, reason, comment: comment.trim() || null } }),
        t.common.error,
      ),
  });

  if (session.status !== "authenticated" || session.user.id === ownerId || session.user.role === "admin") return null;
  if (send.isSuccess) return <FormMessage tone="success">{t.report.sent}</FormMessage>;
  if (!open) {
    return (
      <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(true)}>
        <FlagIcon aria-hidden data-icon="inline-start" />
        {label ?? t.report.button}
      </Button>
    );
  }
  return (
    <form
      aria-label={label ?? t.report.button}
      className="bg-background text-foreground w-full max-w-md space-y-3 rounded-xl border p-3"
      onSubmit={(event) => {
        event.preventDefault();
        send.mutate();
      }}
    >
      <Field label={t.report.title} htmlFor={`${formId}-reason`}>
        <NativeSelect id={`${formId}-reason`} value={reason} onChange={(event) => setReason(event.target.value as Reason)} autoFocus>
          {Object.entries(t.report.reasons).map(([value, text]) => (
            <option key={value} value={value}>{text}</option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={`${t.report.comment} (${t.common.optional})`} htmlFor={`${formId}-comment`}>
        <Textarea id={`${formId}-comment`} maxLength={2000} value={comment} onChange={(event) => setComment(event.target.value)} />
      </Field>
      <FormMessage>{errorText(send.error, t)}</FormMessage>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={send.isPending}>{t.common.submit}</Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>{t.common.cancel}</Button>
      </div>
    </form>
  );
}
