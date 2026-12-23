"use client";

import { useQueryClient } from "@tanstack/react-query";
import { MenuIcon, SearchIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Suspense } from "react";

import { logout, useSession } from "@/entities/session";
import { LocaleSwitcher } from "@/features/locale-switcher";
import { NotificationBell } from "@/features/notification-bell";
import { useI18n } from "@/shared/i18n";
import { Button, buttonVariants } from "@/shared/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/shared/ui/dropdown-menu";

export function Header() {
  const { t, href } = useI18n();
  const session = useSession();
  const router = useRouter();
  const queryClient = useQueryClient();
  const user = session.user;

  async function signOut() {
    await logout();
    queryClient.clear();
    router.push(href("/"));
  }

  const links: { path: string; label: string }[] = user
    ? [
        { path: "/orders", label: t.nav.orders },
        { path: "/favorites", label: t.nav.favorites },
        ...(user.role === "seller"
          ? [
              { path: "/seller/gigs", label: t.nav.sellerGigs },
              { path: "/seller/earnings", label: t.nav.earnings },
            ]
          : []),
        ...(user.role === "admin" ? [{ path: "/admin", label: t.nav.admin }] : []),
      ]
    : [];

  return (
    <header className="bg-background/95 sticky top-0 z-40 border-b backdrop-blur">
      <div className="mx-auto flex h-14 max-w-6xl items-center gap-3 px-4">
        <Link href={href("/")} className="text-lg font-bold tracking-tight">
          Usta
        </Link>
        <Link href={href("/search")} className={buttonVariants({ variant: "ghost", size: "sm" })}>
          <SearchIcon />
          {/* Icon only on phones, but the name stays for screen readers. */}
          <span className="sr-only sm:not-sr-only">{t.nav.search}</span>
        </Link>
        <nav aria-label={t.nav.menu} className="hidden items-center gap-1 md:flex">
          {links.map((link) => (
            <Link key={link.path} href={href(link.path)} className={buttonVariants({ variant: "ghost", size: "sm" })}>
              {link.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <Suspense>
            <LocaleSwitcher className="hidden sm:flex" />
          </Suspense>
          {session.status === "authenticated" && user ? (
            <>
              <NotificationBell />
              <DropdownMenu>
                <DropdownMenuTrigger render={<Button variant="outline" size="sm" />}>
                  <MenuIcon />
                  <span className="max-w-32 truncate">{user.profile?.full_name ?? user.email}</span>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  {links.map((link) => (
                    <DropdownMenuItem key={link.path} render={<Link href={href(link.path)} />}>
                      {link.label}
                    </DropdownMenuItem>
                  ))}
                  {user.role === "seller" ? (
                    <DropdownMenuItem render={<Link href={href("/seller/gigs/new")} />}>{t.nav.newGig}</DropdownMenuItem>
                  ) : null}
                  <DropdownMenuItem render={<Link href={href("/account")} />}>{t.nav.account}</DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onClick={signOut}>{t.nav.logout}</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </>
          ) : session.status === "anonymous" ? (
            <>
              <Link href={href("/login")} className={buttonVariants({ variant: "ghost", size: "sm" })}>
                {t.nav.login}
              </Link>
              <Link href={href("/register")} className={buttonVariants({ size: "sm" })}>
                {t.nav.register}
              </Link>
            </>
          ) : null}
        </div>
      </div>
    </header>
  );
}
