import { getTranslations } from "next-intl/server";

function plain(value: unknown, yes: string, no: string): string {
  if (value === null || value === undefined || value === "") return "–";
  if (typeof value === "boolean") return value ? yes : no;
  if (Array.isArray(value)) return value.map((v) => plain(v, yes, no)).join("\n");
  if (typeof value === "object") return Object.entries(value).map(([k, v]) => `${k}: ${plain(v, yes, no)}`).join(" · ");
  return String(value);
}

export async function RequestValues({ values, names }: { values: Record<string, unknown>; names: Record<string, string> }) {
  const t = await getTranslations("approvals");
  const shown = Object.entries(values);
  if (!shown.length) return null;
  return (
    <dl className="grid gap-x-6 gap-y-2 rounded-xl bg-surface-2 px-4 py-3 text-sm sm:grid-cols-[auto_1fr]">
      {shown.map(([name, value]) => (
        <div key={name} className="contents">
          <dt className="text-muted">{t.has(`field.${name}`) ? t(`field.${name}`) : name.replaceAll("_", " ")}</dt>
          <dd dir="auto" className="min-w-0 whitespace-pre-line break-words">
            {typeof value === "string" && names[value] ? names[value] : typeof value === "string" && t.has(`choice.${value}`) ? t(`choice.${value}`) : plain(value, t("yes"), t("no"))}
          </dd>
        </div>
      ))}
    </dl>
  );
}
