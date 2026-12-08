import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, ROUTES } from "@/api";
import { useRequests } from "@/api/hooks";
import {
  Page,
  RunPicker,
  useRunSelection,
  RequirementsTable,
  Pagination,
} from "@/components/Workflow";
import { ErrorBlock, LoadingBlock } from "@/components/ui";
import { ApprovalPanel } from "@/components/ApprovalPanel";
import { InvestigateRequirement } from "@/components/InvestigateRequirement";
import { ReviewAssistant } from "@/components/ReviewAssistant";
import { Link } from "react-router-dom";
export default function BuyerInbox() {
  const selection = useRunSelection(true);
  const [paging, setPaging] = useState({ runId: "", offset: 0 });
  const offset = paging.runId === selection.runId ? paging.offset : 0;
  const setOffset = (value: number) =>
    setPaging({ runId: selection.runId, offset: value });
  const [status, setStatus] = useState("pending");
  const [route, setRoute] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState("");
  const [order, setOrder] = useState("due");
  const rows = useRequests({
    run_id: selection.runId || undefined,
    status,
    route,
    search,
    offset,
    order,
  });
  const pick =
    rows.data?.items.find((x) => x.record_id === selected) ??
    rows.data?.items[0];
  const reviewRun = pick?.run_id ?? selection.runId;
  const detail = useQuery({
    queryKey: ["requirement", reviewRun, pick?.id],
    queryFn: () => api.requirement(pick!.id, reviewRun),
    enabled: Boolean(pick && reviewRun),
  });
  return (
    <Page
      eyebrow="BUYER INBOX · WORK LEDGER"
      title="Buyer Inbox"
      lede="Review pending requirements across processing runs or narrow the queue to a specific run."
    >
      <RunPicker selection={selection} />
      <Link
        to="/policy-reactor#policy-assistant"
        className="text-mint underline"
      >
        Ask about procurement policy
      </Link>
      <div className="toolbar">
        <label className="field">
          Status
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            {["pending", "approved", "overridden", ""].map((x) => (
              <option key={x} value={x}>
                {x || "All statuses"}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Route
          <select
            value={route}
            onChange={(e) => {
              setRoute(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All routes</option>
            {ROUTES.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <label className="field">
          Sort requirements
          <select
            value={order}
            onChange={(event) => {
              setOrder(event.target.value);
              setOffset(0);
            }}
          >
            <option value="due">Due date</option>
            <option value="oldest">Oldest first</option>
            <option value="newest">Newest run first</option>
          </select>
        </label>
        <label className="field">
          Search item, plant, requester or PR number
          <input
            value={search}
            maxLength={200}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
          />
        </label>
      </div>
      <div className="inbox-layout">
        <section className="min-w-0">
          {rows.isPending ? (
            <LoadingBlock />
          ) : rows.error ? (
            <ErrorBlock error={rows.error} onRetry={() => rows.refetch()} />
          ) : (
            <>
              <RequirementsTable
                items={rows.data?.items ?? []}
                runId={selection.runId}
              />
              <Pagination page={rows.data} onChange={setOffset} />
            </>
          )}
        </section>
        <aside className="min-w-0 space-y-5">
          <label className="field">
            Inspect requirement
            <select
              aria-label="Inspect requirement"
              value={pick?.record_id ?? ""}
              onChange={(e) => setSelected(e.target.value)}
            >
              {rows.data?.items.map((r) => (
                <option key={r.record_id} value={r.record_id}>
                  {r.item_code} · {r.lines[0]?.pr_no ?? r.id} · {r.run_id}
                </option>
              ))}
            </select>
          </label>
          {detail.error ? (
            <ErrorBlock error={detail.error} />
          ) : detail.data ? (
            <div key={reviewRun + detail.data.id} className="space-y-4">
              <ReviewAssistant
                scope="decision"
                runId={reviewRun}
                requirementId={detail.data.id}
              />
              <InvestigateRequirement
                requirement={detail.data}
                runId={reviewRun}
              />
              <ApprovalPanel requirement={detail.data} runId={reviewRun} />
            </div>
          ) : null}
        </aside>
      </div>
    </Page>
  );
}
