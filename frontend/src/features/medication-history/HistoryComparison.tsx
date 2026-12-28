import * as stylex from "@stylexjs/stylex";
import { useEffect, useRef, useState } from "react";
import { tokens } from "../../shared/styles/tokens.stylex";
import { medicationNames } from "./ClinicalProfileComparison";
import { formatDateTimeJst } from "./PatientSearchPanel";
import type { CareEvent } from "./schemas";

const NARROW_WIDTH = "(max-width: 767px)";

const styles = stylex.create({
  columns: {
    display: "grid",
    gridAutoFlow: "column",
    gridAutoColumns: "minmax(0, 1fr)",
    gap: 8,
    marginBottom: 24,
  },
  card: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    borderRadius: 8,
    padding: 12,
    overflowWrap: "anywhere",
  },
  entry: { whiteSpace: "pre-wrap" },
  details: { marginTop: 8 },
});

export function useHistoryComparison(events: CareEvent[]) {
  const [limit, setLimit] = useState(() => (globalThis.matchMedia?.(NARROW_WIDTH).matches ? 2 : 3));
  const [selection, setSelection] = useState<{ ids: string[]; adjusted: boolean }>({
    ids: [],
    adjusted: false,
  });
  const validEventIdsRef = useRef<Set<string>>(new Set());
  validEventIdsRef.current = new Set(events.map((event) => event.id));

  useEffect(() => {
    const query = globalThis.matchMedia?.(NARROW_WIDTH);
    if (!query) return;
    const updateLimit = ({ matches }: Pick<MediaQueryList, "matches">) => {
      setLimit(matches ? 2 : 3);
      if (matches) {
        setSelection((current) => {
          const validIds = current.ids.filter((id) => validEventIdsRef.current.has(id));
          if (validIds.length > 2) {
            return { ids: validIds.slice(-2), adjusted: true };
          }
          return validIds.length !== current.ids.length
            ? { ids: validIds, adjusted: false }
            : current;
        });
      } else {
        setSelection((current) => (current.adjusted ? { ...current, adjusted: false } : current));
      }
    };
    updateLimit(query);
    query.addEventListener("change", updateLimit);
    return () => query.removeEventListener("change", updateLimit);
  }, []);

  const byId = new Map(events.map((event) => [event.id, event]));
  const ids = selection.ids.filter((id) => byId.has(id)).slice(-limit);
  const records = ids.flatMap((id) => {
    const event = byId.get(id);
    return event ? [event] : [];
  });

  function toggle(id: string) {
    if (!ids.includes(id) && ids.length >= limit) return;
    setSelection({
      ids: ids.includes(id) ? ids.filter((selectedId) => selectedId !== id) : [...ids, id],
      adjusted: false,
    });
  }

  return { records, ids, toggle, atLimit: ids.length >= limit, adjusted: selection.adjusted };
}

export function HistoryComparison({ records }: { records: CareEvent[] }) {
  if (!records.length) return null;
  return (
    <section aria-label="履歴の並列比較">
      <h2>履歴の並列比較</h2>
      <div {...stylex.props(styles.columns)}>
        {records.map((event) => {
          const medications = medicationNames(event.dispensed_medications);
          const displayEntries = Object.entries(event.effective_entries ?? event.draft ?? {});
          const originalEntries = event.has_confirmed_revisions
            ? Object.entries(event.draft ?? {})
            : [];
          const status = event.reopen_pending
            ? "差分確認待ち"
            : event.confirmed_at
              ? event.has_confirmed_revisions
                ? "確定済み（追記・訂正反映済み）"
                : "確定済み"
              : event.draft
                ? "下書き"
                : "未記載";
          return (
            <article key={event.id} {...stylex.props(styles.card)}>
              <h3>{event.event_type_name}</h3>
              <p>{event.store_name || "記録元店舗名なし"}</p>
              <p>
                {formatDateTimeJst(event.occurred_at)}・{status}
              </p>
              {medications.length > 0 ? <p>処方・調剤薬: {medications.join("、")}</p> : null}
              {displayEntries.length > 0 ? (
                <dl>
                  {displayEntries.map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd {...stylex.props(styles.entry)}>{value}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              {originalEntries.length > 0 ? (
                <details {...stylex.props(styles.details)}>
                  <summary>原記載（履歴）</summary>
                  <dl>
                    {originalEntries.map(([label, value]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd {...stylex.props(styles.entry)}>{value}</dd>
                      </div>
                    ))}
                  </dl>
                </details>
              ) : null}
            </article>
          );
        })}
      </div>
    </section>
  );
}
