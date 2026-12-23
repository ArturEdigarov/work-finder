"use client";

import { useTranslations } from "next-intl";

import type { Stats } from "@/app/applications/types";
import { useFormats } from "@/lib/useFormats";

import styles from "./Figures.module.css";

/** Four numbers that answer "how is it going?". A dash means there is no data yet. */
export function Figures({ stats }: { stats: Stats }) {
  const t = useTranslations("stats");
  const formats = useFormats();
  const pay = stats.pay[0];
  const percent = (value: number | null) =>
    value === null ? "–" : `${value}%`;

  const averagePay = {
    value: pay ? formats.money(pay.average, pay.currency) : "–",
    label: pay
      ? t(`averagePay.${pay.basis}`, { known: pay.count, all: stats.applied })
      : t("noPay"),
  };
  const fit = {
    value: percent(stats.fit_average),
    label: t("fit", { known: stats.fit_known, all: stats.applied }),
  };
  const figures =
    stats.kind === "job"
      ? [
          averagePay,
          fit,
          { value: percent(stats.response_rate), label: t("responseRate") },
          {
            value:
              stats.response_days === null
                ? "–"
                : t("days", { count: stats.response_days }),
            label: t("responseDays"),
          },
        ]
      : [
          averagePay,
          { value: percent(stats.win_rate), label: t("winRate") },
          {
            value: stats.connects_per_reply ?? "–",
            label: t("connects", { spent: stats.connects_spent }),
          },
          {
            value:
              stats.earned
                .map((m) => formats.money(m.amount, m.currency))
                .join(" + ") || "–",
            label: t("earned"),
          },
        ];

  return (
    <dl className={styles.figures}>
      {figures.map(({ value, label }) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
