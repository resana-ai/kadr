import type {
  InputHTMLAttributes,
  ReactNode,
  Ref,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";
import { cn } from "./cn";

export const controlClass =
  "w-full rounded-control border border-line bg-surface px-3 text-sm text-fg placeholder:text-muted/70 shadow-[inset_0_1px_0_rgb(11_16_32/0.02)] transition-[border-color,box-shadow] duration-150 hover:border-ink-400/60 focus-visible:border-sky-700 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-sky/20 aria-[invalid=true]:border-red-copper disabled:opacity-60 dark:focus-visible:border-sky";

export function Input({
  className,
  ref,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { ref?: Ref<HTMLInputElement> }) {
  return <input ref={ref} className={cn(controlClass, "h-10", className)} {...rest} />;
}

export function Textarea({
  className,
  ref,
  ...rest
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { ref?: Ref<HTMLTextAreaElement> }) {
  return <textarea ref={ref} className={cn(controlClass, "min-h-24 py-2 leading-7", className)} {...rest} />;
}

export function Select({
  className,
  ref,
  children,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement> & { ref?: Ref<HTMLSelectElement> }) {
  return (
    <select ref={ref} className={cn(controlClass, "h-10", className)} {...rest}>
      {children}
    </select>
  );
}

export function Checkbox({
  label,
  className,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode }) {
  return (
    <label className={cn("inline-flex cursor-pointer items-start gap-2.5 text-sm", className)}>
      <input
        type="checkbox"
        className="mt-1 size-4 shrink-0 cursor-pointer rounded border-line accent-violet"
        {...rest}
      />
      <span>{label}</span>
    </label>
  );
}

export function Switch({
  checked,
  onChange,
  label,
  disabled,
  id,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  disabled?: boolean;
  id?: string;
}) {
  return (
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors duration-150 disabled:opacity-50",
        checked ? "bg-fg" : "bg-ink-400/40",
      )}
    >
      <span
        className={cn(
          "inline-block size-5 rounded-full shadow transition-transform duration-200 ease-[var(--ease-flow)]",
          checked ? "translate-x-[1.375rem] bg-bg rtl:-translate-x-[1.375rem]" : "translate-x-0.5 bg-white rtl:-translate-x-0.5",
        )}
      />
    </button>
  );
}
