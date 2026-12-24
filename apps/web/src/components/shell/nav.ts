import {
  BadgeCheck,
  BriefcaseBusiness,
  CalendarClock,
  ChartColumn,
  FileSignature,
  Globe,
  LayoutDashboard,
  Inbox,
  type LucideIcon,
  Settings,
  Upload,
  Users,
} from "lucide-react";

export type NavGroup = "hiring" | "workspace";

export interface NavItem {
  href: string;
  key: string;
  icon: LucideIcon;
  group: NavGroup;
  exact?: boolean;
  capability?: string;
}

export const NAV_GROUPS: NavGroup[] = ["hiring", "workspace"];

export const NAV: NavItem[] = [
  { href: "/", key: "dashboard", group: "hiring", icon: LayoutDashboard, exact: true },
  { href: "/jobs", key: "jobs", group: "hiring", icon: BriefcaseBusiness },
  { href: "/applications", key: "applicantInbox", group: "hiring", icon: Inbox },
  {
    href: "/candidates",
    key: "candidates",
    group: "hiring",
    icon: Users,
    capability: "candidate.resume.view",
  },
  { href: "/interviews", key: "interviews", group: "hiring", icon: CalendarClock },
  {
    href: "/offers",
    key: "offers",
    group: "hiring",
    icon: FileSignature,
    capability: "offer.manage",
  },
  { href: "/approvals", key: "approvals", group: "hiring", icon: BadgeCheck },
  {
    href: "/reports",
    key: "reports",
    group: "workspace",
    icon: ChartColumn,
    capability: "reports.view",
  },
  {
    href: "/careers-builder",
    key: "careers",
    group: "workspace",
    icon: Globe,
    capability: "careers.draft",
  },
  {
    href: "/imports",
    key: "imports",
    group: "workspace",
    icon: Upload,
    capability: "candidates.merge_import",
  },
  { href: "/settings", key: "settings", group: "workspace", icon: Settings },
];
