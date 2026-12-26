import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../lib/api.js";

const key = ["users"];

/** Everyone with an account, including deactivated ones. HR Admins only. */
export const useTeam = () => useQuery({ queryKey: key, queryFn: () => api("/api/users") });

function useTeamMutation(mutationFn) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: key }) });
}

/** mutate({ name, email, role, password }) */
export const useAddUser = () => useTeamMutation((person) => api("/api/users", { method: "POST", json: person }));

/** mutate({ id, role }), mutate({ id, active }) or mutate({ id, password }) */
export const useUpdateUser = () =>
  useTeamMutation(({ id, ...changes }) => api(`/api/users/${id}`, { method: "PATCH", json: changes }));
