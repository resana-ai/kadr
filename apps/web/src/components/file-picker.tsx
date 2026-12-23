"use client";

import { cn } from "@resana/ui/cn";
import { FileText, Upload } from "lucide-react";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

export function FilePicker({
  id,
  accept,
  onPick,
  className,
  ...aria
}: {
  id?: string;
  accept: string;
  onPick: (file: File | null) => void;
  className?: string;
  "aria-label"?: string;
  "aria-describedby"?: string;
  "aria-invalid"?: true;
}) {
  const fa = useLocale() === "fa";
  const own = useId();
  const [name, setName] = useState<string | null>(null);
  const Icon = name ? FileText : Upload;
  return (
    <span className={cn("relative flex items-center gap-3 rounded-control border border-dashed border-line bg-surface-2 p-3 text-sm focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent", className)}>
      <input
        {...aria}
        id={id ?? own}
        type="file"
        accept={accept}
        onChange={(event) => {
          const file = event.target.files?.[0] ?? null;
          setName(file?.name ?? null);
          onPick(file);
        }}
        className="absolute inset-0 size-full cursor-pointer opacity-0"
      />
      <span aria-hidden className="inline-flex shrink-0 items-center gap-2 rounded-control bg-fg px-3.5 py-1.5 font-medium text-bg">
        <Icon className="size-4" strokeWidth={1.75} />
        {fa ? (name ? "عوض کردن فایل" : "انتخاب فایل") : name ? "Change file" : "Choose a file"}
      </span>
      <span dir="auto" className="min-w-0 truncate font-normal text-muted">
        {name ?? (fa ? "یا فایل را اینجا بکشید" : "or drop it here")}
      </span>
    </span>
  );
}
