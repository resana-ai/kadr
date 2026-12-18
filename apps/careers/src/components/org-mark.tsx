import { cn } from "@resana/ui/cn";

export function OrgMark({ name, logo, size = 40, className }: { name: string; logo: string | null; size?: number; className?: string }) {
  const style = { width: size, height: size };
  if (logo) {
    return (
      <img src={logo} alt="" width={size} height={size} style={style} className={cn("shrink-0 rounded-xl object-contain bg-surface", className)} />
    );
  }
  const initial = name.trim().charAt(0) || "?";
  return (
    <span aria-hidden style={style} className={cn("grid shrink-0 place-items-center rounded-xl bg-brand text-lg font-bold text-brand-ink", className)}>
      {initial}
    </span>
  );
}
