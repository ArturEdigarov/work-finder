"use client";

import { useTranslations } from "next-intl";

import type { Stats } from "@/app/applications/types";
import { useFormats } from "@/lib/useFormats";

import styles from "./Funnel.module.css";

/** Counts and the share that made it from the previous stage. The endings sit below. */
export function Funnel({ stats }: { stats: Stats }) {
  const t = useTranslations("stats");
  const formats = useFormats();
  const top = Math.max(stats.applied, 1);

  return (
    <>
      <ol className={styles.funnel}>
        {stats.funnel.map((stage) => (
          <li key={stage.status}>
            <span>{formats.status(stats.kind, stage.status)}</span>
            <span className={styles.track} aria-hidden="true">
              <span
                className={styles.bar}
                style={{ width: `${(100 * stage.count) / top}%` }}
              />
            </span>
            <strong>{stage.count}</strong>
            <span
              className={styles.rate}
              title={stage.rate === null ? undefined : t("rateHint")}
            >
              {stage.rate !== null && `${stage.rate}%`}
            </span>
          </li>
        ))}
      </ol>
      <p className="hint">
        {t("endings", {
          waiting: stats.waiting,
          rejected: stats.rejected,
          closed: stats.withdrawn,
        })}
      </p>
    </>
  );
}
