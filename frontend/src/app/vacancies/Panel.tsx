"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, type ReactNode } from "react";

import shared from "@/app/applications/applications.module.css";

import styles from "./vacancies.module.css";

/** Side panel; mounted means open. */
export function Panel({
  title,
  footer,
  onClose,
  children,
}: {
  title: string;
  footer?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  const t = useTranslations("applications");
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => ref.current?.showModal(), []);

  return (
    <dialog
      ref={ref}
      className={shared.dialog}
      aria-labelledby="panel-title"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className={styles.panel}>
        <header className={shared.dialogHead}>
          <h2 id="panel-title">{title}</h2>
          <button
            type="button"
            className="button button-quiet button-small"
            onClick={onClose}
          >
            {t("closeDialog")}
          </button>
        </header>
        <div className={shared.dialogBody}>{children}</div>
        {footer && <footer className={shared.dialogFoot}>{footer}</footer>}
      </div>
    </dialog>
  );
}
