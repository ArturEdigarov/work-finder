"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import shared from "@/app/applications/applications.module.css";
import { AppHeader } from "@/components/AppHeader";
import switchStyles from "@/components/KindSwitch.module.css";
import { api, errorCode } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/useErrorMessage";

import { Panel } from "./Panel";
import { SearchForm } from "./SearchForm";
import {
  isScoring,
  isSearching,
  listOf,
  LISTS,
  type Action,
  type ListName,
  type Search,
  type Vacancy,
  type VacancyLists,
} from "./types";
import { VacancyCard } from "./VacancyCard";
import { VacancyPanel } from "./VacancyPanel";
import styles from "./vacancies.module.css";

const TOAST_MS = 8000;
const POLL_MS = 3000;
const PAGE = 20;

type Toast = { text: string; undo?: Vacancy };

export default function VacanciesPage() {
  const t = useTranslations("vacancies");
  const tc = useTranslations("common");
  const ta = useTranslations("applications");
  const format = useFormatter();
  const router = useRouter();
  const errorMessage = useErrorMessage();
  const [search, setSearch] = useState<Search | null>(null);
  const [lists, setLists] = useState<VacancyLists | null>(null);
  const [failed, setFailed] = useState(false);
  const [list, setList] = useState<ListName>("new");
  const [limit, setLimit] = useState(PAGE);
  // "search" (the criteria), a vacancy id, or nothing open.
  const [open, setOpen] = useState<string | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);

  const refresh = useCallback(async () => {
    const [state, found] = await Promise.all([
      api.GET("/vacancies/search"),
      api.GET("/vacancies"),
    ]);
    if (state.response.status === 401) {
      router.replace("/login");
      return;
    }
    setFailed(!state.data || !found.data);
    if (state.data) setSearch(state.data);
    if (found.data) setLists(found.data);
  }, [router]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch
    void refresh();
  }, [refresh]);

  const searching = search !== null && isSearching(search);
  const busy = searching || (lists?.new.some(isScoring) ?? false);
  useEffect(() => {
    if (!busy) return;
    const id = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(id);
  }, [busy, refresh]);

  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(null), TOAST_MS);
    return () => clearTimeout(id);
  }, [toast]);

  async function searchNow() {
    const { data, error } = await api.POST("/vacancies/search");
    if (data) setSearch(data);
    else setToast({ text: errorMessage(errorCode(error)) });
  }

  async function act(vacancy: Vacancy, action: Action) {
    const params = { path: { match_id: vacancy.id } };
    const { title } = vacancy;
    if (action === "skip" || action === "restore") {
      const { error } = await api.POST(
        action === "skip"
          ? "/vacancies/{match_id}/skip"
          : "/vacancies/{match_id}/restore",
        { params },
      );
      if (error) setToast({ text: errorMessage(errorCode(error)) });
      else if (action === "skip")
        setToast({ text: t("toastSkipped", { title }), undo: vacancy });
      else setToast(null);
    } else {
      const { error } = await api.POST("/vacancies/{match_id}/take", {
        params,
        body: { status: action },
      });
      const done = action === "applied" ? "toastApplied" : "toastSaved";
      setToast({
        text: error ? errorMessage(errorCode(error)) : t(done, { title }),
      });
    }
    setOpen(null);
    await refresh();
  }

  if (!search || !lists) {
    return (
      <div className={shared.page}>
        {failed ? (
          <>
            <p className="error-text" role="alert">
              {errorMessage("unknown_error")}
            </p>
            <button
              className="button button-quiet"
              onClick={() => void refresh()}
            >
              {ta("retry")}
            </button>
          </>
        ) : (
          <p className="hint">{tc("loading")}</p>
        )}
      </div>
    );
  }

  const shown = listOf(lists, list);

  return (
    <div className={shared.page}>
      <AppHeader />
      <div className={shared.heading}>
        <h1>{t("title")}</h1>
        {search.saved && (
          <div className={shared.headActions}>
            <button
              type="button"
              className="button button-quiet"
              onClick={() => setOpen("search")}
            >
              {t("setUp")}
            </button>
            <button
              type="button"
              className="button button-primary"
              disabled={searching}
              onClick={() => void searchNow()}
            >
              {searching ? t("searching") : t("searchNow")}
            </button>
          </div>
        )}
      </div>

      {!search.saved ? (
        <main className={`${shared.card} ${styles.setup}`}>
          <h2>{t("form.title")}</h2>
          <p className="hint">{t("form.intro")}</p>
          <SearchForm search={search} onSaved={setSearch} />
        </main>
      ) : (
        <main className={shared.main}>
          <div className={styles.bar}>
            <div
              className={switchStyles.switch}
              role="group"
              aria-label={t("listLabel")}
            >
              {LISTS.map((name) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={list === name}
                  onClick={() => {
                    setList(name);
                    setLimit(PAGE);
                  }}
                >
                  {t(`lists.${name}`)} {listOf(lists, name).length}
                </button>
              ))}
            </div>
            <p className="hint" role="status">
              {searching
                ? t("searchingHint")
                : search.succeeded_at &&
                  t("lastSearch", {
                    when: format.dateTime(new Date(search.succeeded_at), {
                      day: "numeric",
                      month: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    }),
                  })}
              {!search.enabled && ` ${t("paused")}`}
            </p>
          </div>
          {search.status === "failed" && (
            <p className={styles.problem} role="alert">
              {errorMessage(search.error ?? "search_failed")}
            </p>
          )}
          {shown.length > 0 ? (
            <ul className={styles.list}>
              {shown.slice(0, limit).map((vacancy) => (
                <VacancyCard
                  key={vacancy.id}
                  vacancy={vacancy}
                  onOpen={() => setOpen(vacancy.id)}
                  onAction={(action) => void act(vacancy, action)}
                />
              ))}
            </ul>
          ) : (
            !searching && <p className={shared.card}>{t(`empty.${list}`)}</p>
          )}
          {shown.length > limit && (
            <button
              type="button"
              className="button button-quiet"
              onClick={() => setLimit(limit + PAGE)}
            >
              {t("more", { count: shown.length - limit })}
            </button>
          )}
        </main>
      )}

      {open === "search" && (
        <Panel title={t("form.title")} onClose={() => setOpen(null)}>
          <SearchForm
            search={search}
            onSaved={(saved) => {
              setSearch(saved);
              setOpen(null);
            }}
          />
        </Panel>
      )}
      {open && open !== "search" && (
        <VacancyPanel
          key={open}
          id={open}
          onAction={(vacancy, action) => void act(vacancy, action)}
          onChanged={() => void refresh()}
          onClose={() => setOpen(null)}
        />
      )}

      <div role="status" className={shared.toastArea}>
        {toast && (
          <div className={shared.toast}>
            <span>{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                onClick={() => {
                  if (toast.undo) void act(toast.undo, "restore");
                }}
              >
                {ta("undo")}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
