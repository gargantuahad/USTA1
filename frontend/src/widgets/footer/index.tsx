import Link from "next/link";

import { fmt, localePath, type Dictionary, type Locale } from "@/shared/i18n";

export function Footer({ t, lang }: { t: Dictionary; lang: Locale }) {
  const links = [
    ["/help", t.footer.help],
    ["/legal/terms", t.footer.terms],
    ["/legal/refunds", t.footer.refunds],
    ["/legal/privacy", t.footer.privacy],
  ] as const;
  return (
    <footer className="text-muted-foreground mt-16 border-t py-8 text-sm">
      <div className="mx-auto max-w-6xl space-y-4 px-4">
        <ul className="flex flex-wrap gap-x-5 gap-y-2">
          {links.map(([path, label]) => (
            <li key={path}>
              <Link href={localePath(lang, path)} prefetch={false} className="hover:text-foreground hover:underline">{label}</Link>
            </li>
          ))}
        </ul>
        <div className="flex flex-col gap-1 sm:flex-row sm:justify-between">
          <span>{fmt(t.footer.rights, { year: new Date().getFullYear() })}</span>
          <span>{t.footer.testMode}</span>
        </div>
      </div>
    </footer>
  );
}
