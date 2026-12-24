import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans_Devanagari, Plus_Jakarta_Sans } from "next/font/google";

import { ConfirmProvider } from "@/components/confirm-dialog";
import { ErrorTextProvider } from "@/components/error-text";
import { TooltipProvider } from "@/components/ui/tooltip";
import { locales } from "@/i18n/config";
import { getDictionary, getLocale } from "@/i18n/dictionaries";

import "../globals.css";

// Type, "glass desk":
// - Plus Jakarta Sans for Latin text and titles: crisp, geometric, confident at heavy weights.
// - IBM Plex Sans Devanagari for Marathi (the fallback after Jakarta, which has no Devanagari),
//   so English and Marathi sit side by side at a similar weight and height.
// - IBM Plex Mono for numbers that are read digit by digit: notice and estimate numbers, stamps.
// next/font self-hosts them (no request to Google from the user's browser).
const jakarta = Plus_Jakarta_Sans({ subsets: ["latin"], weight: ["400", "500", "600", "700", "800"], variable: "--font-jakarta" });
const sansDeva = IBM_Plex_Sans_Devanagari({ subsets: ["devanagari"], weight: ["400", "500", "600", "700"], variable: "--font-plex-deva" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-plex-mono" });

// Build both language versions of every page ahead of time.
export async function generateStaticParams() {
  return locales.map((lang) => ({ lang }));
}

export async function generateMetadata(): Promise<Metadata> {
  const dict = await getDictionary();
  return { title: { default: dict.app.name, template: `%s · ${dict.app.name}` }, description: dict.app.tagline };
}

export default async function RootLayout({ children }: LayoutProps<"/[lang]">) {
  const [locale, dict] = await Promise.all([getLocale(), getDictionary()]);
  const e = dict.errorPage;
  const errorLabels = { title: e.title, hint: e.hint, retry: e.retry, home: e.home, homeHref: `/${locale}/officer` };
  return (
    <html lang={locale} className={`${jakarta.variable} ${sansDeva.variable} ${mono.variable}`}>
      <body className="min-h-svh">
        <TooltipProvider delayDuration={200}>
          <ConfirmProvider cancel={dict.common.cancel}>
            <ErrorTextProvider labels={errorLabels}>{children}</ErrorTextProvider>
          </ConfirmProvider>
        </TooltipProvider>
      </body>
    </html>
  );
}
