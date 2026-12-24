/** 3,4,5,9 -> "3–5, 9" */
export function pageList(pages: number[]): string {
  const groups: [number, number][] = [];
  for (const n of pages) {
    const last = groups.at(-1);
    if (last && last[1] === n - 1) last[1] = n;
    else groups.push([n, n]);
  }
  return groups.map(([a, b]) => (a === b ? String(a) : `${a}–${b}`)).join(", ");
}
