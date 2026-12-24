"use client";

import { useEffect } from "react";

/**
 * Scrolls to the element named in the URL hash (".../bids/<id>#C4") once the page is shown.
 * The browser does this by itself on a full page load, but not when Next.js swaps the page
 * in after a click (the content streams in after the URL changes).
 */
export function ScrollToHash() {
  useEffect(() => {
    // setTimeout, not requestAnimationFrame: rAF is paused in background tabs
    const timer = setTimeout(() => {
      const id = decodeURIComponent(window.location.hash.slice(1));
      if (id) document.getElementById(id)?.scrollIntoView({ block: "start" });
    }, 0);
    return () => clearTimeout(timer);
  }, []);
  return null;
}
