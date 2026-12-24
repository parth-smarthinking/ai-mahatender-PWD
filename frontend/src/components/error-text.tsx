"use client";

import { createContext, useContext, type ReactNode } from "react";

/** The texts of error.tsx. It runs in the browser and can't read the dictionaries itself. */
export interface ErrorLabels {
  title: string;
  hint: string;
  retry: string;
  home: string;
  homeHref: string;
}

const ErrorText = createContext<ErrorLabels | null>(null);

export function ErrorTextProvider({ labels, children }: { labels: ErrorLabels; children: ReactNode }) {
  return <ErrorText.Provider value={labels}>{children}</ErrorText.Provider>;
}

export const useErrorText = () => useContext(ErrorText);
