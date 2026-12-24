import { cn } from "@resana/ui/cn";

export function PipelineStrip({ parts, label, className }: { parts: { key: string; value: number; className: string }[]; label: string; className?: string }) {
  const shown = parts.filter((part) => part.value > 0);
  return (
    <span role="img" aria-label={label} className={cn("flex h-2 gap-0.5 overflow-hidden rounded-full bg-fg/[0.07]", className)}>
      {shown.map((part) => (
        <span key={part.key} className={cn("motion-bar h-full rounded-full", part.className)} style={{ flexGrow: part.value, flexBasis: 0, minWidth: 4 }} />
      ))}
    </span>
  );
}

export function jobParts(job: { counts: { new: number; active: number }; hired_count: number }) {
  return [
    { key: "new", value: job.counts.new, className: "bg-accent" },
    { key: "moving", value: Math.max(job.counts.active - job.counts.new, 0), className: "bg-accent/45" },
    { key: "hired", value: job.hired_count, className: "bg-success" },
  ];
}
