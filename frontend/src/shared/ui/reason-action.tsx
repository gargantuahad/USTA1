"use client";

import { useState } from "react";

import { useI18n } from "@/shared/i18n";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

/** A button that first asks for a short reason (reject, suspend). */
export function ReasonAction({
  label,
  reasonLabel,
  disabled,
  onConfirm,
}: {
  label: string;
  reasonLabel: string;
  disabled?: boolean;
  onConfirm: (reason: string) => void;
}) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) {
    return (
      <Button size="sm" variant="destructive" onClick={() => setOpen(true)} disabled={disabled}>
        {label}
      </Button>
    );
  }
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        onConfirm(reason.trim());
        setOpen(false);
        setReason("");
      }}
    >
      <Input aria-label={reasonLabel} placeholder={reasonLabel} required maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus className="w-56" />
      <Button size="sm" type="submit" variant="destructive" disabled={disabled}>{t.common.confirm}</Button>
      <Button size="sm" type="button" variant="ghost" onClick={() => setOpen(false)}>{t.common.cancel}</Button>
    </form>
  );
}
