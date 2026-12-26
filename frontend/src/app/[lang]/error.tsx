"use client";

import type { ComponentProps } from "react";

import OfficerError from "./officer/error";

/** Errors outside the officer pages themselves, e.g. when the sign-in check in the officer layout can't reach the backend. */
export default function PageError(props: ComponentProps<typeof OfficerError>) {
  return (
    <main id="main" className="p-4 lg:p-7">
      <OfficerError {...props} />
    </main>
  );
}
