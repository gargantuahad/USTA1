"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { api, unwrap, type OrderStatus, type Schemas } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { formatDate } from "@/shared/lib/dates";
import { errorText } from "@/shared/lib/error-text";
import { formatMoney } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";
import { Badge } from "@/shared/ui/badge";
import { FormMessage } from "@/shared/ui/field";
import { Skeleton } from "@/shared/ui/skeleton";

import type { AdminSection } from "./sections";

type Tile = { label: string; value: string | number; section?: AdminSection; alert?: boolean };

function Tiles({ id, title, tiles }: { id: string; title: string; tiles: Tile[] }) {
  const { href } = useI18n();
  return (
    <section aria-labelledby={id} className="space-y-2">
      <h2 id={id} className="text-lg font-semibold">{title}</h2>
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-5">
        {tiles.map(({ label, value, section, alert }) => (
          <div key={label} className={cn("flex flex-col justify-between gap-1 rounded-xl border p-3", alert && "border-destructive bg-destructive/5")}>
            <dt className="text-muted-foreground text-xs">{label}</dt>
            <dd className="text-lg font-semibold">
              {section ? <Link href={href(`/admin/${section}`)} aria-label={`${label}: ${value}`} className="hover:underline">{value}</Link> : value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Jobs({ jobs }: { jobs: Schemas["JobStatus"][] }) {
  const { t, lang } = useI18n();
  const o = t.admin.overview;
  return (
    <section aria-labelledby="jobs-title" className="space-y-2">
      <h2 id="jobs-title" className="text-lg font-semibold">{o.jobs}</h2>
      <div className="overflow-x-auto rounded-xl border">
        <table className="w-full text-left text-sm">
          <thead className="text-muted-foreground text-xs">
            <tr>
              <th scope="col" className="p-2 font-medium">{o.job}</th>
              <th scope="col" className="p-2 font-medium">{o.lastRun}</th>
              <th scope="col" className="p-2 font-medium">{o.state}</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {jobs.map((job) => (
              <tr key={job.name}>
                <td className="p-2 font-mono text-xs">{job.name}</td>
                <td className="p-2">{job.started_at ? formatDate(job.started_at, lang, true) : "—"}</td>
                <td className="p-2">
                  <Badge variant={job.ok === false || job.late ? "destructive" : "secondary"}>
                    {job.ok === false ? o.jobFailed : job.late ? o.jobLate : o.jobOk}
                  </Badge>
                  {job.error ? <p className="text-muted-foreground mt-1 max-w-md truncate text-xs" title={job.error}>{job.error}</p> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function OverviewTab() {
  const { t, lang } = useI18n();
  const o = t.admin.overview;
  const overview = useQuery({
    queryKey: ["admin", "overview"],
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/overview"), t.common.error),
  });
  if (overview.isPending) return <Skeleton className="h-96 w-full" />;
  if (overview.isError) return <FormMessage>{errorText(overview.error, t)}</FormMessage>;
  const data = overview.data;
  const money = (amount: number) => formatMoney(amount, data.currency, lang);
  const failed = (value: number) => ({ value, alert: value > 0 });

  return (
    <div className="space-y-6">
      <Tiles
        id="waiting-title"
        title={o.waiting}
        tiles={[
          { label: o.gigsToReview, value: data.gigs_to_review, section: "moderation" },
          { label: o.openReports, value: data.open_reports, section: "reports" },
          { label: o.openDisputes, value: data.open_disputes, section: "disputes" },
          { label: o.failedRefunds, section: "finance", ...failed(data.failed_refunds) },
          { label: o.failedPayouts, section: "finance", ...failed(data.failed_payouts) },
        ]}
      />
      <Tiles
        id="marketplace-title"
        title={o.marketplace}
        tiles={[
          { label: o.buyers, value: data.buyers, section: "users" },
          { label: o.sellers, value: data.sellers, section: "users" },
          { label: o.newUsers, value: data.new_users_7d },
          { label: o.publishedGigs, value: data.published_gigs },
          { label: o.newOrders, value: data.orders_7d },
          { label: o.turnover, value: money(data.completed_amount) },
          { label: o.revenue, value: money(data.platform_revenue) },
        ]}
      />
      {Object.keys(data.orders_by_status).length ? (
        <Tiles
          id="orders-title"
          title={o.byStatus}
          tiles={Object.entries(data.orders_by_status).map(([status, value]) => ({ label: t.orders.status[status as OrderStatus], value }))}
        />
      ) : null}
      <Tiles
        id="system-title"
        title={o.system}
        tiles={[
          { label: o.errors, section: "errors", ...failed(data.errors_24h) },
          { label: o.paymentEvents, ...failed(data.failed_payment_events_7d) },
          { label: o.refundsWaiting, value: data.refunds_waiting },
          { label: o.payoutsWaiting, value: data.payouts_waiting },
          { label: o.release, value: data.release.slice(0, 7) },
        ]}
      />
      <Jobs jobs={data.jobs} />
    </div>
  );
}
