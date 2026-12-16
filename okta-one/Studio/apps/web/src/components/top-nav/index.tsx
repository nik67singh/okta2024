"use client";

import React from "react";
import NextLink from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Sparkles,
  Wrench,
  Database,
  FlaskConical,
  Beaker,
  Activity,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuthContext } from "@/providers/Auth";
import { UDP_RAG_ADMIN_GROUP } from "@/lib/rag-groups";
import { NavUser } from "./nav-user";

interface NavItem {
  title: string;
  url: string;
  icon: LucideIcon;
  groups?: string[];
}

// Group names mirror the backend defaults in apps/api/config.py. Override
// per-environment via NEXT_PUBLIC_UDP_RAG_ADMIN_GROUP
// — keeping defaults here so local dev "just works" when env is unset.
const navItems: NavItem[] = [
  { title: "Dashboard", url: "/", icon: LayoutDashboard },
  { title: "Coworker Skills", url: "/coworker-skills", icon: Sparkles },
  { title: "Tools", url: "/tools", icon: Wrench },
  { title: "Data", url: "/rag", icon: Database },
  {
    title: "Unstructured Data",
    url: "/udp-rag",
    icon: Database,
  },
  { title: "Test", url: "/play", icon: FlaskConical },
  { title: "Observability", url: "/observability", icon: Activity },
  {
    title: "TEST UDP RAG",
    url: "/test-rag",
    icon: Beaker,
    groups: [UDP_RAG_ADMIN_GROUP],
  },
];

export function TopNav() {
  const pathname = usePathname();
  const { permissions } = useAuthContext();

  const visibleItems = navItems.filter(
    (item) => !item.groups || item.groups.some((g) => permissions.includes(g)),
  );

  return (
    <header className="bg-background sticky top-0 z-50 w-full border-b">
      <div className="mx-auto flex h-14 items-center px-6">
        {/* Logo */}
        <NextLink
          href="/"
          className="mr-8 flex items-center gap-2"
        >
          <div className="rounded-main flex h-8 w-8 flex-shrink-0 items-center justify-center bg-[var(--ods-blue-500)] text-xs font-bold text-white">
            O1
          </div>
          <div className="text-sm leading-tight">
            <span className="font-semibold">Okta One Studio</span>
            <p className="text-muted-foreground text-[10px]">
              Coworker Builder Platform
            </p>
          </div>
        </NextLink>

        {/* Navigation Links */}
        <nav className="flex items-center gap-1">
          {visibleItems.map((item) => {
            const isActive =
              item.url === "/"
                ? pathname === "/"
                : pathname === item.url || pathname.startsWith(item.url + "/");

            return (
              <NextLink
                key={item.url}
                href={item.url}
                className={cn(
                  "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-accent text-accent-foreground"
                    : "text-muted-foreground hover:bg-accent/50 hover:text-accent-foreground",
                )}
              >
                <item.icon className="h-4 w-4" />
                {item.title}
              </NextLink>
            );
          })}
        </nav>

        {/* User Menu (right side) */}
        <div className="ml-auto">
          <NavUser />
        </div>
      </div>
    </header>
  );
}
