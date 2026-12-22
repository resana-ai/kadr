import { useId } from "react";
import { cn } from "./cn";

export function ProductMark({ className, label }: { className?: string; label?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg
      viewBox="13.5 13.5 73 73"
      className={cn("size-8", className)}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <defs>
        <linearGradient id={`k${id}`} gradientUnits="userSpaceOnUse" x1="18" y1="50" x2="82" y2="50">
          <stop offset="0" stopColor="#FF9A4D" />
          <stop offset="0.333" stopColor="#FF5C47" />
          <stop offset="0.667" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#38BDF8" />
        </linearGradient>
      </defs>
      <g fill="none" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round">
        <path d="M22 42 V30 Q22 22 30 22 H42" stroke="#FF9A4D" />
        <path d="M58 22 H70 Q78 22 78 30 V42" stroke={`url(#k${id})`} />
        <path d="M22 58 V70 Q22 78 30 78 H42" stroke={`url(#k${id})`} />
        <path d="M58 78 H70 Q78 78 78 70 V58" stroke="#38BDF8" />
      </g>
      <circle cx="50" cy="50" r="8" fill="#8B5CF6" />
    </svg>
  );
}

export function ResanaMark({ className, label }: { className?: string; label?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg
      viewBox="18 14 60.5 80.5"
      className={cn("h-8 w-6", className)}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <defs>
        <linearGradient id={`r${id}`} gradientUnits="userSpaceOnUse" x1="18" y1="50" x2="82" y2="50">
          <stop offset="0" stopColor="#FF9A4D" />
          <stop offset="0.333" stopColor="#FF5C47" />
          <stop offset="0.667" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#38BDF8" />
        </linearGradient>
      </defs>
      <g fill="none" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round">
        <path d="M26.5 22.5 V86" stroke="#FF9A4D" />
        <path d="M45 22.5 H55 A15 15 0 0 1 55 52.5 H45" stroke={`url(#r${id})`} />
        <path d="M53 68 L70 86" stroke="#38BDF8" />
      </g>
    </svg>
  );
}

export function ProductIcon({ size = 40, className, label }: { size?: number; className?: string; label?: string }) {
  return (
    <span
      className={cn(
        "relative inline-grid shrink-0 place-items-center overflow-hidden rounded-[28%] bg-[radial-gradient(circle_at_30%_22%,#151B36,#060912)] shadow-[0_0_0_1px_rgb(255_255_255/0.06),0_1px_2px_rgb(11_16_32/0.2)]",
        className,
      )}
      style={{ width: size, height: size }}
      role={label ? "img" : undefined}
      aria-label={label}
    >
      <span aria-hidden className="absolute inset-0 bg-[radial-gradient(circle,rgb(56_189_248/0.26),rgb(255_92_71/0.09)_55%,transparent_70%)]" />
      <ProductMark className="relative size-[62%]" />
    </span>
  );
}
