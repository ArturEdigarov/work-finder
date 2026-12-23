"use client";

import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";

import { useFormats } from "@/lib/useFormats";

import { StatusSelect } from "./StatusSelect";
import styles from "./applications.module.css";
import {
  isScoring,
  statusesOf,
  type Application,
  type Kind,
  type Status,
} from "./types";

type SortKey = "company" | "pay" | "fit" | "status" | "date";
type Sort = { key: SortKey; descending: boolean };

const HOURS_PER_MONTH = 160;

/** Comparable monthly amount, only for ordering rows; statistics never mix pay periods. */
function monthly(app: Application): number | null {
  const pay = app.pay_max ?? app.pay_min;
  if (pay === null) return null;
  if (app.pay_period === "hour") return pay * HOURS_PER_MONTH;
  return app.pay_period === "year" ? pay / 12 : pay;
}

function sortValue(app: Application, key: SortKey): string | number | null {
  switch (key) {
    case "company":
      return app.company.toLocaleLowerCase();
    case "pay":
      return monthly(app);
    case "fit":
      return app.fit_pct;
    case "status":
      return statusesOf(app.kind).indexOf(app.status);
    case "date":
      return app.applied_on;
  }
}

function compare(a: Application, b: Application, { key, descending }: Sort) {
  const [x, y] = [sortValue(a, key), sortValue(b, key)];
  if (x === null || y === null) {
    return Number(x === null) - Number(y === null); // unknown values go last
  }
  const order =
    typeof x === "string" && typeof y === "string"
      ? x.localeCompare(y)
      : Number(x) - Number(y);
  return descending ? -order : order;
}

type Props = {
  apps: Application[];
  kind: Kind;
  onOpen: (app: Application) => void;
  onStatus: (app: Application, status: Status) => void;
};

export function ApplicationsTable({ apps, kind, onOpen, onStatus }: Props) {
  const t = useTranslations("applications");
  const formats = useFormats();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<Status | "all">("all");
  const [sort, setSort] = useState<Sort>({ key: "date", descending: true });

  const rows = useMemo(() => {
    const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
    return apps
      .filter((a) => status === "all" || a.status === status)
      .filter((a) => {
        const text = [a.company, a.title, a.location, a.source]
          .join(" ")
          .toLocaleLowerCase();
        return words.every((w) => text.includes(w));
      })
      .sort((a, b) => compare(a, b, sort));
  }, [apps, query, status, sort]);

  function header(key: SortKey, label: string) {
    const active = sort.key === key;
    const direction = sort.descending ? "descending" : "ascending";
    return (
      <th scope="col" aria-sort={active ? direction : undefined}>
        <button
          type="button"
          onClick={() =>
            setSort({
              key,
              descending: active ? !sort.descending : key !== "company",
            })
          }
        >
          {label}
          <span aria-hidden="true">
            {active ? (sort.descending ? " ↓" : " ↑") : ""}
          </span>
        </button>
      </th>
    );
  }

  return (
    <section className={styles.card} aria-label={t("listLabel")}>
      <div className={styles.filters}>
        <input
          type="search"
          className="input"
          placeholder={t("search")}
          aria-label={t("search")}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select
          className="input"
          aria-label={t("filterStatus")}
          value={status}
          onChange={(e) => setStatus(e.target.value as Status | "all")}
        >
          <option value="all">{t("allStatuses")}</option>
          {statusesOf(kind).map((s) => (
            <option key={s} value={s}>
              {formats.status(kind, s)}
            </option>
          ))}
        </select>
      </div>

      {rows.length === 0 ? (
        <p className="hint">{t("nothingFound")}</p>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              {header("company", t(`columns.${kind}.company`))}
              {header("pay", t(`columns.${kind}.pay`))}
              {header("fit", t("columns.fit"))}
              {header("status", t("columns.status"))}
              {header("date", t("columns.date"))}
              <th scope="col">
                {t(kind === "job" ? "columns.source" : "columns.connects")}
              </th>
              <th scope="col">{t("columns.next")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((app) => (
              <tr key={app.id}>
                <td className={styles.name}>
                  <button type="button" onClick={() => onOpen(app)}>
                    {app.company}
                  </button>
                  <span>
                    {[app.title, app.location].filter(Boolean).join(", ")}
                  </span>
                </td>
                <td data-label={t(`columns.${kind}.pay`)}>
                  {formats.pay(app)}
                </td>
                <td data-label={t("columns.fit")}>
                  <Fit app={app} />
                </td>
                <td data-label={t("columns.status")}>
                  <StatusSelect app={app} onChange={(s) => onStatus(app, s)} />
                </td>
                <td data-label={t("columns.date")}>
                  {app.applied_on ? formats.day(app.applied_on) : "–"}
                </td>
                <td
                  data-label={t(
                    kind === "job" ? "columns.source" : "columns.connects",
                  )}
                >
                  {(kind === "job" ? app.source : app.connects) ?? "–"}
                </td>
                <td
                  data-label={t("columns.next")}
                  className={app.todo ? styles.due : undefined}
                >
                  <NextStep app={app} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Fit({ app }: { app: Application }) {
  const t = useTranslations("applications");
  if (isScoring(app)) return <span className="hint">{t("scoringShort")}</span>;
  if (app.fit_pct === null) return <>?</>;
  return (
    <span
      className={styles.fit}
      style={{ "--fit": `${app.fit_pct}%` } as React.CSSProperties}
    >
      {app.fit_pct}%
    </span>
  );
}

function NextStep({ app }: { app: Application }) {
  const t = useTranslations("applications");
  const formats = useFormats();
  if (app.next_step || app.next_step_on) {
    const date = app.next_step_on ? formats.day(app.next_step_on) : null;
    return <>{[app.next_step, date].filter(Boolean).join(", ")}</>;
  }
  if (app.todo) {
    return <>{t(`todo.${app.todo.kind}`, { days: app.todo.days ?? 0 })}</>;
  }
  return <>–</>;
}
