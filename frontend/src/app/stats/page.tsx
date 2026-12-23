"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import cards from "@/app/applications/applications.module.css";
import type { Group, Stats } from "@/app/applications/types";
import { AppHeader } from "@/components/AppHeader";
import { Figures } from "@/components/Figures";
import { Funnel } from "@/components/Funnel";
import { KindSwitch } from "@/components/KindSwitch";
import { api } from "@/lib/api/client";
import { useErrorMessage } from "@/lib/useErrorMessage";
import { useFormats } from "@/lib/useFormats";
import { currentKind, useKind } from "@/lib/useKind";

import styles from "./stats.module.css";

export default function StatsPage() {
  const t = useTranslations("stats");
  const ta = useTranslations("applications");
  const tc = useTranslations("common");
  const errorMessage = useErrorMessage();
  const router = useRouter();
  const formats = useFormats();
  const format = useFormatter();
  const [kind, setKind] = useKind();
  const [stats, setStats] = useState<Stats | null>(null);
  const [failed, setFailed] = useState(false);

  const refresh = useCallback(async () => {
    const { data, response } = await api.GET("/applications/stats", {
      params: { query: { kind } },
    });
    if (response.status === 401) router.replace("/login");
    else if (!data) setFailed(true);
    // A slow answer for the other list must not replace the current one.
    else if (data.kind === currentKind()) setStats(data);
  }, [kind, router]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch
    void refresh();
  }, [refresh]);

  if (!stats) {
    return (
      <div className={cards.page}>
        <p className="hint">
          {failed ? errorMessage("unknown_error") : tc("loading")}
        </p>
      </div>
    );
  }

  return (
    <div className={cards.page}>
      <AppHeader />
      <div className={cards.heading}>
        <h1>{t("title")}</h1>
        <KindSwitch kind={kind} onChange={setKind} />
      </div>

      <main className={cards.main}>
        {!stats.enough_data && (
          <p className={styles.note}>
            {t("smallSample", { count: stats.applied })}
          </p>
        )}
        <div className={cards.overview}>
          <section className={cards.card} aria-labelledby="funnel-title">
            <h2 id="funnel-title">{ta("funnel")}</h2>
            <Funnel stats={stats} />
          </section>
          <section className={cards.card} aria-labelledby="figures-title">
            <h2 id="figures-title">{ta("figures")}</h2>
            <Figures stats={stats} />
          </section>
        </div>

        <div className={cards.overview}>
          <Weeks stats={stats} onGoalSaved={() => void refresh()} />
          <section className={cards.card} aria-labelledby="pay-title">
            <h2 id="pay-title">{t(`payTitle.${kind}`)}</h2>
            {stats.pay.length === 0 ? (
              <p className="hint">{t("noPay")}</p>
            ) : (
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th scope="col">{t("payBasis")}</th>
                    <th scope="col">{t("average")}</th>
                    <th scope="col">{t("median")}</th>
                    <th scope="col">{t("count")}</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.pay.map((p) => (
                    <tr key={`${p.currency}-${p.basis}`}>
                      <th scope="row">
                        {p.currency}, {ta(`payPeriod.${p.basis}`)}
                      </th>
                      <td>{formats.money(p.average, p.currency)}</td>
                      <td>{formats.money(p.median, p.currency)}</td>
                      <td>{format.number(p.count)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="hint">{t("payHint")}</p>
          </section>
        </div>

        <GroupTable title={t("bySource")} groups={stats.by_source} />
        {kind === "job" && (
          <GroupTable
            title={t("byJobType")}
            groups={stats.by_job_type.map((g) => ({
              ...g,
              name: g.name && ta(`jobType.${g.name as "full_time"}`),
            }))}
          />
        )}
        <GroupTable title={t("byCv")} groups={stats.by_cv_version} />
      </main>
    </div>
  );
}

function Weeks({
  stats,
  onGoalSaved,
}: {
  stats: Stats;
  onGoalSaved: () => void;
}) {
  const t = useTranslations("stats");
  const ta = useTranslations("applications");
  const formats = useFormats();
  const top = Math.max(...stats.weeks.map((w) => w.count), 1);

  async function saveGoal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const goal = Number(new FormData(event.currentTarget).get("goal"));
    await api.PUT("/applications/goal", { body: { weekly_goal: goal } });
    onGoalSaved();
  }

  return (
    <section className={cards.card} aria-labelledby="weeks-title">
      <h2 id="weeks-title">{t("weeks")}</h2>
      <ol className={styles.weeks}>
        {stats.weeks.map((week) => (
          <li
            key={week.start}
            title={t("weekOf", {
              date: formats.day(week.start),
              count: week.count,
            })}
          >
            <span className={styles.weekCount}>{week.count}</span>
            <span
              className={styles.weekBar}
              style={{ height: `${(100 * week.count) / top}px` }}
            />
            <span className={styles.weekDate}>{formats.day(week.start)}</span>
          </li>
        ))}
      </ol>
      <form className={styles.goal} onSubmit={saveGoal}>
        <label htmlFor="goal">{t("goalLabel")}</label>
        <input
          id="goal"
          name="goal"
          type="number"
          className="input"
          min={1}
          max={100}
          required
          key={stats.weekly_goal}
          defaultValue={stats.weekly_goal}
        />
        <button type="submit" className="button button-quiet button-small">
          {ta("save")}
        </button>
        <span className="hint">
          {ta("goal", {
            sent: stats.sent_this_week,
            goal: stats.weekly_goal,
          })}
        </span>
      </form>
    </section>
  );
}

function GroupTable({ title, groups }: { title: string; groups: Group[] }) {
  const t = useTranslations("stats");
  if (!groups.some((g) => g.name !== null)) return null;
  const share = (part: number, whole: number) =>
    `${part} (${Math.round((100 * part) / whole)}%)`;
  return (
    <section className={cards.card}>
      <h2>{title}</h2>
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">{t("group")}</th>
            <th scope="col">{t("sent")}</th>
            <th scope="col">{t("answered")}</th>
            <th scope="col">{t("interviews")}</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.name ?? ""}>
              <th scope="row">{g.name ?? t("notSet")}</th>
              <td>{g.applied}</td>
              <td>{share(g.replied, g.applied)}</td>
              <td>{share(g.interviews, g.applied)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
