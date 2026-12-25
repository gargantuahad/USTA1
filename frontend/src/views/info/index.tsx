import type { Metadata } from "next";

import { SUPPORT_CONTACT } from "@/shared/config/env";
import { localePath, LOCALES, type Locale } from "@/shared/i18n";
import { FormMessage } from "@/shared/ui/field";

import { content as en } from "./content/en";
import { content as ky } from "./content/ky";
import { content as ru } from "./content/ru";
import type { InfoContent, InfoDoc } from "./content/types";

// Not in the dictionaries: those are sent to the browser with every page.
const CONTENT: Record<Locale, InfoContent> = { ru, ky, en };

export const LEGAL_DOCS = ["terms", "refunds", "privacy"] as const;
export type LegalDoc = (typeof LEGAL_DOCS)[number];

export function isLegalDoc(value: string): value is LegalDoc {
  return (LEGAL_DOCS as readonly string[]).includes(value);
}

export function infoMetadata(lang: Locale, doc: LegalDoc | "help"): Metadata {
  const path = doc === "help" ? "/help" : `/legal/${doc}`;
  return {
    title: CONTENT[lang][doc].title,
    alternates: {
      canonical: localePath(lang, path),
      languages: Object.fromEntries(LOCALES.map((code) => [code, localePath(code, path)])),
    },
  };
}

function Doc({ doc, children }: { doc: InfoDoc; children?: React.ReactNode }) {
  return (
    <article className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold">{doc.title}</h1>
      {children}
      {doc.sections.map((section) => (
        <section key={section.title} className="space-y-2">
          <h2 className="text-lg font-semibold">{section.title}</h2>
          {section.text.map((paragraph) => <p key={paragraph} className="leading-relaxed">{paragraph}</p>)}
        </section>
      ))}
    </article>
  );
}

function Contact({ value }: { value: string }) {
  const link = /^https?:\/\//.test(value) ? value : /^[^\s@]+@[^\s@]+$/.test(value) ? `mailto:${value}` : null;
  return link ? <a href={link} className="text-primary font-medium underline underline-offset-4">{value}</a> : <span className="font-medium">{value}</span>;
}

export function HelpPage({ lang }: { lang: Locale }) {
  const text = CONTENT[lang];
  return (
    <Doc doc={text.help}>
      <section aria-labelledby="contact-title" className="space-y-2 rounded-xl border p-4">
        <h2 id="contact-title" className="text-lg font-semibold">{text.contactTitle}</h2>
        <p>{text.contactText}</p>
        <p>{SUPPORT_CONTACT ? <Contact value={SUPPORT_CONTACT} /> : text.contactMissing}</p>
      </section>
    </Doc>
  );
}

export function LegalPage({ lang, doc }: { lang: Locale; doc: LegalDoc }) {
  const text = CONTENT[lang];
  return (
    <Doc doc={text[doc]}>
      <FormMessage tone="info">{text.draft}</FormMessage>
    </Doc>
  );
}
