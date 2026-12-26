"use client";

import { createContext, useContext, useState, type ReactNode } from "react";

/** The template chosen in the list. "Describe the work" fills the form of the same template. */
const Chosen = createContext<[string, (key: string) => void]>(["", () => {}]);

export function ChosenTemplate({ initial, children }: { initial: string; children: ReactNode }) {
  return <Chosen value={useState(initial)}>{children}</Chosen>;
}

export const useChosenTemplate = () => useContext(Chosen);
