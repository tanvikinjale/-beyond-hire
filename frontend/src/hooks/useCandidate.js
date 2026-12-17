import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api.js";
import { candidatesKey } from "./useOpenings.js";

const key = (id) => ["candidate", id];

/** One candidate with their opening, history ("events"), comments, and the previous/next candidate. */
export const useCandidate = (id) =>
  useQuery({
    queryKey: key(id),
    queryFn: () => api(`/api/candidates/${id}`),
    // While an agent is writing something in the background, look every 3 seconds whether it's ready
    refetchInterval: ({ state }) => (state.data?.interview_kit_pending || state.data?.outreach.writing ? 3000 : false),
  });

/** Move a candidate: mutate({ stage: "Interview", note: "optional reason" }). */
export function useMoveCandidate(candidate) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (change) => api(`/api/candidates/${candidate.id}`, { method: "PATCH", json: change }),
    onSuccess: (updated) => {
      queryClient.setQueryData(candidatesKey(candidate.opening_id), (list) =>
        list?.map((c) => (c.id === updated.id ? updated : c)),
      );
      // The history and the counts changed too. Returning this waits until the page has the new data.
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: key(candidate.id) }),
        queryClient.invalidateQueries({ queryKey: ["openings"] }),
        queryClient.invalidateQueries({ queryKey: ["inbox"] }), // a move can make an agent suggest something
      ]);
    },
  });
}

/** Ask the interview kit agent for new questions. */
export function useCreateKit(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/api/candidates/${candidateId}/interview-kit`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key(candidateId) }),
  });
}

/** Ask the debrief agent to sum up the comments. */
export function useCreateDebrief(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/api/candidates/${candidateId}/debrief`, { method: "POST" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key(candidateId) }),
  });
}

/** Ask the scheduler agent to put three possible interview times in the inbox. */
export function useSuggestTimes(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/api/candidates/${candidateId}/interview-times`, { method: "POST" }),
    // Also after an error: it may mean someone else has just done it
    onSettled: () => Promise.all([key(candidateId), ["inbox"]].map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
}

/** Ask the outreach agent for a draft email. It goes to the inbox. */
export function useDraftEmail(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api(`/api/candidates/${candidateId}/email-draft`, { method: "POST" }),
    onSettled: () => Promise.all([key(candidateId), ["inbox"]].map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
}

export function useCancelInterview(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (interviewId) => api(`/api/interviews/${interviewId}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key(candidateId) }),
  });
}

export function useAddComment(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body) => api(`/api/candidates/${candidateId}/comments`, { method: "POST", json: { body } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key(candidateId) }),
  });
}

export function useDeleteComment(candidateId) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (commentId) => api(`/api/comments/${commentId}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key(candidateId) }),
  });
}
