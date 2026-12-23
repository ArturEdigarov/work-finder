"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Intro } from "./Intro";
import { Tips } from "./Tips";

const SEEN_KEY = "work-finder:intro-seen";

function seen(): boolean {
  try {
    return localStorage.getItem(SEEN_KEY) !== null;
  } catch {
    return true; // storage is blocked: do not show it on every visit
  }
}

/** First visit: introduction, then tips. Later: again from the menu (`?intro=1`). */
export function IntroGate() {
  const router = useRouter();
  const requested = useSearchParams().has("intro");
  // Rendered only after the data has loaded, so there is no server markup to match.
  const [firstVisit, setFirstVisit] = useState(() => !seen());
  const [tips, setTips] = useState(false);

  function close() {
    try {
      localStorage.setItem(SEEN_KEY, "1");
    } catch {
      // Not remembered; nothing else depends on it.
    }
    setFirstVisit(false);
    setTips(true);
    if (requested) {
      router.replace("/applications", { scroll: false });
    }
  }

  if (firstVisit || requested) return <Intro onClose={close} />;
  return tips ? <Tips onDone={() => setTips(false)} /> : null;
}
