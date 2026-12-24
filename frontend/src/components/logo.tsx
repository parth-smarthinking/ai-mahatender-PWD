import { cn } from "@/lib/utils";

import { ShieldMark } from "./shield-mark";

/** App mark: the blue clay shield with a ticked sheet, plus the name in bold. */
export function Logo({
  name,
  className,
  compact = false,
  id = "logo",
  nameClassName,
}: {
  name: string;
  className?: string;
  /** Hide the name on phones, where the top bar is narrow. */
  compact?: boolean;
  /** Prefix for the shield's gradient ids; give each logo on a page its own. */
  id?: string;
  /** Extra classes for the name (e.g. hide it when the side panel is closed). */
  nameClassName?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <ShieldMark id={id} className="h-10 w-9 shrink-0 drop-shadow-[0_6px_8px_rgb(28_49_80/25%)]" />
      <span className={cn("text-[19px] leading-none font-extrabold tracking-tight whitespace-nowrap", compact && "hidden sm:inline", nameClassName)}>
        {name}
      </span>
    </span>
  );
}
