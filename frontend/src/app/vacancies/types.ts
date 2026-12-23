import type { components } from "@/lib/api/schema";

export type Vacancy = components["schemas"]["VacancyOut"];
export type VacancyDetail = components["schemas"]["VacancyDetailOut"];
export type VacancyLists = components["schemas"]["VacancyListsOut"];
export type Search = components["schemas"]["SearchOut"];
export type SearchInput = components["schemas"]["SearchIn"];

export const LISTS = ["new", "scored", "skipped", "filtered"] as const;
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

/** "scored" is the part of "new" that already has a percentage, best first. */
export function listOf(lists: VacancyLists, name: ListName): Vacancy[] {
  if (name !== "scored") return lists[name];
  return lists.new
    .filter((v) => v.fit_pct !== null)
    .sort((a, b) => (b.fit_pct ?? 0) - (a.fit_pct ?? 0));
}
