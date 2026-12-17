import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api.js";

/** Every opening with its candidate counts. Shared by the sidebar and the Openings page. */
export const useOpenings = () => useQuery({ queryKey: ["openings"], queryFn: () => api("/api/openings") });

/** Create an opening, then refresh every list that shows openings. */
export function useCreateOpening() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (opening) => api("/api/openings", { method: "POST", json: opening }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["openings"] }),
  });
}
