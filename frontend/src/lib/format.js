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

/** "17 Dec 2026, 03:45 pm" */
export const formatDateTime = (iso) =>
  new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

/** "Asha Rao" -> "AR" */
export const initials = (name) =>
  (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0].toUpperCase()).join("");

/** 42 -> "42s", 95 -> "1m 35s" */
export const formatDuration = (seconds) => {
  const s = Math.round(seconds);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
};
