"use client";

import { useTranslations } from "next-intl";

import { useFormats } from "@/lib/useFormats";

import styles from "./applications.module.css";
import { statusesOf, type Application, type Status } from "./types";

/** A native select styled as a pill: one click, keyboard and phone friendly. */
export function StatusSelect({
  app,
  onChange,
}: {
  app: Application;
  onChange: (status: Status) => void;
}) {
  const t = useTranslations("applications");
  const formats = useFormats();
  return (
    <select
      className={styles.status}
      data-status={app.status}
      data-tip="status"
      aria-label={t("statusOf", { company: app.company })}
      value={app.status}
      onChange={(e) => onChange(e.target.value as Status)}
    >
      {statusesOf(app.kind).map((s) => (
        <option key={s} value={s}>
          {formats.status(app.kind, s)}
        </option>
      ))}
    </select>
  );
}
