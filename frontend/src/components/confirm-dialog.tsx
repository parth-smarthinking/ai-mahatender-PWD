"use client";

import { CircleHelp, Trash2 } from "lucide-react";
import { AlertDialog } from "radix-ui";
import { createContext, useContext, useRef, useState, type FormEvent, type ReactNode } from "react";

import { cn } from "@/lib/utils";

import { Button } from "./ui/button";

export interface Question {
  title: string;
  message: string;
  action: string; // the button that goes ahead, e.g. "Delete"
  danger?: boolean; // something is removed: red, with a bin
}

type Ask = (question: Question) => Promise<boolean>;

const ConfirmContext = createContext<Ask | null>(null);

/** Ask the officer before something important. Use it instead of the browser's own pop-up. */
export function useConfirm(): Ask {
  const ask = useContext(ConfirmContext);
  if (!ask) throw new Error("useConfirm needs <ConfirmProvider> around it");
  return ask;
}

/** For a <form>: the form is sent only after the officer agrees. No question: sent at once. */
export function useConfirmSubmit(question: Question | null) {
  const ask = useConfirm();
  const agreed = useRef(false);
  return async (e: FormEvent<HTMLFormElement>) => {
    if (!question || agreed.current) {
      agreed.current = false;
      return;
    }
    e.preventDefault();
    const form = e.currentTarget; // React clears it after this handler's first await
    if (await ask(question)) {
      agreed.current = true;
      form.requestSubmit();
    }
  };
}

/** One dialog for the whole app. Esc and "Cancel" both mean no; "Cancel" has the focus. */
export function ConfirmProvider({ cancel, children }: { cancel: string; children: ReactNode }) {
  // The question stays while the dialog fades out, so its text does not vanish first.
  const [question, setQuestion] = useState<Question | null>(null);
  const [open, setOpen] = useState(false);
  const answer = useRef<((yes: boolean) => void) | null>(null);

  const ask: Ask = (next) =>
    new Promise((resolve) => {
      answer.current?.(false);
      answer.current = resolve;
      setQuestion(next);
      setOpen(true);
    });

  function close(yes: boolean) {
    answer.current?.(yes);
    answer.current = null;
    setOpen(false);
  }

  const Icon = question?.danger ? Trash2 : CircleHelp;
  return (
    <ConfirmContext value={ask}>
      {children}
      <AlertDialog.Root open={open} onOpenChange={(now) => { if (!now) close(false); }}>
        <AlertDialog.Portal>
          <AlertDialog.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
          <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-3xl border bg-card p-6 shadow-2xl duration-200 outline-none data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 sm:p-7">
            <div className="flex flex-col items-center gap-4 text-center sm:flex-row sm:items-start sm:text-left">
              <span className={cn("grid size-12 shrink-0 place-items-center rounded-2xl", question?.danger ? "bg-danger-soft text-danger" : "bg-info-soft text-info")}>
                <Icon className="size-6" aria-hidden />
              </span>
              <div className="min-w-0 space-y-2">
                <AlertDialog.Title className="text-xl leading-snug font-semibold">{question?.title}</AlertDialog.Title>
                <AlertDialog.Description className="text-[15px] leading-relaxed break-words text-muted-foreground">
                  {question?.message}
                </AlertDialog.Description>
              </div>
            </div>
            <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
              <AlertDialog.Cancel asChild>
                <Button type="button" variant="outline" className="border-border">{cancel}</Button>
              </AlertDialog.Cancel>
              <Button type="button" variant={question?.danger ? "destructive" : "default"} onClick={() => close(true)}>
                {question?.action}
              </Button>
            </div>
          </AlertDialog.Content>
        </AlertDialog.Portal>
      </AlertDialog.Root>
    </ConfirmContext>
  );
}
