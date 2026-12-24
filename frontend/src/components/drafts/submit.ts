import { startTransition, type FormEvent } from "react";

/**
 * Submit a form to a useActionState action WITHOUT React's automatic form reset.
 * React 19 clears a <form action={...}> after each submit; for long text (a transcript) or a
 * form full of corrections that would throw the officer's typing away when the save fails.
 * Calling the action ourselves keeps every box as it is. The button that was pressed is
 * included (its name/value), just like a normal submit.
 */
export function submitWithoutReset(action: (formData: FormData) => void) {
  return (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const formData = new FormData(event.currentTarget, submitter);
    startTransition(() => action(formData));
  };
}
