"use client";

/** A sortable column header: a real button, so Tab, Enter and Space work, with the order announced (aria-sort). */
export function SortTh({
  children,
  active,
  ascending,
  onSort,
  right = false,
  last = false,
  title,
}: {
  children: React.ReactNode;
  active: boolean;
  ascending: boolean;
  onSort: () => void;
  right?: boolean;
  last?: boolean;
  title?: string;
}) {
  return (
    <th
      aria-sort={active ? (ascending ? "ascending" : "descending") : undefined}
      title={title}
      className={`pb-2 font-medium ${last ? "" : "pr-3"} ${right ? "text-right" : ""}`}
    >
      <button type="button" onClick={onSort} className="cursor-pointer font-medium hover:text-[var(--text)]">
        {children}
        <span aria-hidden="true" className="ml-0.5 text-[9px] text-[var(--text-faint)]">{active ? (ascending ? "▲" : "▼") : "↕"}</span>
      </button>
    </th>
  );
}
