"use client";
import { Menu, Star, Bell, Download, Settings, User, Crosshair, X } from "lucide-react";
import { useFocus } from "@/lib/focus";
import { GlobalSearch } from "@/components/layout/GlobalSearch";

export function TopBar({ onMenu }: { onMenu: () => void }) {
  const { focusName, clearFocus } = useFocus();
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b border-[var(--panel-border)] bg-[var(--bg-elevated)] px-3 md:gap-4 md:px-5">
      <button
        type="button"
        onClick={onMenu}
        aria-label="Open menu"
        aria-haspopup="dialog"
        className="shrink-0 rounded-lg p-2 text-[var(--text-dim)] hover:bg-white/5 hover:text-[var(--text)] md:hidden"
      >
        <Menu size={18} />
      </button>

      {/* Global search */}
      <GlobalSearch />

      {focusName && (
        <button
          onClick={clearFocus}
          title="Clear cross-filter focus"
          className="flex shrink-0 items-center gap-1.5 rounded-full border border-[var(--accent)]/40 bg-[var(--accent)]/15 px-3 py-1.5 text-xs font-medium text-[var(--accent)] hover:bg-[var(--accent)]/25"
        >
          <Crosshair size={13} /> Focus: {focusName} <X size={12} />
        </button>
      )}

      <div className="ml-auto flex items-center gap-1">
        <button className="hidden items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm sm:flex lg:px-3 text-[var(--text-dim)] hover:bg-white/5 hover:text-[var(--text)]">
          <Star size={15} /> <span className="sr-only lg:not-sr-only">Watchlist</span>
        </button>
        <button className="relative flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm lg:px-3 text-[var(--text-dim)] hover:bg-white/5 hover:text-[var(--text)]">
          <Bell size={15} /> <span className="sr-only lg:not-sr-only">Alerts</span>
          <span className="ml-0.5 rounded-full bg-[var(--risk-high)] px-1.5 py-0.5 text-[10px] font-semibold text-white">12</span>
        </button>
        <button className="hidden items-center gap-1.5 rounded-lg px-2 py-1.5 text-sm sm:flex lg:px-3 text-[var(--text-dim)] hover:bg-white/5 hover:text-[var(--text)]">
          <Download size={15} /> <span className="sr-only lg:not-sr-only">Downloads</span>
        </button>
        <button aria-label="Settings" className="hidden rounded-lg sm:block p-2 text-[var(--text-dim)] hover:bg-white/5 hover:text-[var(--text)]">
          <Settings size={16} />
        </button>
        <button aria-label="Account" className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--panel)] ring-1 ring-[var(--panel-border)]">
          <User size={16} className="text-[var(--text-dim)]" />
        </button>
      </div>
    </header>
  );
}
