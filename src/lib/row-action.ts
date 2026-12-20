import type { KeyboardEvent } from "react";

/** Props for a clickable table row that has no button or link of its own: it takes focus, and Enter or Space does
 *  what a click does. Keys pressed on a link or button inside the row are left to that element. */
export function rowAction(act: () => void) {
  return {
    onClick: act,
    tabIndex: 0,
    onKeyDown: (e: KeyboardEvent) => {
      if (e.target !== e.currentTarget || (e.key !== "Enter" && e.key !== " ")) return;
      e.preventDefault(); // Space would scroll the page
      act();
    },
  };
}
