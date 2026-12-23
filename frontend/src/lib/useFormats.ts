import { useFormatter, useTranslations } from "next-intl";
import { useMemo } from "react";

import type { Application, Kind, Status } from "@/app/applications/types";

/** Today in the user's time zone as YYYY-MM-DD (the format of date inputs and the API). */
export function todayIso(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

type Pay = Pick<Application, "pay_min" | "pay_max" | "currency" | "pay_period">;

export function useFormats() {
  const format = useFormatter();
  const t = useTranslations("applications");

  return useMemo(() => {
    /** Calendar dates have no time zone: format them in UTC so the day never shifts. */
    const day = (iso: string) =>
      format.dateTime(new Date(`${iso}T12:00:00Z`), {
        day: "numeric",
        month: "short",
        timeZone: "UTC",
      });

    const money = (value: number, currency: string) =>
      format.number(value, {
        style: "currency",
        currency,
        maximumFractionDigits: Number.isInteger(value) ? 0 : 2,
      });

    /** "3.200–3.600 €", "17 €/h"; an unknown salary is an honest "?". */
    const pay = (app: Pay) => {
      const bounds = [app.pay_min, app.pay_max].filter((p) => p !== null);
      if (bounds.length === 0) return "?";
      const [low, high] = [Math.min(...bounds), Math.max(...bounds)];
      const amount =
        low === high
          ? money(low, app.currency)
          : `${format.number(low)}–${money(high, app.currency)}`;
      return app.pay_period === "month"
        ? amount
        : `${amount} ${t(`payShort.${app.pay_period}`)}`;
    };

    const status = (kind: Kind, value: Status) => t(`status.${kind}.${value}`);

    return { day, money, pay, status };
  }, [format, t]);
}
