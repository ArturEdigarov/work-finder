import type { components } from "@/lib/api/schema";

export type Application = components["schemas"]["ApplicationOut"];
export type ApplicationDetail = components["schemas"]["ApplicationDetailOut"];
export type ApplicationInput = components["schemas"]["ApplicationIn"];
export type Stats = components["schemas"]["ApplicationStatsOut"];
export type Group = components["schemas"]["GroupOut"];
export type Kind = Application["kind"];
export type Status = Application["status"];

/** Order of the funnel per kind; must match PIPELINE in backend/app/domain/applications.py. */
export const PIPELINE: Record<Kind, Status[]> = {
  job: ["applied", "replied", "interview", "offer", "accepted"],
  freelance: ["applied", "viewed", "replied", "interview", "accepted"],
};

export function statusesOf(kind: Kind): Status[] {
  return ["saved", ...PIPELINE[kind], "rejected", "withdrawn"];
}

export const JOB_TYPES = [
  "full_time",
  "part_time",
  "student",
  "minijob",
  "internship",
  "freelance",
] as const;
export const PAY_PERIODS = ["month", "hour", "year", "project"] as const;
export const CURRENCIES = ["EUR", "USD", "GBP", "CHF", "PLN", "UAH"] as const;

export function isScoring(app: Application): boolean {
  return app.fit_status === "queued" || app.fit_status === "scoring";
}
