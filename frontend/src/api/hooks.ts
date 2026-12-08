import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "./http";
import { useAuth } from "@/auth";
export const useOverview = () =>
  useQuery({ queryKey: ["overview"], queryFn: api.overview });
export const useMasters = () =>
  useQuery({ queryKey: ["masters"], queryFn: api.masters });
export function usePolicies() {
  const { identity } = useAuth();
  return useQuery({
    queryKey: ["policies"],
    queryFn: api.policies,
    enabled: identity?.role === "buyer" || identity?.role === "admin",
  });
}
export function useEffectivePolicy() {
  const policies = usePolicies();
  const today = new Date().toLocaleDateString("en-CA", {
    timeZone: "Asia/Kolkata",
  });
  return policies.data?.items
    .filter(
      (policy) => policy.status === "active" && policy.effective_date <= today,
    )
    .sort((a, b) => b.effective_date.localeCompare(a.effective_date))[0];
}
export const useRuns = (offset = 0) =>
  useQuery({ queryKey: ["runs", offset], queryFn: () => api.runs(offset) });
export const useRequests = (
  filters: Record<string, string | number | undefined> = {},
) =>
  useQuery({
    queryKey: ["requirements", filters],
    queryFn: () => api.requirements(filters),
  });
export function useAction<T, V>(fn: (value: V) => Promise<T>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      void qc.invalidateQueries();
    },
  });
}
