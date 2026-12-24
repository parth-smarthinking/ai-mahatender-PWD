"use client";

import { Printer } from "lucide-react";

import { Button } from "./ui/button";

/** Opens the browser's print dialog; "Save as PDF" there gives a PDF copy. */
export function PrintButton({ label }: { label: string }) {
  return (
    <Button size="lg" onClick={() => window.print()}>
      <Printer className="size-5" aria-hidden />
      {label}
    </Button>
  );
}
