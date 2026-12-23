"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ImageUploader, MAX_UPLOAD_MB } from "@/entities/media";
import { api, unwrap, type Schemas } from "@/shared/api";
import { fmt, useI18n } from "@/shared/i18n";
import { currencyUnit, parseMoney } from "@/shared/lib/money";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { NativeSelect } from "@/shared/ui/native-select";
import { Textarea } from "@/shared/ui/textarea";

type PackageType = Schemas["PackageType"];
type PackageDraft = { type: PackageType; title: string; description: string; price: string; days: string; revisions: string };
const TYPES: PackageType[] = ["basic", "standard", "premium"];

const emptyPackage = (type: PackageType): PackageDraft => ({ type, title: "", description: "", price: "", days: "3", revisions: "1" });

/** Split "a, b,c" or one-per-line text into trimmed, non-empty, unique items. */
export function splitList(text: string, separator: RegExp): string[] {
  return [...new Set(text.split(separator).map((item) => item.trim()).filter(Boolean))];
}

export function CreateGigForm() {
  const { t, href, lang } = useI18n();
  const router = useRouter();
  const f = t.seller.form;
  const priceLabel = fmt(f.price, { currency: currencyUnit(lang) });
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: async () => unwrap(await api.GET("/api/v1/categories")),
  });
  const [form, setForm] = useState({ title: "", short: "", description: "", category: "", days: "3", tags: "", requirements: "" });
  const [images, setImages] = useState<string[]>([]);
  const [packages, setPackages] = useState<PackageDraft[]>([emptyPackage("basic")]);
  const [problem, setProblem] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: async (body: Schemas["GigCreate"]) => unwrap(await api.POST("/api/v1/gigs", { body }), t.common.error),
    onSuccess: () => router.push(`${href("/seller/gigs")}?created=1`),
  });

  function submit() {
    setProblem(null);
    const parsed = packages.map((pkg) => ({ ...pkg, minor: parseMoney(pkg.price) }));
    const badPrice = parsed.find((pkg) => pkg.minor === null || pkg.minor <= 0);
    if (badPrice) {
      setProblem(`${priceLabel}: ${badPrice.price || "—"}`);
      return;
    }
    create.mutate({
      title: form.title.trim(),
      short_description: form.short.trim() || null,
      description: form.description.trim(),
      category_id: Number(form.category),
      delivery_time_days: Number(form.days),
      tags: splitList(form.tags, /,/).slice(0, 10),
      images,
      requirements: form.requirements.trim() || null,
      packages: parsed.map((pkg) => ({
        type: pkg.type,
        title: pkg.title.trim(),
        description: pkg.description.trim(),
        price: pkg.minor ?? 0,
        delivery_time_days: Number(pkg.days),
        revisions: Number(pkg.revisions),
      })),
    });
  }

  const set = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));
  const setPackage = (index: number, key: keyof PackageDraft, value: string) =>
    setPackages((current) => current.map((pkg, i) => (i === index ? { ...pkg, [key]: value } : pkg)));
  const typeLabel = { basic: t.gig.basic, standard: t.gig.standard, premium: t.gig.premium };
  const unusedType = TYPES.find((type) => !packages.some((pkg) => pkg.type === type));

  return (
    <form
      className="mx-auto max-w-2xl space-y-6"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <h1 className="text-2xl font-semibold">{t.seller.newGig}</h1>
      <div className="grid gap-4">
        <Field label={f.title} htmlFor="gig-title" hint={f.titleHint}>
          <Input id="gig-title" required minLength={5} maxLength={200} value={form.title} onChange={set("title")} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={f.category} htmlFor="gig-category">
            <NativeSelect id="gig-category" required value={form.category} onChange={set("category")}>
              <option value="">{f.chooseCategory}</option>
              {categories.data?.map((category) => (
                <option key={category.id} value={category.id}>{category.name}</option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={f.deliveryDays} htmlFor="gig-days">
            <Input id="gig-days" type="number" required min={1} max={365} value={form.days} onChange={set("days")} />
          </Field>
        </div>
        <Field label={`${f.shortDescription} (${t.common.optional})`} htmlFor="gig-short">
          <Input id="gig-short" maxLength={500} value={form.short} onChange={set("short")} />
        </Field>
        <Field label={f.description} htmlFor="gig-description">
          <Textarea id="gig-description" required minLength={50} maxLength={10000} rows={6} value={form.description} onChange={set("description")} />
        </Field>
        <Field label={f.tags} htmlFor="gig-tags" hint={f.tagsHint}>
          <Input id="gig-tags" value={form.tags} onChange={set("tags")} />
        </Field>
        <Field label={`${f.images} (${t.common.optional})`} htmlFor="gig-images" hint={fmt(f.imagesHint, { max: 8, size: MAX_UPLOAD_MB })}>
          <ImageUploader id="gig-images" value={images} onChange={setImages} />
        </Field>
        <Field label={`${f.requirements} (${t.common.optional})`} htmlFor="gig-requirements">
          <Textarea id="gig-requirements" maxLength={5000} value={form.requirements} onChange={set("requirements")} />
        </Field>
      </div>

      <fieldset className="space-y-4">
        <legend>
          <h2 className="text-lg font-semibold">{f.packages}</h2>
        </legend>
        {packages.map((pkg, index) => (
          <div key={pkg.type} className="grid gap-3 rounded-xl border p-4">
            <div className="flex items-center justify-between">
              <h3 className="font-medium">{typeLabel[pkg.type]}</h3>
              {packages.length > 1 ? (
                <Button type="button" variant="ghost" size="sm" onClick={() => setPackages(packages.filter((_, i) => i !== index))}>
                  {f.removePackage}
                </Button>
              ) : null}
            </div>
            <Field label={f.packageTitle} htmlFor={`pkg-${index}-title`}>
              <Input id={`pkg-${index}-title`} required maxLength={100} value={pkg.title} onChange={(e) => setPackage(index, "title", e.target.value)} />
            </Field>
            <Field label={f.packageDescription} htmlFor={`pkg-${index}-description`}>
              <Textarea id={`pkg-${index}-description`} required maxLength={2000} value={pkg.description} onChange={(e) => setPackage(index, "description", e.target.value)} />
            </Field>
            <div className="grid grid-cols-3 gap-3">
              <Field label={priceLabel} htmlFor={`pkg-${index}-price`}>
                <Input id={`pkg-${index}-price`} required inputMode="decimal" value={pkg.price} onChange={(e) => setPackage(index, "price", e.target.value)} />
              </Field>
              <Field label={f.deliveryDays} htmlFor={`pkg-${index}-days`}>
                <Input id={`pkg-${index}-days`} type="number" required min={1} max={365} value={pkg.days} onChange={(e) => setPackage(index, "days", e.target.value)} />
              </Field>
              <Field label={f.revisions} htmlFor={`pkg-${index}-revisions`}>
                <Input id={`pkg-${index}-revisions`} type="number" required min={0} max={100} value={pkg.revisions} onChange={(e) => setPackage(index, "revisions", e.target.value)} />
              </Field>
            </div>
          </div>
        ))}
        {unusedType ? (
          <Button type="button" variant="outline" onClick={() => setPackages([...packages, emptyPackage(unusedType)])}>
            {f.addPackage}
          </Button>
        ) : null}
      </fieldset>

      <FormMessage>{problem ?? create.error?.message}</FormMessage>
      <Button type="submit" size="lg" disabled={create.isPending}>{f.create}</Button>
    </form>
  );
}
