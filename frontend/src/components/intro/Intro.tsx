"use client";

import { useTranslations } from "next-intl";
import dynamic from "next/dynamic";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

import { drawSheet, loadDisplayFont, STEPS, type SheetTexts } from "./sheets";
import styles from "./intro.module.css";

// three.js is large: it loads only when the introduction is really shown.
const Scene = dynamic(() => import("./Scene"), { ssr: false });

const STAGES = [
  "applied",
  "replied",
  "interview",
  "offer",
  "accepted",
] as const;

function supports3d(): boolean {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return false;
  }
  try {
    return document.createElement("canvas").getContext("webgl2") !== null;
  } catch {
    return false;
  }
}

export function Intro({ onClose }: { onClose: () => void }) {
  const t = useTranslations("intro");
  const ta = useTranslations("applications");
  const dialogRef = useRef<HTMLDialogElement>(null);
  const nextRef = useRef<HTMLButtonElement>(null);
  const [step, setStep] = useState(0);
  const [use3d] = useState(supports3d);
  const [sheets, setSheets] = useState<HTMLCanvasElement[] | null>(null);
  const last = step === STEPS.length - 1;

  const texts = useMemo<SheetTexts>(
    () => ({
      headings: {
        profile: "Lebenslauf",
        applied: "Hafenküche GmbH",
        status: t("sheetStatus"),
        stats: ta("funnel"),
      },
      statuses: STAGES.map((s) => ta(`status.job.${s}`)),
    }),
    [t, ta],
  );

  useEffect(() => {
    dialogRef.current?.showModal();
    nextRef.current?.focus();
  }, []);

  useEffect(() => {
    let active = true;
    const sample =
      Object.values(texts.headings).join("") + texts.statuses.join("");
    void loadDisplayFont(sample).then((family) => {
      if (!active) return;
      setSheets(STEPS.map((s) => drawSheet(s, texts, family, !use3d)));
    });
    return () => {
      active = false;
    };
  }, [texts, use3d]);

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "ArrowRight" && !last) setStep(step + 1);
    if (event.key === "ArrowLeft" && step > 0) setStep(step - 1);
  }

  return (
    <dialog
      ref={dialogRef}
      className={styles.intro}
      aria-labelledby="intro-title"
      onKeyDown={onKeyDown}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className={styles.stage}>
        {sheets && use3d && <Scene sheets={sheets} step={step} />}
        {sheets && !use3d && <Picture canvas={sheets[step]} />}
      </div>
      <div className={styles.text}>
        <div aria-live="polite">
          <h2 id="intro-title">{t(`${STEPS[step]}.title`)}</h2>
          <p>{t(`${STEPS[step]}.text`)}</p>
        </div>
        <ol className={styles.dots}>
          {STEPS.map((name, i) => (
            <li key={name}>
              <button
                type="button"
                aria-label={t("goTo", { step: i + 1, total: STEPS.length })}
                aria-current={i === step ? "step" : undefined}
                onClick={() => setStep(i)}
              />
            </li>
          ))}
        </ol>
        <div className={styles.actions}>
          <button
            ref={nextRef}
            type="button"
            className="button button-primary"
            onClick={() => (last ? onClose() : setStep(step + 1))}
          >
            {last ? t("start") : t("next")}
          </button>
          {step > 0 && (
            <button
              type="button"
              className="button button-quiet"
              onClick={() => setStep(step - 1)}
            >
              {t("back")}
            </button>
          )}
          {!last && (
            <button type="button" className={styles.skip} onClick={onClose}>
              {t("skip")}
            </button>
          )}
        </div>
      </div>
    </dialog>
  );
}

function Picture({ canvas }: { canvas: HTMLCanvasElement }) {
  const url = useMemo(() => canvas.toDataURL(), [canvas]);
  // A generated data URL: next/image has nothing to optimize.
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={url} alt="" className={styles.picture} />;
}
