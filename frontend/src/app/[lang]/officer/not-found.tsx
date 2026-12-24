import { FileQuestion, House } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { getDictionary, getLocale } from "@/i18n/dictionaries";

/** Shown when a page calls notFound() (a deleted tender or bidder) and for unknown addresses. */
export default async function OfficerNotFound() {
  const [dict, locale] = await Promise.all([getDictionary(), getLocale()]);
  const e = dict.errorPage;
  return (
    <div className="grid min-h-[60svh] place-items-center p-4 text-center">
      <div className="max-w-md space-y-4">
        <FileQuestion className="mx-auto size-10 text-muted-foreground" aria-hidden />
        <h1 className="font-display text-2xl font-extrabold tracking-tight">{e.notFoundTitle}</h1>
        <p className="text-[15px] text-muted-foreground">{e.notFoundHint}</p>
        <Button asChild size="lg">
          <Link href={`/${locale}/officer`}>
            <House className="size-5" aria-hidden />
            {e.home}
          </Link>
        </Button>
      </div>
    </div>
  );
}
