const model = __SHELF_CONTENT__;
const placeholders = (message) => [...message.matchAll(/\{([\w]+)\}/g)].map((match) => match[1]).sort().join();
const defaultContent = model.locales[model.defaultLocale];

for (const dictionary of Object.values(model.locales)) {
  if (model.schemaVersion !== 1 || !defaultContent
      || Object.keys(dictionary).length !== Object.keys(defaultContent).length
      || Object.entries(defaultContent).some(([key, value]) => typeof dictionary[key] !== "string"
        || placeholders(dictionary[key]) !== placeholders(value))) {
    throw new Error("Invalid content model");
  }
}

const supported = navigator.languages.map((language) => language.split("-")[0]).find((language) => model.locales[language]);
export const locale = supported ?? model.defaultLocale;
document.documentElement.lang = locale;

export function t(key, values = {}) {
  const message = model.locales[locale][key] ?? defaultContent[key] ?? "";
  return message.replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? ""));
}

export function percent(value) {
  return new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 1 }).format(value);
}

export function errorText(error) {
  return t("error." + error.message) || t("state.requestError");
}
