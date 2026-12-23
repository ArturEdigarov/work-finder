"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import styles from "./applications.module.css";
import { isScoring, type ApplicationDetail, type Kind } from "./types";

/** Must match MIN_VACANCY_CHARS in backend/app/domain/scoring.py. */
const MIN_VACANCY_CHARS = 150;

type Props = {
  kind: Kind;
  detail: ApplicationDetail | null;
  pending: boolean;
  onScore: () => void;
};

/** Vacancy text → fit with the CV: scored by Claude or typed by hand. */
export function FitPanel({ kind, detail, pending, onScore }: Props) {
  const t = useTranslations("applications");
  const [length, setLength] = useState(detail?.vacancy_text?.length ?? 0);
  const working = detail !== null && isScoring(detail);
  const fit = detail?.fit_details;
  const problem =
    detail?.fit_status === "failed" || detail?.fit_status === "unavailable"
      ? detail.fit_status
      : null;

  return (
    <section className={styles.fitPanel}>
      <h3>{t("fitTitle")}</h3>
      <label className="field">
        <span>{t(`fields.vacancy_text_${kind}`)}</span>
        <textarea
          name="vacancy_text"
          className="input"
          rows={5}
          maxLength={30000}
          placeholder={t("vacancyPlaceholder")}
          defaultValue={detail?.vacancy_text ?? ""}
          onChange={(e) => setLength(e.target.value.trim().length)}
        />
      </label>
      <div className={styles.fitRow}>
        <button
          type="button"
          className="button button-quiet"
          disabled={pending || working || length < MIN_VACANCY_CHARS}
          onClick={onScore}
        >
          {working ? t("scoring") : t("score")}
        </button>
        <label className={styles.ownFit}>
          <span>{t("ownFit")}</span>
          <input
            key={detail?.fit_pct ?? "none"} // show a new score as soon as it arrives
            name="fit_pct"
            type="number"
            className="input"
            min={0}
            max={100}
            step={1}
            placeholder="?"
            defaultValue={detail?.fit_pct ?? ""}
          />
        </label>
      </div>
      <p className="hint">{t("scoreHint")}</p>
      {problem && <p className="error-text">{t(`fitProblem.${problem}`)}</p>}
      {fit && <FitResult fit={fit} />}
    </section>
  );
}

/** Claude's explanation: what matches, what is missing, what to clarify. */
export function FitResult({
  fit,
}: {
  fit: NonNullable<ApplicationDetail["fit_details"]>;
}) {
  const t = useTranslations("applications");
  return (
    <div className={styles.fitResult}>
      <p>{fit.explanation}</p>
      <FitList title={t("fitMatches")} items={fit.matches} mark />
      <FitList title={t("fitGaps")} items={fit.gaps} />
      <FitList title={t("fitQuestions")} items={fit.missing_info} />
    </div>
  );
}

function FitList({
  title,
  items,
  mark = false,
}: {
  title: string;
  items: string[];
  mark?: boolean;
}) {
  if (items.length === 0) return null;
  return (
    <div>
      <h4>{title}</h4>
      <ul>
        {items.map((item) => (
          <li key={item}>{mark ? <mark>{item}</mark> : item}</li>
        ))}
      </ul>
    </div>
  );
}
