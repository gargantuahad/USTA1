"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, unwrap, type Category } from "@/shared/api";
import { useI18n } from "@/shared/i18n";
import { errorText } from "@/shared/lib/error-text";
import { Badge } from "@/shared/ui/badge";
import { Button } from "@/shared/ui/button";
import { Field, FormMessage } from "@/shared/ui/field";
import { Input } from "@/shared/ui/input";
import { Skeleton } from "@/shared/ui/skeleton";

/** Adds a category, or changes `category`. The slug is part of links, so it is set once. */
function CategoryForm({ category, nextOrder, onDone }: { category?: Category; nextOrder: number; onDone: () => void }) {
  const { t } = useI18n();
  const c = t.admin.categories;
  const id = `category-${category?.id ?? "new"}`;
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    name: category?.name ?? "",
    ky: category?.translations?.ky ?? "",
    en: category?.translations?.en ?? "",
    slug: category?.slug ?? "",
    visible: category?.is_active ?? true,
  });
  const save = useMutation({
    mutationFn: async () => {
      const body = {
        name: form.name.trim(),
        translations: { ky: form.ky.trim() || null, en: form.en.trim() || null },
        is_active: form.visible,
      };
      return category
        ? unwrap(await api.PATCH("/api/v1/categories/{category_id}", { params: { path: { category_id: category.id } }, body }), t.common.error)
        : unwrap(await api.POST("/api/v1/categories", { body: { ...body, slug: form.slug.trim(), sort_order: nextOrder } }), t.common.error);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "categories"] });
      void queryClient.invalidateQueries({ queryKey: ["categories"] });
      onDone();
    },
  });
  const set = (key: "name" | "ky" | "en" | "slug") => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((current) => ({ ...current, [key]: event.target.value }));

  return (
    <form
      className="w-full space-y-3 rounded-xl border p-4"
      aria-label={category ? `${c.edit}: ${category.name}` : c.add}
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={c.ru} htmlFor={`${id}-ru`}>
          <Input id={`${id}-ru`} required maxLength={100} value={form.name} onChange={set("name")} autoFocus />
        </Field>
        <Field label={c.ky} htmlFor={`${id}-ky`}>
          <Input id={`${id}-ky`} maxLength={100} value={form.ky} onChange={set("ky")} />
        </Field>
        <Field label={c.en} htmlFor={`${id}-en`}>
          <Input id={`${id}-en`} maxLength={100} value={form.en} onChange={set("en")} />
        </Field>
        {category ? null : (
          <Field label={c.slug} htmlFor={`${id}-slug`}>
            <Input id={`${id}-slug`} required maxLength={100} pattern="[a-z0-9]+(-[a-z0-9]+)*" value={form.slug} onChange={set("slug")} />
          </Field>
        )}
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.visible} onChange={(event) => setForm({ ...form, visible: event.target.checked })} />
        {c.visible}
      </label>
      <FormMessage>{errorText(save.error, t)}</FormMessage>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={save.isPending}>{t.common.save}</Button>
        <Button type="button" size="sm" variant="ghost" onClick={onDone}>{t.common.cancel}</Button>
      </div>
    </form>
  );
}

export function CategoriesTab() {
  const { t } = useI18n();
  const c = t.admin.categories;
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const categories = useQuery({
    queryKey: ["admin", "categories"],
    queryFn: async () => unwrap(await api.GET("/api/v1/admin/categories"), t.common.error),
  });
  if (categories.isPending) return <Skeleton className="h-40 w-full" />;
  if (categories.isError) return <FormMessage>{errorText(categories.error, t)}</FormMessage>;
  const nextOrder = Math.max(-1, ...categories.data.map((category) => category.sort_order ?? 0)) + 1;
  const close = () => setEditing(null);
  return (
    <div className="space-y-3">
      <ul className="divide-y rounded-xl border">
        {categories.data.map((category) => (
          <li key={category.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
            {editing === category.id ? (
              <CategoryForm category={category} nextOrder={nextOrder} onDone={close} />
            ) : (
              <>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{category.name}</p>
                  <p className="text-muted-foreground">{[category.translations?.ky, category.translations?.en].filter(Boolean).join(" · ") || "—"}</p>
                </div>
                {category.is_active === false ? <Badge variant="outline">{c.hidden}</Badge> : null}
                <Button size="sm" variant="outline" onClick={() => setEditing(category.id)}>
                  {c.edit}
                  <span className="sr-only">: {category.name}</span>
                </Button>
              </>
            )}
          </li>
        ))}
      </ul>
      {editing === "new" ? <CategoryForm nextOrder={nextOrder} onDone={close} /> : <Button onClick={() => setEditing("new")}>{c.add}</Button>}
    </div>
  );
}
