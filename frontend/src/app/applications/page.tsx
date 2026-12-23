"use client";

import { useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { AppHeader } from "@/components/AppHeader";
import { Figures } from "@/components/Figures";
import { Funnel } from "@/components/Funnel";
import { IntroGate } from "@/components/intro/IntroGate";
import { KindSwitch } from "@/components/KindSwitch";
import { api, errorCode } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/useErrorMessage";
import { useFormats } from "@/lib/useFormats";
import { currentKind, useKind } from "@/lib/useKind";

import { ApplicationDialog } from "./ApplicationDialog";
import { ApplicationsTable } from "./ApplicationsTable";
import { TodayList } from "./TodayList";
import styles from "./applications.module.css";
import {
  isScoring,
  type Application,
  type ApplicationDetail,
  type Stats,
  type Status,
} from "./types";

const TOAST_MS = 8000;
const POLL_MS = 3000;

type Toast = { text: string; undo?: Application };
type Result = { data?: ApplicationDetail; error?: unknown };

export default function ApplicationsPage() {
  const t = useTranslations("applications");
  const tc = useTranslations("common");
  const router = useRouter();
  const errorMessage = useErrorMessage();
  const formats = useFormats();
  const [kind, setKind] = useKind();
  const [apps, setApps] = useState<Application[] | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [failed, setFailed] = useState(false);
  // "new", an application id, or nothing open.
  const [open, setOpen] = useState<string | null>(null);
  // Carried over when a new record is reopened as a saved one.
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);

  const refresh = useCallback(async () => {
    const [list, numbers] = await Promise.all([
      api.GET("/applications"),
      api.GET("/applications/stats", { params: { query: { kind } } }),
    ]);
    if (list.response.status === 401) {
      router.replace("/login");
      return;
    }
    setFailed(!list.data || !numbers.data);
    if (list.data) setApps(list.data);
    // A slow answer for the other list must not replace the current one.
    if (numbers.data?.kind === currentKind()) setStats(numbers.data);
  }, [kind, router]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch
    void refresh();
  }, [refresh]);

  // Claude scores in the background: poll until every queued score is there.
  const scoring = apps?.some(isScoring) ?? false;
  useEffect(() => {
    if (!scoring) return;
    const id = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(id);
  }, [scoring, refresh]);

  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(null), TOAST_MS);
    return () => clearTimeout(id);
  }, [toast]);

  async function run(
    request: Promise<Result>,
    done?: (d: Application) => Toast,
  ) {
    const { data, error } = await request;
    if (data) setToast(done ? done(data) : null);
    else setToast({ text: errorMessage(errorCode(error)) });
    await refresh();
  }

  const path = (app: Application) => ({
    params: { path: { application_id: app.id } },
  });

  const changeStatus = (app: Application, status: Status) =>
    run(
      api.POST("/applications/{application_id}/status", {
        ...path(app),
        body: { status },
      }),
      (data) => ({
        text: t("statusChanged", {
          company: data.company,
          status: formats.status(data.kind, data.status),
        }),
        undo: data,
      }),
    );

  if (failed && !apps) {
    return (
      <div className={styles.page}>
        <p className="error-text" role="alert">
          {errorMessage("unknown_error")}
        </p>
        <button className="button button-quiet" onClick={() => void refresh()}>
          {t("retry")}
        </button>
      </div>
    );
  }
  if (!apps || !stats) {
    return (
      <div className={styles.page}>
        <p className="hint">{tc("loading")}</p>
      </div>
    );
  }

  const shown = apps.filter((a) => a.kind === kind);

  return (
    <div className={styles.page}>
      <AppHeader />
      <div className={styles.heading}>
        <h1>{t("title")}</h1>
        <KindSwitch kind={kind} onChange={setKind} />
        <div className={styles.headActions}>
          <a
            className="button button-quiet"
            href="/api/applications/export.xlsx"
            download
            data-tip="export"
          >
            {t("export")}
          </a>
          <button
            type="button"
            className="button button-primary"
            data-tip="add"
            onClick={() => setOpen("new")}
          >
            {t(`add.${kind}`)}
          </button>
        </div>
      </div>

      <main className={styles.main}>
        {shown.length === 0 ? (
          <section className={`${styles.card} ${styles.empty}`}>
            <h2>{t(`empty.${kind}.title`)}</h2>
            <p>{t(`empty.${kind}.text`)}</p>
            <button
              type="button"
              className="button button-primary"
              onClick={() => setOpen("new")}
            >
              {t(`empty.${kind}.action`)}
            </button>
          </section>
        ) : (
          <>
            <TodayList
              key={kind}
              apps={shown}
              stats={stats}
              onOpen={(app) => setOpen(app.id)}
              onFollowedUp={(app) =>
                void run(
                  api.POST(
                    "/applications/{application_id}/followed-up",
                    path(app),
                  ),
                )
              }
              onStepDone={(app) =>
                void run(
                  api.PATCH("/applications/{application_id}", {
                    ...path(app),
                    body: { next_step: null, next_step_on: null },
                  }),
                )
              }
              onClose={(app) => void changeStatus(app, "withdrawn")}
            />
            <div className={styles.overview}>
              <section className={styles.card} aria-labelledby="funnel-title">
                <h2 id="funnel-title">{t("funnel")}</h2>
                <Funnel stats={stats} />
              </section>
              <section className={styles.card} aria-labelledby="figures-title">
                <h2 id="figures-title">{t("figures")}</h2>
                <Figures stats={stats} />
              </section>
            </div>
            <ApplicationsTable
              key={`table-${kind}`}
              apps={shown}
              kind={kind}
              onOpen={(app) => setOpen(app.id)}
              onStatus={(app, status) => void changeStatus(app, status)}
            />
          </>
        )}
      </main>

      {open && (
        <ApplicationDialog
          key={open}
          id={open === "new" ? null : open}
          kind={kind}
          apps={apps}
          onChanged={() => void refresh()}
          onOpen={setOpen}
          initialError={dialogError}
          onError={setDialogError}
          onClose={() => {
            setOpen(null);
            setDialogError(null);
          }}
        />
      )}

      <div role="status" className={styles.toastArea}>
        {toast && (
          <div className={styles.toast}>
            <span>{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                onClick={() => {
                  const app = toast.undo;
                  if (app)
                    void run(
                      api.POST(
                        "/applications/{application_id}/undo",
                        path(app),
                      ),
                    );
                }}
              >
                {t("undo")}
              </button>
            )}
          </div>
        )}
      </div>

      <Suspense>
        <IntroGate />
      </Suspense>
    </div>
  );
}
