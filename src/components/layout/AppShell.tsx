"use client";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { X } from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";

/** The sidebar as a drawer, for screens too narrow to show it all the time. A modal <dialog> keeps focus inside,
 *  closes on Escape and gives focus back to the menu button. */
function MenuDrawer({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);
  return (
    <dialog
      ref={ref}
      aria-label="Menu"
      onClose={onClose}
      onClick={(e) => {
        // the backdrop is the dialog itself; a link may lead to the page already open
        if (e.target === ref.current || (e.target as Element).closest("a")) ref.current?.close();
      }}
      className="fixed inset-y-0 left-0 m-0 h-dvh max-h-none w-64 max-w-[85vw] bg-[var(--bg-elevated)] p-0 text-[var(--text)] backdrop:bg-black/60 md:hidden"
    >
      <button
        type="button"
        onClick={() => ref.current?.close()}
        aria-label="Close menu"
        className="absolute top-2 right-2 z-10 rounded-lg p-2 text-[var(--text-dim)] hover:text-[var(--text)]"
      >
        <X size={18} />
      </button>
      <Sidebar />
    </dialog>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  // The page the menu was opened on: going to another page closes it.
  const [menuAt, setMenuAt] = useState<string | null>(null);
  return (
    <div className="flex h-screen w-full overflow-hidden bg-[var(--bg)]">
      <div className="hidden shrink-0 md:block">
        <Sidebar />
      </div>
      {menuAt === pathname && <MenuDrawer onClose={() => setMenuAt(null)} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onMenu={() => setMenuAt(pathname)} />
        <main className="flex-1 overflow-y-auto p-4">{children}</main>
      </div>
    </div>
  );
}
