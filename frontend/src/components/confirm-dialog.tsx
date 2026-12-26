"use client";

import { AlertDialog } from "radix-ui";
import { createContext, useContext, useRef, useState, type FormEvent, type ReactNode } from "react";

import { LineIcon } from "./paper";

export interface Question {
  title: string;
  message: string;
  action: string; // the button that goes ahead, e.g. "Delete"
  danger?: boolean; // something is removed: red, with a warning sign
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

  const danger = question?.danger;
  return (
    <ConfirmContext value={ask}>
      {children}
      <AlertDialog.Root open={open} onOpenChange={(now) => { if (!now) close(false); }}>
        <AlertDialog.Portal>
          <AlertDialog.Overlay className="fixed inset-0 z-50 bg-[linear-gradient(160deg,rgb(30_30_28/55%),rgb(31_58_95/55%))] data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
          <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 flex w-[calc(100%-2rem)] max-w-[31.25rem] -translate-x-1/2 -translate-y-1/2 flex-col gap-4 rounded-[1.25rem] bg-card p-6 shadow-[0_30px_60px_-20px_rgb(15_23_42/55%)] duration-200 outline-none data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0">
            <div className="flex items-center gap-3">
              <span
                className={
                  danger
                    ? "pk-icon size-[2.125rem] rounded-[0.625rem] bg-[linear-gradient(140deg,#d2554c,#9a1f18)] [&_svg]:size-[1.125rem]"
                    : "pk-icon pk-icon-navy size-[2.125rem] rounded-[0.625rem] [&_svg]:size-[1.125rem]"
                }
              >
                {danger ? <LineIcon name="warning" /> : <Info />}
              </span>
              <AlertDialog.Title className="min-w-0 flex-1 text-[1.1875rem] font-extrabold tracking-normal">{question?.title}</AlertDialog.Title>
            </div>
            <AlertDialog.Description className="text-[0.84375rem] leading-[1.5] break-words text-muted-foreground">{question?.message}</AlertDialog.Description>
            <div className="flex flex-wrap justify-end gap-2.5 border-t border-[#e4e2dd] pt-4">
              <AlertDialog.Cancel type="button" className="pk-btn2 h-[2.625rem]">{cancel}</AlertDialog.Cancel>
              <button
                type="button"
                onClick={() => close(true)}
                className={danger ? "pk-btn bg-destructive shadow-[0_6px_14px_-8px_rgb(154_31_24/70%)] hover:bg-danger" : "pk-btn"}
              >
                {question?.action}
              </button>
            </div>
          </AlertDialog.Content>
        </AlertDialog.Portal>
      </AlertDialog.Root>
    </ConfirmContext>
  );
}

function Info() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <circle cx="12" cy="12" r="10" />
      <path d="M12 16v-4M12 8h.01" />
    </svg>
  );
}
