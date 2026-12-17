import { useMoveCandidate } from "../hooks/useCandidate.js";
import { STAGES } from "../lib/stages.js";
import { useToast } from "./Toast.jsx";
import { Select } from "./ui.jsx";

/** Dropdown that moves a candidate to another stage as soon as one is picked. */
export default function StageSelect({ candidate }) {
  const toast = useToast();
  const move = useMoveCandidate(candidate);

  function change(event) {
    move.mutate({ stage: event.target.value }, {
      onSuccess: (updated) => toast(`${updated.name} moved to ${updated.stage}`),
      onError: (e) => toast(e.message, true),
    });
  }

  return (
    <Select
      aria-label={`Stage for ${candidate.name}`}
      value={move.isPending ? move.variables.stage : candidate.stage}
      onChange={change}
      disabled={move.isPending}
      className="h-8 text-[12.5px]"
    >
      {STAGES.map((stage) => <option key={stage}>{stage}</option>)}
    </Select>
  );
}
