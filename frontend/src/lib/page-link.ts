/**
 * The app's own page viewer, opened on one page with these words marked in yellow. A link to
 * the PDF itself can only open the browser's viewer, which can't show what was matched.
 */
export function pageLink(
  locale: string,
  tenderId: string,
  place: { document_id: string; page: number | null },
  words: (string | null | undefined)[] = [],
  values: string[] = [], // the checked value itself, marked stronger than the words around it
): string {
  const query = new URLSearchParams({ page: String(place.page ?? 1) });
  for (const text of words) if (text?.trim()) query.append("words", text.trim().slice(0, 1000));
  for (const text of values) query.append("value", text.slice(0, 1000));
  return `/${locale}/officer/tenders/${tenderId}/view/${place.document_id}?${query}`;
}
