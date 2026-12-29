"use client";

import { Dialog as DialogPrimitive } from "radix-ui";
import { startTransition, useActionState, useState, type FormEvent } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { Dialog, DialogOverlay, DialogPortal } from "@/components/ui/dialog";
import type { Locale } from "@/i18n/config";
import { updateDraftSetup, type DraftState } from "@/lib/draft-actions";
import type { DraftSetup, SetupOptions } from "@/lib/drafts-api";
import { fill } from "@/lib/format";

import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { SetupFields, useSetup, type SetupLabels } from "./setup-fields";
import { wordsOf, type SetupNames } from "./setup-names";
import { WorkChips } from "./work-chips";

type Errors = Record<NonNullable<DraftState["error"]>, string>;
type BarLabels = SetupLabels & {
  title: string;
  change: string;
  changeTitle: string;
  changeHint: string;
  save: string;
  saving: string;
  cancel: string;
  sureTitle: string;
  sureText: string;
  sureYes: string;
  dropped: string;
  droppedItems: string; // "Items of {work}"
};

/** On top of every step: what the tender is set up for, and "Change" until the first version is made. */
export function SetupBar({
  locale,
  draftId,
  revision,
  setup,
  names,
  options, // undefined: it can't be changed any more
  fieldLabels,
  labels,
  errors,
}: {
  locale: Locale;
  draftId: string;
  revision: number;
  setup: DraftSetup;
  names: SetupNames;
  options?: SetupOptions[];
  fieldLabels: Record<string, string>;
  labels: BarLabels;
  errors: Errors;
}) {
  const [open, setOpen] = useState(false);
  const [dropped, setDropped] = useState<string[]>([]);
  const titleOf = (key: string) => names.works.find((w) => w.key === key)?.title ?? wordsOf(key);

  return (
    <section aria-label={labels.title} className="flex flex-col gap-2.5">
      <div className="pk-card dr-setupBar">
        <DraftIcon name="office" />
        <b>{names.division}</b>
        <span className="pk-line" aria-hidden />
        <span>{names.office}</span>
        <span className="pk-line" aria-hidden />
        <WorkChips works={names.works} />
        {options && (
          <button type="button" onClick={() => setOpen(true)} className="pk-btn2 dr-low ml-auto">
            <DraftIcon name="pencil" size={0.875} /> {labels.change}
          </button>
        )}
      </div>
      {dropped.length > 0 && (
        <p role="status" className="pk-note pk-note-warn">
          <DraftIcon name="warning" />
          <span>{fill(labels.dropped, { fields: dropped.join(", ") })}</span>
        </p>
      )}
      {options && (
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogPortal>
            <DialogOverlay className="bg-transparent bg-[linear-gradient(160deg,rgb(30_30_28/55%),rgb(31_58_95/55%))] backdrop-blur-none" />
            <DialogPrimitive.Content className="dr-page fixed top-1/2 left-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-[42rem] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-[1.25rem] bg-card p-6 shadow-[0_30px_60px_-20px_rgb(15_23_42/55%)] outline-none data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0">
              <DialogPrimitive.Title className="text-[1.1875rem] font-extrabold tracking-normal">{labels.changeTitle}</DialogPrimitive.Title>
              <DialogPrimitive.Description className="text-[0.84375rem] leading-[1.5] text-muted-foreground">{labels.changeHint}</DialogPrimitive.Description>
              <ChangeForm
                locale={locale}
                draftId={draftId}
                revision={revision}
                setup={setup}
                options={options}
                labels={labels}
                errors={errors}
                onSaved={(fields) => {
                  // The names as they were before the change: the new form no longer has these fields
                  setDropped(fields.map((f) => (f.startsWith("items.") ? fill(labels.droppedItems, { work: titleOf(f.slice(6)) }) : (fieldLabels[f] ?? wordsOf(f)))));
                  setOpen(false);
                }}
              />
            </DialogPrimitive.Content>
          </DialogPortal>
        </Dialog>
      )}
    </section>
  );
}

function ChangeForm({
  locale,
  draftId,
  revision,
  setup,
  options,
  labels,
  errors,
  onSaved,
}: {
  locale: Locale;
  draftId: string;
  revision: number;
  setup: DraftSetup;
  options: SetupOptions[];
  labels: BarLabels;
  errors: Errors;
  onSaved: (dropped: string[]) => void;
}) {
  const [state, action, pending] = useActionState(async (prev: DraftState, formData: FormData) => {
    const next = await updateDraftSetup(prev, formData);
    if (next.ok) onSaved(next.dropped ?? []);
    return next;
  }, {});
  const ask = useConfirm();
  const now = useSetup(options, { division: setup.division, office: setup.office, works: setup.work_types });
  const removed = setup.work_types.filter((key) => !now.works.includes(key));
  const same = now.place?.key === setup.office && now.works.join() === setup.work_types.join();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formData = new FormData(e.currentTarget);
    if (removed.length > 0) {
      const works = removed.map((key) => now.chosen?.work_types.find((w) => w.key === key)?.title ?? wordsOf(key)).join(", ");
      if (!(await ask({ title: labels.sureTitle, message: fill(labels.sureText, { works }), action: labels.sureYes, danger: true }))) return;
    }
    startTransition(() => action(formData));
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <input type="hidden" name="locale" value={locale} />
      <input type="hidden" name="draft_id" value={draftId} />
      <input type="hidden" name="revision" value={revision} />
      <SetupFields setup={now} fixedDivision labels={labels} />
      <FormError state={state} errors={errors} />
      <div className="flex flex-wrap justify-end gap-2.5 border-t border-[#e4e2dd] pt-4">
        <DialogPrimitive.Close type="button" className="pk-btn2">
          {labels.cancel}
        </DialogPrimitive.Close>
        <button type="submit" disabled={pending || !now.ready || same} className="pk-btn">
          {pending ? labels.saving : labels.save}
        </button>
      </div>
    </form>
  );
}
