export const SECTION_KEYS = ["general", "preferences", "members", "pipelines", "automation", "fields", "templates", "reasons", "holidays", "structure", "privacy", "feeds", "companion", "webhooks", "plan"] as const;

export type SectionKey = (typeof SECTION_KEYS)[number];

export function isSection(value: string): value is SectionKey {
  return (SECTION_KEYS as readonly string[]).includes(value);
}
