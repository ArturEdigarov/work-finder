import type { components } from "@/lib/api/schema";

export type Vacancy = components["schemas"]["VacancyOut"];
export type VacancyDetail = components["schemas"]["VacancyDetailOut"];
export type VacancyLists = components["schemas"]["VacancyListsOut"];
export type Search = components["schemas"]["SearchOut"];
export type SearchInput = components["schemas"]["SearchIn"];

export const LISTS = ["new", "skipped", "filtered"] as const;
export type ListName = (typeof LISTS)[number];

export const JOB_TYPES = [
  "full_time",
  "part_time",
  "student",
  "minijob",
  "internship",
  "apprenticeship",
  "freelance",
] as const;

/** Everything a card or the panel can do with a vacancy. */
export type Action = "applied" | "saved" | "skip" | "restore";

export function isSearching(search: Search): boolean {
  return search.status === "queued" || search.status === "running";
}

export function isScoring(vacancy: Vacancy): boolean {
  return vacancy.fit_status === "queued" || vacancy.fit_status === "scoring";
}
