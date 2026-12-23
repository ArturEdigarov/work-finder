"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import styles from "./applications.module.css";
import type { Application, Stats } from "./types";

const ORDER = ["decide", "prepare", "answer", "step", "follow_up", "stale"];
const VISIBLE = 4;

type Props = {
  apps: Application[];
  stats: Stats;
  onOpen: (app: Application) => void;
  onFollowedUp: (app: Application) => void;
  onStepDone: (app: Application) => void;
  onClose: (app: Application) => void;
};

export function TodayList({
  apps,
  stats,
  onOpen,
  onFollowedUp,
  onStepDone,
  onClose,
}: Props) {
  const t = useTranslations("applications");
  const [expanded, setExpanded] = useState(false);

  const todos = apps
    .flatMap((app) => (app.todo ? [{ app, todo: app.todo }] : []))
    .sort((a, b) => ORDER.indexOf(a.todo.kind) - ORDER.indexOf(b.todo.kind));
  const shown = expanded ? todos : todos.slice(0, VISIBLE);
  const { sent_this_week: sent, weekly_goal: goal } = stats;

  const quickAction = {
    follow_up: { label: t("todo.followedUp"), run: onFollowedUp },
    step: { label: t("todo.done"), run: onStepDone },
    stale: { label: t("todo.close"), run: onClose },
  };

  return (
    <section
      className={`${styles.card} ${styles.today}`}
      aria-labelledby="today-title"
      data-tip="today"
    >
      <div className={styles.todayHead}>
        <h2 id="today-title">{t("todo.title")}</h2>
        <div className={styles.goal}>
          <span>{t("goal", { sent, goal })}</span>
          <progress value={Math.min(sent, goal)} max={goal} aria-hidden />
        </div>
      </div>
      {todos.length === 0 ? (
        <p className="hint">{t("todo.none")}</p>
      ) : (
        <ul className={styles.todos}>
          {shown.map(({ app, todo }) => {
            const quick =
              todo.kind in quickAction
                ? quickAction[todo.kind as keyof typeof quickAction]
                : null;
            return (
              <li key={app.id}>
                <button
                  type="button"
                  className={styles.todoText}
                  onClick={() => onOpen(app)}
                >
                  <strong>
                    {todo.kind === "step" && app.next_step
                      ? app.next_step
                      : t(`todo.${todo.kind}`, { days: todo.days ?? 0 })}
                  </strong>
                  <span>
                    {app.company}, {app.title}
                  </span>
                </button>
                {quick && (
                  <button
                    type="button"
                    className="button button-quiet button-small"
                    onClick={() => quick.run(app)}
                  >
                    {quick.label}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {todos.length > VISIBLE && (
        <button
          type="button"
          className={styles.linkButton}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded
            ? t("todo.less")
            : t("todo.more", { count: todos.length - VISIBLE })}
        </button>
      )}
    </section>
  );
}
