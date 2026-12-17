import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api.js";
import { useAuth } from "./useAuth.jsx";

/** What the agents suggest: { pending: [...], recent: [...] }. HR only, so nothing is loaded for interviewers. */
export function useInbox() {
  const { isHR } = useAuth();
  // Agents add suggestions by themselves, so look for new ones every 15 seconds
  return useQuery({ queryKey: ["inbox"], queryFn: () => api("/api/inbox"), enabled: isHR, refetchInterval: 15_000 });
}

/** mutate({ id, decision: "approve", payload }) or mutate({ id, decision: "reject", reason }). Leave out payload to approve as suggested. */
export function useDecide() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision, ...body }) => api(`/api/inbox/${id}/${decision}`, { method: "POST", json: body }),
    // Also after an error: it may mean someone else has already decided
    onSettled: () =>
      Promise.all(["inbox", "openings", "candidate"].map((name) => queryClient.invalidateQueries({ queryKey: [name] }))),
  });
}
