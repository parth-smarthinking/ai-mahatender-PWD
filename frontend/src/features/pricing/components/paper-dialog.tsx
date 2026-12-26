"use client";

import { Dialog as DialogPrimitive } from "radix-ui";
import type { ReactNode } from "react";

import { Dialog, DialogOverlay, DialogPortal, DialogTrigger } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";

import { Icon, type IconName } from "./icon";

/**
 * A pop-up of the price and report pages: a coloured tile with the title, a sentence, a form,
 * and the buttons under a thin rule. Esc, the cross and "Cancel" close it.
 */
export function PaperDialog({
  open,
  onOpenChange,
  trigger,
  icon,
  tile,
  title,
  text,
  close,
  cancel,
  action,
  danger,
  busy,
  onSubmit,
  wide,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  trigger: ReactNode;
  icon: IconName;
  tile: string;
  title: string;
  text: string;
  close: string;
  cancel: string;
  action: ReactNode; // the button that goes ahead
  danger?: boolean;
  busy: boolean;
  onSubmit: () => void;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogPortal>
        <DialogOverlay className="bg-transparent bg-[linear-gradient(160deg,rgb(30_30_28/55%),rgb(31_58_95/55%))] backdrop-blur-none" />
        <DialogPrimitive.Content
          onOpenAutoFocus={(e) => {
            const field = (e.currentTarget as HTMLElement).querySelector<HTMLElement>("input, textarea");
            if (!field) return;
            e.preventDefault(); // else the cross would have the focus
            field.focus();
          }}
          className={cn(
            "rg-page fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-[1.25rem] bg-card p-6 shadow-[0_30px_60px_-20px_rgb(15_23_42/55%)] outline-none data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0",
            wide ? "max-w-[42rem]" : "max-w-[31.25rem]",
          )}
        >
          <form
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              onSubmit();
            }}
          >
            <div className="flex items-center gap-3">
              <span className={cn("pk-icon pr-icon", tile)}>
                <Icon name={icon} size={1.125} />
              </span>
              <DialogPrimitive.Title className="min-w-0 flex-1 text-[1.1875rem] font-extrabold tracking-normal">{title}</DialogPrimitive.Title>
              <DialogPrimitive.Close type="button" aria-label={close} title={close} className="cursor-pointer text-[#8a877f] hover:text-foreground">
                <Icon name="close" size={1.125} />
              </DialogPrimitive.Close>
            </div>
            <DialogPrimitive.Description className="text-[0.84375rem] leading-[1.5] text-muted-foreground">{text}</DialogPrimitive.Description>
            {children}
            <div className="flex flex-wrap justify-end gap-2.5 border-t border-[#e4e2dd] pt-4">
              <DialogPrimitive.Close type="button" className="pk-btn2 h-[2.625rem]">
                {cancel}
              </DialogPrimitive.Close>
              <button type="submit" disabled={busy} className={cn("pk-btn", danger && "pr-danger")}>
                {action}
              </button>
            </div>
          </form>
        </DialogPrimitive.Content>
      </DialogPortal>
    </Dialog>
  );
}
