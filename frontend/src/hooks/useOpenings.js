import { useQuery } from "@tanstack/react-query";

import { api } from "../lib/api.js";

/** Every opening with its candidate counts. Shared by the sidebar and the Openings page. */
export const useOpenings = () => useQuery({ queryKey: ["openings"], queryFn: () => api("/api/openings") });
