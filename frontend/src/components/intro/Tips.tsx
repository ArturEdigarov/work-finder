"use client";

import { useTranslations } from "next-intl";
import { useEffect, useLayoutEffect, useState } from "react";

import styles from "./tips.module.css";

const TIPS = ["add", "today", "status", "export", "vacancies"] as const;
const GAP = 14;
const MARGIN = 12;
const BUBBLE_WIDTH = 300;

const target = (name: string) =>
  document.querySelector<HTMLElement>(`[data-tip="${name}"]`);

/** Short hints next to the real buttons. Tips without a target on the page are skipped. */
export function Tips({ onDone }: { onDone: () => void }) {
  const t = useTranslations("tips");
  const [names] = useState(() => TIPS.filter((name) => target(name)));
  const [index, setIndex] = useState(0);
  const [box, setBox] = useState<DOMRect | null>(null);
  const name = names[index];

  useEffect(() => {
    if (!name) onDone();
  }, [name, onDone]);

  useLayoutEffect(() => {
    const element = name ? target(name) : null;
    if (!element) return;
    element.scrollIntoView({ block: "center" });
    const measure = () => setBox(element.getBoundingClientRect());
    measure();
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [name]);

  if (!name || !box) return null;
  const last = index === names.length - 1;
  const below = box.bottom + 190 < window.innerHeight;
  const width = Math.min(BUBBLE_WIDTH, window.innerWidth - 2 * MARGIN);
  const left = Math.min(
    Math.max(box.left, MARGIN),
    window.innerWidth - width - MARGIN,
  );

  return (
    <div
      role="dialog"
      aria-labelledby="tip-text"
      onKeyDown={(e) => e.key === "Escape" && onDone()}
    >
      <div
        className={styles.ring}
        style={{
          left: box.left - 5,
          top: box.top - 5,
          width: box.width + 10,
          height: box.height + 10,
        }}
      />
      <div
        className={styles.bubble}
        style={{
          left,
          width,
          ...(below
            ? { top: box.bottom + GAP }
            : { bottom: window.innerHeight - box.top + GAP }),
        }}
      >
        <p id="tip-text">{t(name)}</p>
        <div>
          <span>
            {index + 1} / {names.length}
          </span>
          {!last && (
            <button type="button" className={styles.skip} onClick={onDone}>
              {t("skip")}
            </button>
          )}
          <button
            key={name}
            autoFocus
            type="button"
            className="button button-primary button-small"
            onClick={() => (last ? onDone() : setIndex(index + 1))}
          >
            {last ? t("done") : t("next")}
          </button>
        </div>
      </div>
    </div>
  );
}
