import Image from "next/image";

import { cn } from "@/lib/utils";

/** The department's round emblem. */
export function Emblem({ alt, className }: { alt: string; className?: string }) {
  return (
    <Image
      src="/pwd-logo.png"
      alt={alt}
      width={192}
      height={192}
      loading="eager"
      className={cn("flex-none rounded-full bg-white object-cover shadow-[0_0_0_1px_#d9d7d1,0_6px_14px_-8px_rgb(28_49_80/45%)]", className)}
    />
  );
}
