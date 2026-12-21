import { locale, t } from "./content";
import type { SavedInspection } from "./types";

interface HistoryProps {
  items: SavedInspection[];
  activeId: string | undefined;
  disabled: boolean;
  onOpen: (id: string) => void;
}

export function History({ items, activeId, disabled, onOpen }: HistoryProps) {
  if (!items.length) return null;
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  return <details className="card history">
    <summary>{t("history.title")}</summary>
    <ul>{items.map((item) => <li key={item.id}>
      <button type="button" disabled={disabled || item.id === activeId} onClick={() => onOpen(item.id)}>
        {t("history.item", { date: date.format(item.created * 1000), id: item.id.slice(0, 6),
          status: t("history." + item.status) })}
      </button>
    </li>)}</ul>
  </details>;
}
