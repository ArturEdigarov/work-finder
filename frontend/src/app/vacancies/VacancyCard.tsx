"use client";

import { useTranslations } from "next-intl";
import type { CSSProperties } from "react";

import shared from "@/app/applications/applications.module.css";
import { useFormats } from "@/lib/useFormats";

import { isScoring, type Action, type Vacancy } from "./types";
import styles from "./vacancies.module.css";

export function Facts({ vacancy }: { vacancy: Vacancy }) {
  const t = useTranslations("vacancies");
  const formats = useFormats();
  const place = [
    vacancy.location,
    vacancy.distance_km !== null && `${vacancy.distance_km} km`,
  ].filter(Boolean);
  const facts = [
    place.join(", ") || "?",
    vacancy.pay_period
      ? formats.pay({
          ...vacancy,
          currency: "EUR",
          pay_period: vacancy.pay_period,
        })
      : t("payUnknown"),
    ...vacancy.job_types.map((type) => t(`jobTypes.${type}`)),
    vacancy.home_office && t("homeOffice"),
    vacancy.posted_on && t("posted", { date: formats.day(vacancy.posted_on) }),
  ].filter(Boolean);
  return (
    <ul className={styles.facts}>
      {facts.map((fact) => (
        <li key={String(fact)}>{fact}</li>
      ))}
    </ul>
  );
}

export function Fit({ vacancy }: { vacancy: Vacancy }) {
  const t = useTranslations("vacancies");
  const ta = useTranslations("applications");
  if (isScoring(vacancy)) return <span className="hint">{ta("scoring")}</span>;
  if (vacancy.fit_pct === null) {
    return vacancy.status === "new" ? (
      <span className="hint">{t("notScored")}</span>
    ) : null;
  }
  return (
    <span
      className={shared.fit}
      style={{ "--fit": `${vacancy.fit_pct}%` } as CSSProperties}
    >
      {t("fit", { pct: vacancy.fit_pct })}
    </span>
  );
}

export function Actions({
  vacancy,
  onAction,
}: {
  vacancy: Vacancy;
  onAction: (action: Action) => void;
}) {
  const t = useTranslations("vacancies");
  const button = (action: Action, label: string) => (
    <button
      type="button"
      className="button button-quiet button-small"
      onClick={() => onAction(action)}
    >
      {label}
    </button>
  );
  return (
    <div className={styles.actions}>
      {button("applied", t("applied"))}
      {button("saved", t("save"))}
      {vacancy.status === "new" && button("skip", t("skip"))}
      {vacancy.status === "skipped" && button("restore", t("restore"))}
    </div>
  );
}

export function VacancyCard({
  vacancy,
  onOpen,
  onAction,
}: {
  vacancy: Vacancy;
  onOpen: () => void;
  onAction: (action: Action) => void;
}) {
  const t = useTranslations("vacancies");
  return (
    <li className={styles.item}>
      <div className={styles.itemHead}>
        <div className={shared.name}>
          <h2>
            <button type="button" onClick={onOpen}>
              {vacancy.title}
            </button>
          </h2>
          <span>{vacancy.company ?? t("unknownCompany")}</span>
        </div>
        <Fit vacancy={vacancy} />
      </div>
      <Facts vacancy={vacancy} />
      {vacancy.skills.length > 0 && (
        <p className={styles.skills}>
          <span className="visually-hidden">{t("words")}: </span>
          {vacancy.skills.map((skill) => (
            <mark key={skill}>{skill}</mark>
          ))}
        </p>
      )}
      {vacancy.applied_before > 0 && (
        <p className={styles.notice}>{t("appliedBefore")}</p>
      )}
      {vacancy.status === "filtered" && vacancy.reason ? (
        <p className="hint">
          {t(`reasons.${vacancy.reason}` as "reasons.too_far")}
        </p>
      ) : (
        <Actions vacancy={vacancy} onAction={onAction} />
      )}
    </li>
  );
}
