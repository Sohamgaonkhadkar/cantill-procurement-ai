import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { RequirementResponse } from "@/api";
import { investigations } from "@/api/investigations";
import { useAuth } from "@/auth";
import { PORTFOLIO_INVESTIGATIONS } from "@/lib/config";
import { Button, ErrorBlock } from "./ui";

export function InvestigateRequirement({
  requirement,
  runId,
}: {
  requirement: RequirementResponse;
  runId: string;
}) {
  const { identity } = useAuth();
  const navigate = useNavigate();
  const requestDate = requirement.created_at.slice(0, 10);
  const needByDate = requirement.lines.reduce(
    (earliest, line) =>
      line.need_by_date < earliest ? line.need_by_date : earliest,
    requirement.need_by_date,
  );
  const [orderDate, setOrderDate] = useState(requestDate);
  const start = useMutation({
    mutationFn: () =>
      investigations.fromRequirement(runId, requirement.id, orderDate),
    onSuccess: ({ id }) =>
      navigate(`/investigations?case=${encodeURIComponent(id)}`),
  });

  if (
    !PORTFOLIO_INVESTIGATIONS ||
    identity?.workspace_mode !== "portfolio" ||
    identity.role === "requester" ||
    requirement.approval_status !== "pending" ||
    requirement.route === "NOT_PROCESSED"
  )
    return null;

  return (
    <form
      className="toolbar items-end"
      onSubmit={(event) => {
        event.preventDefault();
        start.mutate();
      }}
    >
      <label className="field">
        Proposed order date
        <input
          type="date"
          required
          min={requestDate}
          max={needByDate}
          value={orderDate}
          onChange={(event) => setOrderDate(event.target.value)}
        />
      </label>
      <Button type="submit" busy={start.isPending}>
        Investigate requirement
      </Button>
      {start.error ? <ErrorBlock error={start.error} /> : null}
    </form>
  );
}
