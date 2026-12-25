"use client";

import Link from "next/link";

import { RequireAuth } from "@/entities/session";
import { useI18n } from "@/shared/i18n";
import { cn } from "@/shared/lib/utils";

import { AuditTab } from "./audit";
import { CategoriesTab } from "./categories";
import { DisputesTab } from "./disputes";
import { ErrorsTab } from "./errors";
import { FinanceTab } from "./finance";
import { ModerationTab } from "./moderation";
import { OverviewTab } from "./overview";
import { ReportsTab } from "./reports";
import { ADMIN_SECTIONS, type AdminSection } from "./sections";
import { UsersTab } from "./users";


function Admin({ section }: { section: AdminSection }) {
  const { t, href } = useI18n();
  const labels: Record<AdminSection, string> = {
    ...t.admin.sections,
    moderation: t.admin.moderation,
    disputes: t.admin.disputes,
    users: t.admin.users,
    finance: t.admin.finance,
  };
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{t.admin.title}</h1>
      <nav aria-label={t.admin.title} className="bg-muted inline-flex flex-wrap gap-1 rounded-lg p-1">
        {ADMIN_SECTIONS.map((value) => (
          <Link
            key={value}
            href={href(`/admin/${value}`)}
            aria-current={value === section ? "page" : undefined}
            className={cn("rounded-md px-3 py-1 text-sm", value === section ? "bg-background font-medium shadow-sm" : "text-muted-foreground")}
          >
            {labels[value]}
          </Link>
        ))}
      </nav>
      {section === "overview" ? <OverviewTab /> : null}
      {section === "moderation" ? <ModerationTab /> : null}
      {section === "reports" ? <ReportsTab /> : null}
      {section === "disputes" ? <DisputesTab /> : null}
      {section === "users" ? <UsersTab /> : null}
      {section === "finance" ? <FinanceTab /> : null}
      {section === "categories" ? <CategoriesTab /> : null}
      {section === "audit" ? <AuditTab /> : null}
      {section === "errors" ? <ErrorsTab /> : null}
    </div>
  );
}

export function AdminPage({ section }: { section: AdminSection }) {
  return (
    <RequireAuth roles={["admin"]}>
      <Admin section={section} />
    </RequireAuth>
  );
}
