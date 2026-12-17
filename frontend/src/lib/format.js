/** plural(1, "role") -> "1 role", plural(2, "role") -> "2 roles" */
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** "today", "1 day ago", "5 days ago" */
export function ago(iso) {
  const days = Math.floor((Date.now() - new Date(iso)) / 86_400_000);
  return days <= 0 ? "today" : `${plural(days, "day")} ago`;
}

/** "17 Dec 2026" */
export const formatDate = (iso) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "";
