"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { api, errorCode } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/useErrorMessage";

import { JOB_TYPES, type Search, type SearchInput } from "./types";
import styles from "./vacancies.module.css";

const LANGUAGES = { de: "Deutsch", en: "English" } as const;

type Props = { search: Search; onSaved: (search: Search) => void };

const words = (value: FormDataEntryValue | null) =>
  String(value ?? "")
    .split(/[,;\n]/)
    .map((word) => word.trim())
    .filter(Boolean);

function read(form: FormData): SearchInput {
  const minPay = String(form.get("min_pay") ?? "").trim();
  return {
    criteria: {
      roles: words(form.get("roles")),
      location: String(form.get("location") ?? "").trim() || null,
      radius_km: Number(form.get("radius_km") || 0),
      remote: form.has("remote"),
      exclude: words(form.get("exclude")),
      job_types: form.getAll(
        "job_types",
      ) as SearchInput["criteria"]["job_types"],
      languages: form.getAll(
        "languages",
      ) as SearchInput["criteria"]["languages"],
      min_pay: minPay ? Number(minPay) : null,
    },
    enabled: form.has("enabled"),
    auto_score: form.has("auto_score"),
  };
}

/** What to look for. Saving starts a search with the new criteria. */
export function SearchForm({ search, onSaved }: Props) {
  const t = useTranslations("vacancies");
  const errorMessage = useErrorMessage();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Lists with a default are optional in the generated type.
  const {
    exclude = [],
    job_types = [],
    languages = [],
    ...criteria
  } = search.criteria;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = read(new FormData(event.currentTarget));
    setPending(true);
    setError(null);
    const { data, error } = await api.PUT("/vacancies/search", { body });
    setPending(false);
    if (data) onSaved(data);
    else setError(errorMessage(errorCode(error)));
  }

  const check = (
    name: string,
    label: string,
    checked: boolean,
    value?: string,
  ) => (
    <label key={value ?? name} className={styles.check}>
      <input
        type="checkbox"
        name={name}
        value={value}
        defaultChecked={checked}
      />
      <span>{label}</span>
    </label>
  );

  return (
    <form onSubmit={submit} className={styles.form}>
      <label className="field">
        <span>{t("form.roles")}</span>
        <textarea
          name="roles"
          className="input"
          rows={2}
          required
          maxLength={500}
          placeholder="Frontend Entwickler, Webentwickler"
          defaultValue={criteria.roles.join(", ")}
        />
        <span className="hint">{t("form.rolesHint")}</span>
      </label>
      <div className={styles.row}>
        <label className="field">
          <span>{t("form.location")}</span>
          <input
            name="location"
            className="input"
            maxLength={80}
            defaultValue={criteria.location ?? ""}
          />
        </label>
        <label className="field">
          <span>{t("form.radius")}</span>
          <input
            name="radius_km"
            type="number"
            min={0}
            max={200}
            className="input"
            defaultValue={criteria.radius_km}
          />
        </label>
        <label className="field">
          <span>{t("form.minPay")}</span>
          <input
            name="min_pay"
            type="number"
            min={1}
            max={100000}
            placeholder="?"
            className="input"
            defaultValue={criteria.min_pay ?? ""}
          />
        </label>
      </div>
      {check("remote", t("form.remote"), criteria.remote ?? false)}
      <label className="field">
        <span>{t("form.exclude")}</span>
        <input
          name="exclude"
          className="input"
          maxLength={500}
          placeholder={t("form.excludePlaceholder")}
          defaultValue={exclude.join(", ")}
        />
      </label>
      <fieldset className={styles.checks}>
        <legend>{t("form.jobTypes")}</legend>
        {JOB_TYPES.map((type) =>
          check(
            "job_types",
            t(`jobTypes.${type}`),
            job_types.includes(type),
            type,
          ),
        )}
      </fieldset>
      <fieldset className={styles.checks}>
        <legend>{t("form.languages")}</legend>
        {(["de", "en"] as const).map((code) =>
          check("languages", LANGUAGES[code], languages.includes(code), code),
        )}
      </fieldset>
      <p className="hint">{t("form.anyHint")}</p>
      <div className={styles.switches}>
        {check("enabled", t("form.enabled"), search.enabled)}
        {check("auto_score", t("form.autoScore"), search.auto_score)}
      </div>
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      <button className="button button-primary" disabled={pending}>
        {t("form.submit")}
      </button>
    </form>
  );
}
