import { readFileSync } from "node:fs";
import { defineConfig } from "vite";

const content = JSON.parse(readFileSync(new URL("./public/shelf-inspector.model.json", import.meta.url), "utf8"));
export default defineConfig({ define: { __SHELF_CONTENT__: JSON.stringify(content) } });
