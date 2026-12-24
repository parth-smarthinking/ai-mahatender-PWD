"use client";

import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "./ui/button";

/** Picks files and lists their names. Saving them is the backend's job (step 4). */
export function UploadButton({ label, addedLabel }: { label: string; addedLabel: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [names, setNames] = useState<string[]>([]);
  return (
    <div className="flex flex-col items-end gap-2">
      <Button size="lg" onClick={() => input.current?.click()}>
        <Upload className="size-5" aria-hidden />
        {label}
      </Button>
      <input suppressHydrationWarning
        ref={input}
        type="file"
        accept="application/pdf,image/*"
        multiple
        hidden
        onChange={(e) => setNames((prev) => [...prev, ...Array.from(e.target.files ?? []).map((f) => f.name)])}
      />
      {names.map((n, i) => (
        <span key={`${n}-${i}`} className="text-sm text-muted-foreground">
          {addedLabel}: {n}
        </span>
      ))}
    </div>
  );
}
