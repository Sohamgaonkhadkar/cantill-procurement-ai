import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { StartRequirement, RequirementResponse } from "@/api";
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
  const [objective, setObjective] =
    useState<NonNullable<StartRequirement["objective"]>>("review_options");
  const [external, setExternal] = useState(false);
  const start = useMutation({
    mutationFn: () =>
      investigations.fromRequirement({
        run_id: runId,
        requirement_id: requirement.id,
        proposed_order_date: orderDate,
        objective,
        provider: external ? "openai" : "deterministic",
        fictional_prompt_approved: external,
      }),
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
      <label className="field">
        Investigation focus
        <select
          value={objective}
          onChange={(event) =>
            setObjective(event.target.value as typeof objective)
          }
        >
          <option value="review_options">Sourcing options</option>
          <option value="verify_delivery">Delivery commitments</option>
          <option value="explain_policy">Policy dates</option>
        </select>
      </label>
      <details className="basis-full text-sm">
        <summary>Model assistance for approved fixtures</summary>
        <label className="check-field">
          <input
            type="checkbox"
            checked={external}
            onChange={(event) => setExternal(event.target.checked)}
          />
          Send the selected focus and available follow-up types to OpenAI if
          this fixture is approved.
        </label>
      </details>
      <Button type="submit" busy={start.isPending}>
        Investigate requirement
      </Button>
      {start.error ? <ErrorBlock error={start.error} /> : null}
    </form>
  );
}
