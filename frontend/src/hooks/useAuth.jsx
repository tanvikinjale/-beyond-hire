import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext } from "react";

import { api } from "../lib/api.js";

const AuthContext = createContext(null);

async function fetchMe() {
  try {
    return await api("/api/me", { redirectOn401: false });
  } catch (error) {
    if (error.status === 401) return null; // nobody is signed in
    throw error;
  }
}

/** Keeps track of who is signed in. Hiding things by role is only for tidiness: the server checks every request. */
export function AuthProvider({ children }) {
  const queryClient = useQueryClient();
  const { data: user = null, isPending, error } = useQuery({ queryKey: ["me"], queryFn: fetchMe, staleTime: Infinity });

  async function signIn(email, password) {
    const result = await api("/api/auth/login", { method: "POST", json: { email, password }, redirectOn401: false });
    // Never show one person's data to the next. "me" stays, because the page is watching it for changes.
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
    queryClient.setQueryData(["me"], result.user);
  }

  async function signOut() {
    await api("/api/auth/logout", { method: "POST", redirectOn401: false });
    // A full page load, so nothing from this account stays in memory
    window.location.assign("/login");
  }

  async function changePassword(current, next) {
    await api("/api/me/password", { method: "POST", json: { current, new: next } });
    queryClient.setQueryData(["me"], (me) => ({ ...me, must_change: 0 }));
  }

  const isAdmin = user?.role === "HR Admin"; // an HR Admin can do all that HR can, and manages accounts
  const value = { user, isAdmin, isHR: isAdmin || user?.role === "HR", isPending, error, signIn, signOut, changePassword };
  return <AuthContext value={value}>{children}</AuthContext>;
}

export const useAuth = () => useContext(AuthContext);
