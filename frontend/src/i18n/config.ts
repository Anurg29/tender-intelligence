export type Locale = "en" | "mr";

export const DEFAULT_LOCALE: Locale = "en";
export const SUPPORTED_LOCALES: Locale[] = ["en", "mr"];

export function isValidLocale(value: string): value is Locale {
  return value === "en" || value === "mr";
}
