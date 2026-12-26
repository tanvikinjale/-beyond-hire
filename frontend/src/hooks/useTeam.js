import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api.js";
import { useAuth } from "./useAuth.jsx";

const key = ["users"];

/** Everyone with an account, including deactivated ones. HR Admins only. */
export function useTeam() {
  const { isAdmin } = useAuth();
  return useQuery({ queryKey: key, queryFn: () => api("/api/users"), enabled: isAdmin, refetchInterval: 60_000 });
}

/** They clicked "Forgot your password?" and are waiting for a new one. */
export const needsPassword = (person) => Boolean(person.active && person.reset_requested_at);

function useTeamMutation(mutationFn) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: key }) });
}

/** mutate({ name, email, role, password }) */
export const useAddUser = () => useTeamMutation((person) => api("/api/users", { method: "POST", json: person }));

/** mutate({ id, role }), mutate({ id, active }) or mutate({ id, password }) */
export const useUpdateUser = () =>
  useTeamMutation(({ id, ...changes }) => api(`/api/users/${id}`, { method: "PATCH", json: changes }));
