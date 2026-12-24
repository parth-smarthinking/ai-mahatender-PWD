/** PWD regions of Maharashtra, in the order officers expect. Same codes as domain/regions.yaml
 *  (the backend's list, with the districts of each); names are in the dictionaries. */
export const REGIONS = [
  "mumbai",
  "konkan",
  "pune",
  "nashik",
  "chhatrapati_sambhajinagar",
  "amravati",
  "nagpur",
] as const;

export type Region = (typeof REGIONS)[number];

export function isRegion(value: string | null | undefined): value is Region {
  return !!value && (REGIONS as readonly string[]).includes(value);
}
