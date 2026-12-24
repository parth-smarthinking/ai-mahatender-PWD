import { notFound } from "next/navigation";

import { getDictionary } from "@/i18n/dictionaries";

export async function generateMetadata() {
  return { title: (await getDictionary()).errorPage.notFoundTitle };
}

/** Every address under /officer that no other page answers: shows officer/not-found.tsx. */
export default async function UnknownPage({ params }: PageProps<"/[lang]/officer/[...rest]">) {
  await params; // decided per request, like the other pages that can end in notFound()
  notFound();
}
