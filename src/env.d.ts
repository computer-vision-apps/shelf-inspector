/// <reference types="vite/client" />

interface ContentModel {
  schemaVersion: number;
  defaultLocale: string;
  locales: Record<string, Record<string, string>>;
}

/** The content model from public/shelf-inspector.model.json, inlined by Vite at build time. */
declare const __SHELF_CONTENT__: ContentModel;
