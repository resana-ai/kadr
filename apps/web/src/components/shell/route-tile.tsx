"use client";

import { IconTile } from "@resana/ui/icon-tile";
import { usePathname } from "@/i18n/navigation";
import { NAV } from "./nav";

export function RouteTile() {
  const pathname = usePathname();
  const item = NAV.filter((entry) => (entry.exact ? pathname === entry.href : pathname === entry.href || pathname.startsWith(`${entry.href}/`))).sort(
    (a, b) => b.href.length - a.href.length,
  )[0];
  if (!item) return null;
  const Icon = item.icon;
  return (
    <IconTile size="lg" className="max-sm:hidden">
      <Icon aria-hidden />
    </IconTile>
  );
}
