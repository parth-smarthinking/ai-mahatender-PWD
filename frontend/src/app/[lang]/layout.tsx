import type { Metadata } from "next";
import { Noto_Sans, Noto_Sans_Devanagari, Noto_Sans_Mono } from "next/font/google";

import { ConfirmProvider } from "@/components/confirm-dialog";
import { ErrorTextProvider } from "@/components/error-text";
import { TextSizeScript } from "@/components/text-size";
import { TooltipProvider } from "@/components/ui/tooltip";
import { locales } from "@/i18n/config";
import { getDictionary, getLocale } from "@/i18n/dictionaries";

import "../globals.css";

// Type: Noto Sans, with its Devanagari for Marathi, so that both languages have the same
// weight and height side by side; Noto Sans Mono for numbers that are read digit by digit.
// next/font self-hosts them (no request to Google from the user's browser).
const sans = Noto_Sans({ subsets: ["latin", "latin-ext"], weight: ["400", "500", "600", "700", "800"], variable: "--font-noto" });
const deva = Noto_Sans_Devanagari({ subsets: ["devanagari"], weight: ["400", "500", "600", "700", "800"], variable: "--font-noto-deva" });
const mono = Noto_Sans_Mono({ subsets: ["latin", "latin-ext"], weight: ["400", "500", "600", "700"], variable: "--font-noto-mono" });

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
    <html lang={locale} className={`${sans.variable} ${deva.variable} ${mono.variable}`} suppressHydrationWarning>
      <body className="min-h-svh">
        <TextSizeScript />
        <TooltipProvider delayDuration={200}>
          <ConfirmProvider cancel={dict.common.cancel}>
            <ErrorTextProvider labels={errorLabels}>{children}</ErrorTextProvider>
          </ConfirmProvider>
        </TooltipProvider>
      </body>
    </html>
  );
}
