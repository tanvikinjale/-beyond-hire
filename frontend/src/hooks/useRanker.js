import { useMutation, useQuery } from "@tanstack/react-query";

import { api } from "../lib/api.js";

/** Scoring settings: whether Gemini is on, which models, and the default weights. */
export const useConfig = () => useQuery({ queryKey: ["config"], queryFn: () => api("/api/config"), staleTime: Infinity });

// The running job's id is kept in this browser tab, so a page refresh or a visit to another page doesn't lose it
const storageKey = (openingId) => `bh_job_${openingId}`;
export const savedJob = (openingId) => sessionStorage.getItem(storageKey(openingId));
export const forgetJob = (openingId) => sessionStorage.removeItem(storageKey(openingId));

/** Upload the files and start a ranking. Gives back the job id. */
export const useStartRanking = (openingId) =>
  useMutation({
    mutationFn: async (form) => {
      const { job_id } = await api(`/api/openings/${openingId}/rank`, { method: "POST", body: form });
      sessionStorage.setItem(storageKey(openingId), job_id);
      return job_id;
    },
  });

/** Live progress of a ranking job: asks the server once a second until it finishes. */
export const useJob = (jobId) =>
  useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api(`/api/jobs/${jobId}`),
    enabled: Boolean(jobId),
    refetchInterval: ({ state }) => {
      const finished = state.data && state.data.status !== "running";
      return finished || state.error?.status === 404 ? false : 1000;
    },
    refetchIntervalInBackground: true, // keep going while another browser tab is open
  });

/** The candidates from one ranking run. */
export const useRunCandidates = (openingId, runId) =>
  useQuery({
    queryKey: ["openings", openingId, "run", runId],
    queryFn: () => api(`/api/openings/${openingId}/candidates?run=${encodeURIComponent(runId)}`),
  });
