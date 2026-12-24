"use client";

import { AlertCircle, Loader2, Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState, type DragEvent } from "react";

import { Button } from "@/components/ui/button";
import { fill } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Drop all of a bidder's files at once. They are sent one after the other; the list below
 * (rendered by the server) then shows how each one is being checked.
 */
export function FileDrop({
  tenderId,
  bidId,
  labels,
}: {
  tenderId: string;
  bidId: string;
  labels: {
    drop: string;
    choose: string;
    hint: string;
    sending: string;
    failed: string;
    rejected: string;
  };
}) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [sending, setSending] = useState<{ n: number; total: number } | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  async function send(file: File): Promise<string | null> {
    const form = new FormData();
    form.append("file", file);
    form.append("tenderId", tenderId);
    form.append("bidId", bidId);
    try {
      const res = await fetch("/api/uploads", { method: "POST", body: form });
      if (res.status === 201) return null;
      const body: { detail?: unknown } = await res.json().catch(() => ({}));
      return typeof body.detail === "string" ? fill(labels.rejected, { detail: body.detail }) : labels.failed;
    } catch {
      return labels.failed;
    }
  }

  async function sendAll(files: File[]) {
    if (sending || files.length === 0) return;
    setErrors([]);
    const problems: string[] = [];
    for (const [i, file] of files.entries()) {
      setSending({ n: i + 1, total: files.length });
      const problem = await send(file);
      if (problem) problems.push(`${file.name}: ${problem}`);
      router.refresh();
    }
    setSending(null);
    setErrors(problems);
  }

  function dropped(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    void sendAll([...e.dataTransfer.files]);
  }

  return (
    <div className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={dropped}
        className={cn(
          "flex flex-col items-center gap-3 rounded-2xl border-2 border-dashed p-8 text-center",
          over && "border-primary bg-accent",
        )}
      >
        <Upload className="size-8 text-primary" aria-hidden />
        <p className="text-base font-medium">{labels.drop}</p>
        <Button type="button" size="lg" disabled={sending !== null} onClick={() => input.current?.click()}>
          {sending && <Loader2 className="size-5 animate-spin" aria-hidden />}
          {sending ? fill(labels.sending, sending) : labels.choose}
        </Button>
        <p className="text-sm text-muted-foreground">{labels.hint}</p>
        <input suppressHydrationWarning
          ref={input}
          type="file"
          multiple
          hidden
          accept=".pdf,.xlsx,.jpg,.jpeg,.png"
          onChange={(e) => {
            void sendAll([...(e.target.files ?? [])]);
            e.target.value = ""; // allow choosing the same file again
          }}
        />
      </div>
      {errors.length > 0 && (
        <ul role="alert" className="space-y-1 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          {errors.map((message) => (
            <li key={message} className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              {message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
