import type { Locale } from "./config";
import en from "./messages/en.json";
import mr from "./messages/mr.json";

export type Messages = typeof en;

const DICTIONARIES: Record<Locale, Messages> = {
  en,
  mr,
};

export function getMessages(locale: Locale): Messages {
  return DICTIONARIES[locale] ?? DICTIONARIES.en;
}

export * from "./config";
