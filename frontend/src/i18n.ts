import { createContext, useContext } from "react";
import de from "./locales/de.json" with { type: "json" };
import en from "./locales/en.json" with { type: "json" };
import es from "./locales/es.json" with { type: "json" };
import fr from "./locales/fr.json" with { type: "json" };
import ja from "./locales/ja.json" with { type: "json" };
import pt from "./locales/pt-BR.json" with { type: "json" };
import ru from "./locales/ru.json" with { type: "json" };

export const languages = {
  en: "English",
  ru: "Русский",
  es: "Español",
  de: "Deutsch",
  fr: "Français",
  ja: "日本語",
  "pt-BR": "Português (Brasil)",
};
export type Language = keyof typeof languages;
const messages: Record<Language, typeof en> = {
  en,
  ru,
  es,
  de,
  fr,
  ja,
  "pt-BR": pt,
};
export function languageFor(tag: string): Language {
  const base = tag.split("-")[0].toLowerCase();
  if (base === "pt") return "pt-BR";
  return Object.hasOwn(languages, base) ? (base as Language) : "en";
}

export function dictionary(language: Language) {
  const t = messages[language];
  const countries = new Intl.DisplayNames(language, { type: "region" });
  const plural = new Intl.PluralRules(language);
  const integer = new Intl.NumberFormat(language, { maximumFractionDigits: 0 });
  const names: Record<string, string> = t.cityNames;
  const units: Partial<Record<Intl.LDMLPluralRule, string>> = {
    one: t.pointsOne,
    few: t.pointsFew,
  };
  const decimal = new Intl.NumberFormat(language, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const zoom = new Intl.NumberFormat(language, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  return {
    language,
    areaName: (area: number) => {
      if (area === 0) return t.Russia;
      if (area === -1) return t.world;
      const regions: Record<number, string> = t.regions;
      return regions[area] ?? t.world;
    },
    country: (code: string) => countries.of(code) ?? code,
    t,
    format: integer.format,
    distance: (m: number) =>
      m < 1000
        ? `${integer.format(m)} ${t.m}`
        : `${decimal.format(m / 1000)} ${t.km}`,
    zoom: zoom.format,
    city: (name: string) => (Object.hasOwn(names, name) ? names[name] : name),
    points: (n: number) =>
      integer.format(n) +
      (language === "ja" ? "" : " ") +
      (units[plural.select(n)] ?? t.pts),
  };
}
export const english = dictionary("en");
export const Locale = createContext(english);
export const useLocale = () => useContext(Locale);
