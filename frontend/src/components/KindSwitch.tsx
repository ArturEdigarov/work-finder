"use client";

import { useTranslations } from "next-intl";

import type { Kind } from "@/app/applications/types";

import styles from "./KindSwitch.module.css";

const KINDS: Kind[] = ["job", "freelance"];

export function KindSwitch({
  kind,
  onChange,
}: {
  kind: Kind;
  onChange: (kind: Kind) => void;
}) {
  const t = useTranslations("applications");
  return (
    <div className={styles.switch} role="group" aria-label={t("kindLabel")}>
      {KINDS.map((k) => (
        <button
          key={k}
          type="button"
          aria-pressed={kind === k}
          onClick={() => onChange(k)}
        >
          {t(`kind.${k}`)}
        </button>
      ))}
    </div>
  );
}
