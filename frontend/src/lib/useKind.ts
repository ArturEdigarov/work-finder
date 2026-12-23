import { useSyncExternalStore } from "react";

import type { Kind } from "@/app/applications/types";

const KEY = "work-finder:kind";
const listeners = new Set<() => void>();
let current: Kind | null = null;

/** The list chosen in this tab: shared by all pages and kept after a reload. */
export function currentKind(): Kind {
  if (current === null) {
    try {
      current =
        sessionStorage.getItem(KEY) === "freelance" ? "freelance" : "job";
    } catch {
      current = "job"; // storage is blocked
    }
  }
  return current;
}

function setKind(next: Kind) {
  current = next;
  try {
    sessionStorage.setItem(KEY, next);
  } catch {
    // Not kept after a reload; everything else works.
  }
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}

export function useKind(): [Kind, (kind: Kind) => void] {
  const kind = useSyncExternalStore<Kind>(subscribe, currentKind, () => "job");
  return [kind, setKind];
}
