import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api.js";

// Every key starts with "openings", so refreshing ["openings"] also refreshes each opening's dashboard and candidates.
const ALL = ["openings"];
export const candidatesKey = (id) => ["openings", id, "candidates"];

/** Every opening with its candidate counts. Shared by the sidebar and the Openings page. */
export const useOpenings = () => useQuery({ queryKey: ALL, queryFn: () => api("/api/openings") });

/** One opening ("opening") with its totals, pipeline, top candidates and ranking runs. */
export const useDashboard = (id) =>
  useQuery({ queryKey: ["openings", id, "dashboard"], queryFn: () => api(`/api/openings/${id}/dashboard`) });

export const useCandidates = (id) =>
  useQuery({ queryKey: candidatesKey(id), queryFn: () => api(`/api/openings/${id}/candidates`) });

export function useCreateOpening() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (opening) => api("/api/openings", { method: "POST", json: opening }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ALL }),
  });
}

/** Change some fields: mutateAsync({ status: "Closed" }). Finishes once the page has the new data. */
export function useUpdateOpening(id) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes) => api(`/api/openings/${id}`, { method: "PATCH", json: changes }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ALL }),
  });
}

export function useDeleteOpening(id) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/api/openings/${id}`, { method: "DELETE" }),
    // "exact": only the list. The deleted opening itself can't be loaded again.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ALL, exact: true }),
  });
}

const reasonsKey = (id) => ["openings", id, "reasons"];

/** Why HR decided against the AI for this opening: { reasons: [...], used: how many the AI sees }. HR only. */
export const useReasons = (id, enabled) =>
  useQuery({ queryKey: reasonsKey(id), queryFn: () => api(`/api/openings/${id}/reasons`), enabled });

export function useDeleteReason(id) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (reasonId) => api(`/api/reasons/${reasonId}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: reasonsKey(id) }),
  });
}
