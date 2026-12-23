"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import shared from "@/app/applications/applications.module.css";
import { FitResult } from "@/app/applications/FitPanel";
import { api, errorCode } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/useErrorMessage";

import { Panel } from "./Panel";
import { isScoring, type Action, type VacancyDetail } from "./types";
import { Actions, Facts, Fit } from "./VacancyCard";
import styles from "./vacancies.module.css";

const POLL_MS = 3000;

/** The whole vacancy: text, fit with the profile, link to the original. */
export function VacancyPanel({
  id,
  onAction,
  onChanged,
  onClose,
}: {
  id: string;
  onAction: (vacancy: VacancyDetail, action: Action) => void;
  onChanged: () => void;
  onClose: () => void;
}) {
  const t = useTranslations("vacancies");
  const ta = useTranslations("applications");
  const errorMessage = useErrorMessage();
  const [vacancy, setVacancy] = useState<VacancyDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const { data, error } = await api.GET("/vacancies/{match_id}", {
      params: { path: { match_id: id } },
    });
    if (data) setVacancy(data);
    else setError(errorMessage(errorCode(error)));
  }, [id, errorMessage]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per vacancy
  }, [id]);

  const scoring = vacancy !== null && isScoring(vacancy);
  useEffect(() => {
    if (!scoring) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [scoring, load]);

  async function score() {
    setError(null);
    const { data, error } = await api.POST("/vacancies/{match_id}/score", {
      params: { path: { match_id: id } },
    });
    if (data) setVacancy(data);
    else setError(errorMessage(errorCode(error)));
    onChanged();
  }

  const problem =
    vacancy?.fit_status === "failed" || vacancy?.fit_status === "unavailable"
      ? vacancy.fit_status
      : null;

  return (
    <Panel
      title={vacancy?.title ?? "…"}
      onClose={onClose}
      footer={
        vacancy && (
          <div>
            <a
              className="button button-primary"
              href={vacancy.url}
              target="_blank"
              rel="noopener noreferrer"
            >
              {t("openSite")}
            </a>
            <Actions
              vacancy={vacancy}
              onAction={(action) => onAction(vacancy, action)}
            />
          </div>
        )
      }
    >
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {vacancy && (
        <>
          <p className={styles.company}>
            {vacancy.company ?? t("unknownCompany")}
          </p>
          <Facts vacancy={vacancy} />
          {vacancy.applied_before > 0 && (
            <p className={styles.notice}>{t("appliedBefore")}</p>
          )}
          <section className={shared.fitPanel}>
            <h3>{ta("fitTitle")}</h3>
            <Fit vacancy={vacancy} />
            {vacancy.skills.length > 0 && (
              <p className={styles.skills}>
                <span className="hint">{t("words")}:</span>
                {vacancy.skills.map((skill) => (
                  <mark key={skill}>{skill}</mark>
                ))}
              </p>
            )}
            {problem && (
              <p className="error-text">{ta(`fitProblem.${problem}`)}</p>
            )}
            {vacancy.fit_details ? (
              <FitResult fit={vacancy.fit_details} />
            ) : (
              vacancy.can_score &&
              !scoring && (
                <>
                  <button
                    type="button"
                    className="button button-quiet"
                    onClick={() => void score()}
                  >
                    {t("score")}
                  </button>
                  <p className="hint">{t("scoreHint")}</p>
                </>
              )
            )}
          </section>
          <section className={styles.text}>
            <h3>{t("textTitle")}</h3>
            <p>{vacancy.text || t("noText")}</p>
          </section>
        </>
      )}
    </Panel>
  );
}
