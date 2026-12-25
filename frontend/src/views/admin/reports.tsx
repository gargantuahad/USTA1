"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { api, unwrap, type Schemas } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { formatDate } from "@/shared/lib/dates";
import { errorText } from "@/shared/lib/error-text";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Skeleton } from "@/shared/ui/skeleton";

type Report = Schemas["ReportResponse"];

function ReportCard({ report }: { report: Report }) {
  const { t, lang, href } = useI18n();
  const r = t.admin.reports;
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const close = useMutation({
    mutationFn: async (status: Schemas["ReportResolution"]["status"]) =>
      unwrap(
        await api.POST("/api/v1/admin/reports/{report_id}/resolve", {
          params: { path: { report_id: report.id } },
          body: { status, resolution: note.trim() },
        }),
        t.common.error,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });
  const target = report.target_type === "gig" ? `/gigs/${report.target_id}` : report.order_id ? `/orders/${report.order_id}` : null;

  return (
    <li className="space-y-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant="destructive">{t.report.reasons[report.reason]}</Badge>
        <Badge variant="outline">{r.targets[report.target_type]}</Badge>
        <span className="text-muted-foreground">{formatDate(report.created_at, lang, true)}</span>
      </div>
      <p className="text-sm">
        {fmt(r.about, { name: report.subject_name })} · {fmt(r.from, { name: report.reporter_name })}
      </p>
      <blockquote className="bg-muted rounded-lg p-3 text-sm break-words whitespace-pre-line">
        {target ? <Link href={href(target)} target="_blank" className="hover:underline">{report.excerpt}</Link> : report.excerpt}
      </blockquote>
      {report.comment ? <p className="text-sm whitespace-pre-line">{report.comment}</p> : null}
      <form
        className="space-y-2"
        onSubmit={(event) => {
          event.preventDefault();
          close.mutate("resolved");
        }}
      >
        <Field label={r.note} htmlFor={`note-${report.id}`}>
          <Input id={`note-${report.id}`} required maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)} />
        </Field>
        <FormMessage>{errorText(close.error, t)}</FormMessage>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" size="sm" disabled={close.isPending || !note.trim()}>{r.resolve}</Button>
          <Button type="button" size="sm" variant="outline" disabled={close.isPending || !note.trim()} onClick={() => close.mutate("dismissed")}>
            {r.dismiss}
          </Button>
        </div>
      </form>
    </li>
  );
}

export function ReportsTab() {
  const { t } = useI18n();
  const reports = useQuery({
    queryKey: ["admin", "reports"],
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/reports", { params: { query: { limit: 50 } } }), t.common.error),
  });
  if (reports.isPending) return <Skeleton className="h-40 w-full" />;
  if (reports.isError) return <FormMessage>{errorText(reports.error, t)}</FormMessage>;
  if (!reports.data.items.length) return <p className="text-muted-foreground py-8 text-center">{t.admin.reports.empty}</p>;
  return (
    <div className="space-y-3">
      <p className="text-muted-foreground text-sm">{t.admin.reports.hint}</p>
      <ul className="space-y-4">
        {reports.data.items.map((report) => <ReportCard key={report.id} report={report} />)}
      </ul>
    </div>
  );
}
