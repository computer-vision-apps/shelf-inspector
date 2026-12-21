const model = __SHELF_CONTENT__;
const placeholders = (message: string) =>
  [...message.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort().join();

/** Throws when a locale is missing keys or uses different placeholders than the default locale. */
export function validateContent(content: ContentModel): Record<string, string> {
  const defaults = content.locales[content.defaultLocale];
  if (content.schemaVersion !== 1 || !defaults) throw new Error("Invalid content model");
  for (const dictionary of Object.values(content.locales)) {
    const keys = Object.keys(dictionary);
    if (keys.length !== Object.keys(defaults).length || Object.entries(defaults).some(([key, value]) =>
      typeof dictionary[key] !== "string" || placeholders(dictionary[key]) !== placeholders(value))) {
      throw new Error("Invalid content model");
    }
  }
  return defaults;
}

const defaultContent = validateContent(model);
const supported = navigator.languages.map((language) => language.split("-")[0])
  .find((language) => language !== undefined && language in model.locales);
export const locale = supported ?? model.defaultLocale;
document.documentElement.lang = locale;

export function t(key: string, values: Record<string, string | number> = {}): string {
  const message = model.locales[locale]?.[key] ?? defaultContent[key] ?? "";
  return message.replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ""));
}

export function percent(value: number): string {
  return new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 }).format(value);
}

export function errorText(error: unknown): string {
  const code = error instanceof Error ? error.message : "request";
  return t("error." + code) || t("state.requestError");
}
