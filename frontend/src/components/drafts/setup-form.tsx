"use client";

import Link from "next/link";
import { useActionState } from "react";

import type { Locale } from "@/i18n/config";
import { createDraft, type DraftState } from "@/lib/draft-actions";
import type { SetupOptions } from "@/lib/drafts-api";

import { DescribeWork, type DescribeLabels } from "./describe-work";
import { FormError } from "./form-error";
import { DraftIcon } from "./icons";
import { SetupFields, useSetup, type SetupLabels } from "./setup-fields";
import { submitWithoutReset } from "./submit";

/**
 * Start a draft: the division, the office, one or more kinds of work and, when the AI is on, a
 * description it reads into the form. The officer's own division is picked in advance.
 */
export function SetupForm({
  locale,
  options,
  admin,
  aiOn,
  uploadHref,
  labels,
  errors,
}: {
  locale: Locale;
  options: SetupOptions[]; // all divisions for an administrator, else the officer's own
  admin: boolean;
  aiOn: boolean;
  uploadHref: string;
  labels: SetupLabels & { start: string; starting: string; reading: string; upload: string; noOffice: string; describe: DescribeLabels };
  errors: Record<NonNullable<DraftState["error"]>, string>;
}) {
  const [state, action, pending] = useActionState(createDraft, {});
  const first = options.find((o) => o.yours) ?? (options.length === 1 ? options[0] : undefined);
  const setup = useSetup(options, { division: first?.division ?? "", office: "", works: [] });

  return (
    <form onSubmit={submitWithoutReset(action)} className="flex flex-col gap-4 px-[1.375rem] pt-4 pb-[1.375rem]">
      <input type="hidden" name="locale" value={locale} />
      <SetupFields setup={setup} fixedDivision={!admin && options.length < 2} labels={labels} />
      {aiOn && <DescribeWork off={!!state.aiOff} pending={pending} labels={labels.describe} />}

      <FormError state={state} errors={errors} />
      {(state.noOffice || options.length === 0) && (
        <p role="alert" className="pk-note pk-note-warn">
          <DraftIcon name="warning" />
          {labels.noOffice}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3.5 pt-1">
        <button type="submit" disabled={pending || !setup.ready} className="pk-btn h-[2.875rem] px-[1.375rem] text-[0.875rem]">
          {pending ? labels.starting : labels.start} <DraftIcon name="arrowRight" />
        </button>
        <Link href={uploadHref} className="pk-btn2 dr-tall">
          <DraftIcon name="upload" /> {labels.upload}
        </Link>
      </div>
    </form>
  );
}
