import { fmt, type Dictionary } from "@/shared/i18n";

export function Footer({ t }: { t: Dictionary }) {
  return (
    <footer className="text-muted-foreground mt-16 border-t py-8 text-sm">
      <div className="mx-auto flex max-w-6xl flex-col gap-1 px-4 sm:flex-row sm:justify-between">
        <span>{fmt(t.footer.rights, { year: new Date().getFullYear() })}</span>
        <span>{t.footer.testMode}</span>
      </div>
    </footer>
  );
}
