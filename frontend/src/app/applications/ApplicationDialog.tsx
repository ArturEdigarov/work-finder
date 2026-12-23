"use client";

import { useTranslations } from "next-intl";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type SyntheticEvent,
} from "react";

import { api, errorCode } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/useErrorMessage";
import { todayIso, useFormats } from "@/lib/useFormats";

import { FitPanel } from "./FitPanel";
import styles from "./applications.module.css";
import {
  CURRENCIES,
  isScoring,
  JOB_TYPES,
  PAY_PERIODS,
  statusesOf,
  type Application,
  type ApplicationDetail,
  type ApplicationInput,
  type Kind,
  type Status,
} from "./types";

const POLL_MS = 3000;

type Props = {
  id: string | null; // null: a new application
  kind: Kind;
  apps: Application[];
  onChanged: () => void;
  onOpen: (id: string) => void;
  initialError: string | null;
  onError: (message: string) => void;
  onClose: () => void;
};

/** Loads the full record (notes, vacancy text, history) before showing the form. */
export function ApplicationDialog({ id, ...props }: Props) {
  const [detail, setDetail] = useState<ApplicationDetail | null>(null);
  const { onClose } = props;

  useEffect(() => {
    if (!id) return;
    void api
      .GET("/applications/{application_id}", {
        params: { path: { application_id: id } },
      })
      .then(({ data }) => (data ? setDetail(data) : onClose()));
    // Load once per id: the parent's callbacks change on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  if (id && !detail) return null;
  return (
    <Editor
      {...props}
      kind={detail?.kind ?? props.kind}
      detail={detail}
      onDetail={setDetail}
    />
  );
}

type EditorProps = Omit<Props, "id"> & {
  detail: ApplicationDetail | null;
  onDetail: (detail: ApplicationDetail) => void;
};

function text(form: FormData, name: string): string | null {
  return String(form.get(name) ?? "").trim() || null;
}

function number(form: FormData, name: string): number | null {
  const value = text(form, name);
  return value === null ? null : Number(value);
}

/** Everything the form holds. Empty inputs become null: "unknown", never zero. */
function readFields(form: FormData, kind: Kind) {
  const common = {
    company: text(form, "company") ?? "",
    title: text(form, "title") ?? "",
    location: text(form, "location"),
    url: text(form, "url"),
    source: text(form, "source"),
    cv_version: text(form, "cv_version"),
    contact: text(form, "contact"),
    notes: text(form, "notes"),
    vacancy_text: text(form, "vacancy_text"),
    next_step: text(form, "next_step"),
    next_step_on: text(form, "next_step_on"),
    applied_on: text(form, "applied_on"),
    pay_min: number(form, "pay_min"),
    pay_max: number(form, "pay_max"),
    currency: text(form, "currency") ?? "EUR",
    pay_period: (text(form, "pay_period") ??
      "month") as ApplicationInput["pay_period"],
    fit_pct: number(form, "fit_pct"),
  };
  return kind === "job"
    ? {
        ...common,
        job_type: text(form, "job_type") as ApplicationInput["job_type"],
      }
    : {
        ...common,
        connects: number(form, "connects"),
        competitors: number(form, "competitors"),
        client_rating: number(form, "client_rating"),
        earned: number(form, "earned"),
      };
}

function Editor({
  kind,
  apps,
  detail,
  onDetail,
  onChanged,
  onOpen,
  initialError,
  onError,
  onClose,
}: EditorProps) {
  const t = useTranslations("applications");
  const errorMessage = useErrorMessage();
  const formats = useFormats();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const dirty = useRef(false);
  const isNew = detail === null;
  const [status, setStatus] = useState<Status>("applied");
  const [asking, setAsking] = useState<"discard" | "delete" | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(initialError);
  const [earlier, setEarlier] = useState<Application[]>([]);

  useEffect(() => {
    dialogRef.current?.showModal();
    if (!isNew) return;
    formRef.current?.querySelector<HTMLInputElement>("[name=company]")?.focus();
  }, [isNew]);

  const scoring = detail !== null && isScoring(detail);
  const detailId = detail?.id;
  useEffect(() => {
    if (!scoring || !detailId) return;
    const id = setInterval(() => {
      void api
        .GET("/applications/{application_id}", {
          params: { path: { application_id: detailId } },
        })
        .then(({ data }) => data && onDetail(data));
    }, POLL_MS);
    return () => clearInterval(id);
  }, [scoring, detailId, onDetail]);

  async function save(): Promise<ApplicationDetail | null> {
    const form = formRef.current;
    if (!form || !form.reportValidity()) return null;
    const data = new FormData(form);
    const fields = readFields(data, kind);
    setPending(true);
    setError(null);
    const result = detail
      ? await api.PATCH("/applications/{application_id}", {
          params: { path: { application_id: detail.id } },
          body: fields,
        })
      : await api.POST("/applications", {
          body: {
            ...fields,
            kind,
            status,
            applied_on: status === "saved" ? null : fields.applied_on,
            status_on: text(data, "status_on"),
          },
        });
    setPending(false);
    if (!result.data) {
      setError(errorMessage(errorCode(result.error)));
      return null;
    }
    dirty.current = false;
    onChanged();
    return result.data;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (await save()) onClose();
  }

  async function score() {
    const saved = await save();
    if (!saved) return;
    const { data, error } = await api.POST(
      "/applications/{application_id}/score",
      { params: { path: { application_id: saved.id } } },
    );
    onChanged();
    if (detail) {
      if (data) onDetail(data);
      else setError(errorMessage(errorCode(error)));
      return;
    }
    // A new record continues as a saved one, so a second save cannot duplicate it.
    if (!data) onError(errorMessage(errorCode(error)));
    onOpen(saved.id);
  }

  async function remove() {
    if (!detail) return;
    await api.DELETE("/applications/{application_id}", {
      params: { path: { application_id: detail.id } },
    });
    onChanged();
    onClose();
  }

  function requestClose(event?: SyntheticEvent) {
    event?.preventDefault();
    if (dirty.current) setAsking("discard");
    else onClose();
  }

  async function checkCompany(company: string) {
    if (detail || !company.trim()) return setEarlier([]);
    const { data } = await api.POST("/applications/same-company", {
      body: { company },
    });
    setEarlier(data ?? []);
  }

  const field = (
    name: keyof ApplicationDetail,
    props: React.InputHTMLAttributes<HTMLInputElement> = {},
    label = t(`fields.${name}`),
  ) => (
    <label className="field">
      <span>{label}</span>
      <input
        name={name}
        className="input"
        defaultValue={String(detail?.[name] ?? "")}
        {...props}
      />
    </label>
  );
  const amount = { type: "number", min: 0, step: "any" } as const;
  const sources = [
    ...new Set(apps.filter((a) => a.kind === kind).map((a) => a.source)),
  ].filter((s) => s !== null);
  const versions = [...new Set(apps.map((a) => a.cv_version))].filter(
    (v) => v !== null,
  );
  const sent = detail ? detail.applied_on !== null : status !== "saved";

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="dialog-title"
      onCancel={requestClose}
    >
      <form
        ref={formRef}
        onSubmit={submit}
        onChange={() => {
          dirty.current = true;
        }}
      >
        <header className={styles.dialogHead}>
          <h2 id="dialog-title">
            {detail ? detail.company : t(`add.${kind}`)}
          </h2>
          <button
            type="button"
            className="button button-quiet button-small"
            onClick={() => requestClose()}
          >
            {t("closeDialog")}
          </button>
        </header>

        <div className={styles.dialogBody}>
          <div className={styles.grid}>
            {field(
              "company",
              {
                required: true,
                maxLength: 200,
                onBlur: (e) => void checkCompany(e.target.value),
              },
              t(`columns.${kind}.company`),
            )}
            {field(
              "title",
              { required: true, maxLength: 200 },
              t(`fields.title_${kind}`),
            )}
          </div>
          {earlier.length > 0 && (
            <p className={styles.warning} role="status">
              {t("duplicate", {
                title: earlier[0].title,
                status: formats.status(earlier[0].kind, earlier[0].status),
              })}
            </p>
          )}

          <div className={styles.grid}>
            {!detail && (
              <label className="field">
                <span>{t("columns.status")}</span>
                <select
                  className="input"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as Status)}
                >
                  {statusesOf(kind).map((s) => (
                    <option key={s} value={s}>
                      {formats.status(kind, s)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {sent &&
              field("applied_on", {
                type: "date",
                max: todayIso(),
                required: true,
                defaultValue: detail?.applied_on ?? todayIso(),
              })}
            {!detail && sent && status !== "applied" && (
              <label className="field">
                <span>
                  {t("statusOn", { status: formats.status(kind, status) })}
                </span>
                <input
                  name="status_on"
                  type="date"
                  className="input"
                  max={todayIso()}
                  defaultValue={todayIso()}
                />
              </label>
            )}
          </div>

          <fieldset className={styles.pay}>
            <legend>{t(`columns.${kind}.pay`)}</legend>
            {field("pay_min", { ...amount, placeholder: "?" })}
            {field("pay_max", { ...amount, placeholder: "?" })}
            <label className="field">
              <span>{t("fields.currency")}</span>
              <select
                name="currency"
                className="input"
                defaultValue={
                  detail?.currency ?? (kind === "job" ? "EUR" : "USD")
                }
              >
                {[...new Set([...CURRENCIES, detail?.currency ?? "EUR"])].map(
                  (c) => (
                    <option key={c}>{c}</option>
                  ),
                )}
              </select>
            </label>
            <label className="field">
              <span>{t("fields.pay_period")}</span>
              <select
                name="pay_period"
                className="input"
                defaultValue={
                  detail?.pay_period ?? (kind === "job" ? "month" : "hour")
                }
              >
                {PAY_PERIODS.map((p) => (
                  <option key={p} value={p}>
                    {t(`payPeriod.${p}`)}
                  </option>
                ))}
              </select>
            </label>
          </fieldset>

          <div className={styles.grid}>
            {field("source", {
              maxLength: 60,
              list: "sources",
              ...(detail || kind === "job" ? {} : { defaultValue: "Upwork" }),
            })}
            <datalist id="sources">
              {sources.map((s) => (
                <option key={s} value={s} />
              ))}
            </datalist>
            {kind === "job" ? (
              <>
                {field("location", { maxLength: 120 })}
                <label className="field">
                  <span>{t("fields.job_type")}</span>
                  <select
                    name="job_type"
                    className="input"
                    defaultValue={detail?.job_type ?? ""}
                  >
                    <option value="">?</option>
                    {JOB_TYPES.map((j) => (
                      <option key={j} value={j}>
                        {t(`jobType.${j}`)}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            ) : (
              <>
                {field("connects", { ...amount, step: 1, max: 1000 })}
                {field("competitors", { ...amount, step: 1, max: 10000 })}
                {field("client_rating", { ...amount, step: 0.1, max: 5 })}
                {field("earned", amount)}
              </>
            )}
            {field("cv_version", { maxLength: 60, list: "versions" })}
            <datalist id="versions">
              {versions.map((v) => (
                <option key={v} value={v} />
              ))}
            </datalist>
          </div>

          <div className={styles.grid}>
            {field("next_step", {
              maxLength: 200,
              placeholder: t("nextStepExample"),
            })}
            {field("next_step_on", { type: "date" })}
          </div>

          <div className={styles.grid}>
            {field("url", { type: "url", placeholder: "https://" })}
            {field("contact", { maxLength: 300 })}
          </div>
          {detail?.url && (
            <a href={detail.url} target="_blank" rel="noreferrer">
              {t(`openLink.${kind}`)}
            </a>
          )}

          <label className="field">
            <span>{t("fields.notes")}</span>
            <textarea
              name="notes"
              className="input"
              rows={3}
              maxLength={10000}
              defaultValue={detail?.notes ?? ""}
            />
          </label>

          <FitPanel
            kind={kind}
            detail={detail}
            pending={pending}
            onScore={() => void score()}
          />

          {detail && (
            <section>
              <h3>{t("history")}</h3>
              <ol className={styles.history}>
                {detail.events.map((e, i) => (
                  <li key={i}>
                    <span>{formats.day(e.happened_on)}</span>
                    {formats.status(kind, e.status)}
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>

        <footer className={styles.dialogFoot}>
          {error && (
            <p className="error-text" role="alert">
              {error}
            </p>
          )}
          {asking ? (
            <div role="alertdialog" aria-label={t(`ask.${asking}.question`)}>
              <strong>{t(`ask.${asking}.question`)}</strong>
              <button
                type="button"
                className="button button-danger"
                autoFocus
                onClick={() =>
                  asking === "delete" ? void remove() : onClose()
                }
              >
                {t(`ask.${asking}.yes`)}
              </button>
              <button
                type="button"
                className="button button-quiet"
                onClick={() => setAsking(null)}
              >
                {t(`ask.${asking}.no`)}
              </button>
            </div>
          ) : (
            <div>
              <button
                type="submit"
                className="button button-primary"
                disabled={pending}
              >
                {t("save")}
              </button>
              {detail && (
                <button
                  type="button"
                  className="button button-quiet"
                  onClick={() => setAsking("delete")}
                >
                  {t("delete")}
                </button>
              )}
            </div>
          )}
        </footer>
      </form>
    </dialog>
  );
}
