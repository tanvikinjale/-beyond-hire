import { Pill } from "./ui.jsx";

/** The result of the fairness agent's check, or nothing if this candidate wasn't checked. */
export default function FairnessBadge({ check, onlyGaps = false }) {
  if (!check || (onlyGaps && (!check.flagged || check.reviewed_by))) return null;
  const scores = `AI score ${check.blind_score} without name, contact details, gender words and college, ${check.score} with them`;
  const [kind, label] = !check.flagged
    ? ["green", "Fairness check passed"]
    : check.reviewed_by
      ? ["default", "Fairness gap reviewed"]
      : ["amber", `Fairness check: ${Math.abs(check.score - check.blind_score)}-point gap`];
  return <Pill kind={kind} title={scores} className="whitespace-nowrap">{label}</Pill>;
}
