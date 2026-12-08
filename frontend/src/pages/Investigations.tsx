import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ClipboardList,
  Database,
  FileSearch,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import {
  investigations,
  type Investigation,
  type InvestigationCommand,
} from "@/api/investigations";
import { ApiError } from "@/api/http";
import { QuotationReview } from "@/components/QuotationReview";
import { useAuth } from "@/auth";
import { Button, ErrorBlock } from "@/components/ui";
import { formatMoney } from "@/lib/format";

const labels: Record<string, string> = {
  awaiting_clarification: "Specification needed",
  ready_to_gather: "Ready to gather evidence",
  ready_to_verify: "Ready to verify",
  paused: "Paused",
  running: "Working",
  failed: "Retry available",
  needs_evidence: "Evidence needs review",
  stale: "Evidence changed",
  completed: "Verified brief",
};
const showStatus = (status: string) => labels[status] ?? status;
const caseKey = (id: string) => ["portfolio-investigation", id];
const listKey = ["portfolio-investigations"];

export default function Investigations() {
  const [params, setParams] = useSearchParams();
  const id = params.get("case") ?? "";
  const { identity } = useAuth();
  const [question, setQuestion] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const queryClient = useQueryClient();
  const index = useQuery({
    queryKey: [...listKey, offset],
    queryFn: () => investigations.list(offset),
    retry: false,
    placeholderData: (previous) => previous,
  });
  const selected = useQuery({
    queryKey: caseKey(id),
    queryFn: () => investigations.case(id),
    enabled: Boolean(id && index.data),
    retry: false,
    refetchInterval: (query) =>
      query.state.data?.status === "running" ? 2500 : false,
  });
  const start = useMutation({
    mutationFn: () =>
      investigations.start(question ?? index.data?.question ?? ""),
    onSuccess: (data) => {
      queryClient.setQueryData(caseKey(data.id), data);
      void queryClient.invalidateQueries({ queryKey: listKey });
      setOffset(0);
      setParams({ case: data.id });
    },
  });
  return (
    <div className="mx-auto max-w-[1500px] space-y-6 px-4 py-5 md:px-8 md:py-8">
      <header className="max-w-3xl">
        <h1 className="font-display text-4xl md:text-5xl">
          Buyer Investigations
        </h1>
        <p className="mt-3 text-lavender">
          Compare sourcing options against the applicable policy and inspect the
          evidence behind each finding.
        </p>
      </header>
      {identity?.role === "admin" && index.data ? <QuotationReview /> : null}
      {index.error ? <ErrorBlock error={index.error} /> : null}
      {index.isPending ? <p role="status">Loading investigations…</p> : null}
      {index.data ? (
        <div className="grid gap-5 xl:grid-cols-[270px_minmax(0,1fr)]">
          <aside
            className="surface-dark h-fit space-y-4 p-4"
            aria-label="Saved cases"
          >
            <div className="flex items-center gap-2">
              <ClipboardList size={17} className="text-mint" />
              <h2 className="font-semibold">Saved cases</h2>
            </div>
            <Button onClick={() => setParams({})} disabled={!id}>
              New investigation
            </Button>
            {index.data.cases.length ? (
              <ul className="space-y-2">
                {index.data.cases.map((entry) => (
                  <li key={entry.id}>
                    <Link
                      to={`?case=${entry.id}`}
                      aria-current={id === entry.id ? "page" : undefined}
                      className={`block rounded-md border px-3 py-2 text-sm ${id === entry.id ? "border-mint/50 bg-mint/10" : "border-lavender/20 hover:border-lavender"}`}
                    >
                      <span className="block font-medium">{entry.label}</span>
                      <span className="text-xs text-lavender">
                        {showStatus(entry.status)} · {entry.id.slice(0, 6)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-lavender">
                Saved cases will appear here.
              </p>
            )}
            {offset > 0 || index.data.next_offset != null ? (
              <div
                className="flex flex-wrap gap-2"
                aria-label="Saved cases pagination"
              >
                <Button
                  disabled={offset === 0 || index.isPlaceholderData}
                  onClick={() => setOffset(Math.max(0, offset - 40))}
                >
                  Previous cases
                </Button>
                <Button
                  disabled={
                    index.data.next_offset == null || index.isPlaceholderData
                  }
                  onClick={() => setOffset(index.data?.next_offset ?? offset)}
                >
                  Next cases
                </Button>
              </div>
            ) : null}
          </aside>
          {id ? (
            selected.data ? (
              <CaseView
                key={id}
                data={selected.data}
                items={index.data.items}
              />
            ) : selected.error ? (
              <ErrorBlock error={selected.error} />
            ) : (
              <p role="status">Loading case…</p>
            )
          ) : (
            <section className="surface-dark space-y-5 p-6 md:p-8">
              <FileSearch size={24} className="text-mint" />
              <div>
                <h2 className="font-display text-2xl">
                  Start the fictional pump case
                </h2>
                <label className="field mt-4">
                  Buyer question
                  <textarea
                    rows={5}
                    maxLength={500}
                    value={question ?? index.data.question}
                    onChange={(event) => setQuestion(event.target.value)}
                  />
                </label>
                <p className="mt-2 text-sm text-lavender">
                  This exercise covers 500 pumps for delivery on 30 September
                  2027.
                </p>
              </div>
              <Button
                variant="lime"
                busy={start.isPending}
                disabled={(question ?? index.data.question).trim().length < 24}
                onClick={() => start.mutate()}
              >
                Start pump investigation <ArrowRight size={16} />
              </Button>
              {start.error ? <ErrorBlock error={start.error} /> : null}
            </section>
          )}
        </div>
      ) : null}
    </div>
  );
}

function CaseView({
  data,
  items,
}: {
  data: Investigation;
  items: Record<string, string>;
}) {
  const [source, setSource] = useState("");
  const [deliveryDate, setDeliveryDate] = useState<string>();
  const evidencePanel = useRef<HTMLElement>(null);
  const queryClient = useQueryClient();
  const detail = useQuery({
    queryKey: ["portfolio-evidence", data.id, source],
    queryFn: () => investigations.evidence(data.id, source),
    enabled: Boolean(source && data.brief?.evidence[source]),
    retry: false,
  });
  const mutation = useMutation({
    mutationFn: ({
      action,
      item,
      specification,
      fieldName,
      correctedDelivery,
    }: {
      action: InvestigationCommand;
      item?: string;
      specification?: string;
      fieldName?: string;
      correctedDelivery?: string;
    }) =>
      investigations.command(
        data.id,
        data.revision,
        action,
        item,
        specification,
        fieldName,
        correctedDelivery,
      ),
    onSuccess: (next) => {
      queryClient.setQueryData(caseKey(data.id), next);
      void queryClient.invalidateQueries({ queryKey: listKey });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        void queryClient.invalidateQueries({ queryKey: caseKey(data.id) });
    },
  });
  const act = (action: InvestigationCommand, item?: string) =>
    mutation.mutate({ action, item });
  const brief = data.brief;
  const sourceRef = brief?.evidence[source];
  const recommended = brief?.options.find(
    (option) => option.id === brief.recommended_option,
  );
  const sourceButtons = (ids: string[]) => (
    <div className="mt-2 flex flex-wrap gap-2">
      {ids.map((key) => (
        <button
          key={key}
          type="button"
          aria-controls="investigation-evidence"
          aria-pressed={source === key}
          onClick={() => {
            setSource(key);
            if (!window.matchMedia("(min-width: 1024px)").matches) {
              evidencePanel.current?.scrollIntoView({ block: "start" });
            }
          }}
          className="rounded-md border border-mint/35 px-2 py-1 text-left text-xs text-mint hover:border-mint aria-pressed:bg-mint/15"
        >
          {brief?.evidence[key].clause
            ? `Clause ${brief.evidence[key].clause} · `
            : ""}
          {brief?.evidence[key].title}
        </button>
      ))}
    </div>
  );
  return (
    <div className="min-w-0 space-y-5">
      <section className="surface-dark space-y-4 p-5 md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-2xl">{data.label}</h2>
          <span
            className="rounded-md border border-mint/30 px-3 py-1 text-sm text-mint"
            role="status"
          >
            {showStatus(data.status)}
          </span>
        </div>
        <p className="text-lavender">{data.question}</p>
        <dl className="grid grid-cols-2 gap-3 border-t border-lavender/20 pt-4 text-sm md:grid-cols-4">
          {[
            ["Request date", data.request_date],
            ["Needed by", data.need_by_date],
            [
              "Quantity",
              data.source
                ? `${data.quantity} ${data.source.unit}`
                : String(data.quantity),
            ],
            [
              "Specification",
              data.source?.description ??
                (data.item ? items[data.item] : "Awaiting confirmation"),
            ],
            ...(data.source
              ? [
                  ["Proposed order", data.source.proposed_order_date],
                  ["Plant", data.source.plant],
                  ["Urgency", data.source.urgencies.join(", ")],
                  ["Approval status", data.source.approval_status],
                  ...Object.entries(data.source.specifications).map(
                    ([field, value]) =>
                      [
                        field,
                        <select
                          aria-label={`Correct ${field}`}
                          value={value}
                          disabled={
                            mutation.isPending ||
                            ["running", "failed"].includes(data.status)
                          }
                          onChange={(event) =>
                            mutation.mutate({
                              action: "correct_specification",
                              specification: event.target.value,
                              fieldName: field,
                            })
                          }
                        >
                          {data.specification_options[field]?.map((option) => (
                            <option key={option}>{option}</option>
                          ))}
                        </select>,
                      ] as const,
                  ),
                ]
              : []),
          ].map(([key, value]) => (
            <div key={key}>
              <dt className="text-lavender">{key}</dt>
              <dd className="mt-1">{value}</dd>
            </div>
          ))}
        </dl>
        {data.source ? (
          <form
            className="toolbar items-end"
            onSubmit={(event) => {
              event.preventDefault();
              mutation.mutate({
                action: "correct_delivery",
                correctedDelivery: deliveryDate,
              });
            }}
          >
            <label className="field">
              Evaluate a different delivery date
              <input
                type="date"
                min={data.source.proposed_order_date}
                required
                value={deliveryDate ?? data.need_by_date}
                onChange={(event) => setDeliveryDate(event.target.value)}
              />
            </label>
            <Button
              type="submit"
              size="sm"
              disabled={
                !deliveryDate ||
                deliveryDate === data.need_by_date ||
                ["running", "failed"].includes(data.status)
              }
              busy={mutation.isPending}
            >
              Re-evaluate delivery
            </Button>
          </form>
        ) : null}
        {data.source ? (
          <Link
            className="inline-block text-sm text-mint underline"
            to={`/decision-xray/${encodeURIComponent(data.source.requirement_id)}?run_id=${encodeURIComponent(data.source.run_id)}`}
          >
            View original requirement ·{" "}
            {data.source.purchase_requests.join(", ")}
          </Link>
        ) : null}
      </section>
      <section
        className="surface-dark space-y-3 p-5"
        aria-label="Investigation checkpoint"
      >
        <div className="flex items-center gap-2">
          <Play size={16} className="text-mint" />
          <h3 className="font-semibold">Next action</h3>
        </div>
        {data.outstanding.length ? (
          <ul className="space-y-2 text-sm text-lavender">
            {data.outstanding.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        ) : null}
        <div className="flex flex-wrap gap-2">
          {data.clarification?.options.map((value) => (
            <Button
              key={value}
              disabled={mutation.isPending}
              onClick={() =>
                mutation.mutate({ action: "clarify", specification: value })
              }
            >
              {value}
            </Button>
          ))}
          {data.status === "awaiting_clarification" &&
            !data.source &&
            Object.entries(items).map(([key, name]) => (
              <Button
                key={key}
                disabled={mutation.isPending}
                onClick={() => act("clarify", key)}
              >
                {name}
              </Button>
            ))}
          {["ready_to_gather", "ready_to_verify"].includes(data.status) ? (
            <>
              <Button
                variant="lime"
                busy={mutation.isPending}
                onClick={() => act("advance")}
              >
                {data.status === "ready_to_gather"
                  ? "Gather evidence"
                  : "Verify and build brief"}
              </Button>
              <Button
                disabled={mutation.isPending}
                onClick={() => act("pause")}
              >
                <Pause size={15} /> Pause investigation
              </Button>
            </>
          ) : null}
          {data.status === "paused" ? (
            <Button
              variant="lime"
              busy={mutation.isPending}
              onClick={() => act("resume")}
            >
              <Play size={15} /> Resume investigation
            </Button>
          ) : null}
          {data.retry_available ? (
            <Button busy={mutation.isPending} onClick={() => act("retry")}>
              <RefreshCw size={15} /> Retry checkpoint
            </Button>
          ) : null}
          {["stale", "needs_evidence"].includes(data.status) ? (
            <Button busy={mutation.isPending} onClick={() => act("refresh")}>
              Refresh investigation
            </Button>
          ) : null}
          {data.status === "completed" ? (
            <>
              {data.review ? (
                <Link
                  className="inline-flex items-center gap-2 rounded-md bg-lime px-3 py-2 text-sm font-semibold text-[#141623]"
                  to={`/decision-xray/${data.review.requirement_id}?run_id=${data.review.run_id}`}
                >
                  Open buyer review <ArrowRight size={15} />
                </Link>
              ) : (
                <Button
                  variant="lime"
                  busy={mutation.isPending}
                  onClick={() => act("prepare_review")}
                >
                  Prepare buyer review
                </Button>
              )}
              <Button
                disabled={mutation.isPending}
                onClick={() => act("recheck")}
              >
                Recheck evidence
              </Button>
            </>
          ) : null}
        </div>
        {mutation.error ? <ErrorBlock error={mutation.error} /> : null}
      </section>
      {brief ? (
        <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
          <section
            className="surface-dark min-w-0 space-y-5 p-5"
            aria-label="Investigation brief"
          >
            <div className="flex items-center gap-2">
              <ShieldCheck size={20} className="text-mint" />
              <h3 className="font-display text-2xl">Investigation brief</h3>
            </div>
            <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
              <div>
                <dt className="text-lavender">Backend route</dt>
                <dd>{brief.route}</dd>
              </div>
              <div>
                <dt className="text-lavender">Policy</dt>
                <dd>{brief.policy}</dd>
              </div>
              <div>
                <dt className="text-lavender">Exact valuation</dt>
                <dd>{formatMoney(brief.valuation)}</dd>
              </div>
            </dl>
            {brief.verified_at ? (
              <p className="text-xs text-lavender">
                Verified {new Date(brief.verified_at).toLocaleString()}. Buyer
                review rechecks current availability.
              </p>
            ) : null}
            {recommended ? (
              <div className="rounded-md border border-mint/30 bg-mint/5 p-4">
                <h4 className="font-semibold">
                  {recommended.kind === "contract"
                    ? "Recommended contract"
                    : "Lowest eligible indicative offer"}
                </h4>
                <p className="mt-1 text-sm text-lavender">
                  {recommended.supplier} · {formatMoney(recommended.total)}.{" "}
                  {brief.route === "CONTRACT_PO"
                    ? "Inspect contract availability in buyer review."
                    : "Use the approved competitive sourcing route."}
                </p>
                {sourceButtons(recommended.evidence)}
              </div>
            ) : null}
            <ul className="space-y-4 text-sm">
              {brief.findings.map((finding) => (
                <li key={finding.text}>
                  {finding.text}
                  {sourceButtons(finding.evidence)}
                </li>
              ))}
              {brief.issues.map((issue) => (
                <li key={issue.code + issue.message} className="text-amber-200">
                  {issue.message}
                  {sourceButtons(issue.evidence)}
                </li>
              ))}
            </ul>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[590px] border-collapse text-left text-sm">
                <caption className="mb-2 text-left font-semibold">
                  Option comparison
                </caption>
                <thead className="text-lavender">
                  <tr>
                    {[
                      "Source",
                      "Status",
                      "Unit / total",
                      "Timing and ceiling",
                    ].map((key) => (
                      <th
                        key={key}
                        scope="col"
                        className="border-b border-lavender/30 p-2"
                      >
                        {key}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {brief.options.map((option) => (
                    <tr key={option.id} className="align-top">
                      <th
                        scope="row"
                        className="border-b border-lavender/15 p-2 font-medium"
                      >
                        {option.supplier}
                        <span className="block text-xs text-lavender">
                          {option.kind}
                        </span>
                        {sourceButtons(option.evidence)}
                      </th>
                      <td className="border-b border-lavender/15 p-2">
                        <span
                          className={
                            option.status === "eligible"
                              ? "text-mint"
                              : "text-amber-200"
                          }
                        >
                          {option.status}
                        </span>
                        <span className="block text-xs text-lavender">
                          {option.reason}
                        </span>
                      </td>
                      <td className="whitespace-nowrap border-b border-lavender/15 p-2">
                        {option.currency === "INR"
                          ? formatMoney(option.unit_price)
                          : `${option.unit_price} ${option.currency ?? "(currency unknown)"}`}
                        <br />
                        {option.currency === "INR"
                          ? formatMoney(option.total)
                          : `${option.total} ${option.currency ?? "(currency unknown)"}`}
                      </td>
                      <td className="border-b border-lavender/15 p-2">
                        {option.kind === "contract" ? "Ends" : "Arrival"}{" "}
                        {option.date}
                        {option.remaining !== null ? (
                          <span className="block text-xs text-lavender">
                            {formatMoney(option.remaining)} headroom at
                            verification
                          </span>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <aside
            className="surface-dark min-w-0 self-start space-y-3 p-5 lg:sticky lg:top-4"
            ref={evidencePanel}
            id="investigation-evidence"
            aria-live="polite"
          >
            <div className="flex items-center gap-2">
              <Database size={16} className="text-mint" />
              <h3 className="font-semibold">Evidence inspector</h3>
            </div>
            {sourceRef ? (
              <>
                <p className="text-sm">{sourceRef.title}</p>
                <p className="break-words text-xs text-lavender">
                  {sourceRef.source_id}
                  {sourceRef.clause ? ` · Clause ${sourceRef.clause}` : ""}
                </p>
                {detail.isFetching ? (
                  <p role="status" className="text-sm">
                    Retrieving evidence…
                  </p>
                ) : null}
                {detail.error ? <ErrorBlock error={detail.error} /> : null}
                {detail.data ? (
                  <>
                    <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded bg-[#080d20] p-3 text-xs leading-relaxed">
                      {typeof detail.data.value === "string"
                        ? detail.data.value
                        : JSON.stringify(detail.data.value, null, 2)}
                    </pre>
                    <p className="break-all text-xs text-lavender">
                      SHA-256 {detail.data.content_hash}
                    </p>
                  </>
                ) : null}
              </>
            ) : (
              <p className="text-sm text-lavender">
                Select a cited clause or backend record to inspect it here.
              </p>
            )}
          </aside>
        </div>
      ) : null}
      <details className="surface-dark p-5">
        <summary className="cursor-pointer font-semibold">
          Execution trace
        </summary>
        <p className="mt-2 text-sm text-lavender">
          Fixture {data.fixture} · Request revision {data.request_revision} ·{" "}
          {data.attempts} checkpoint attempts
        </p>
        {data.trace.length ? (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-lavender">
                <tr>
                  {[
                    "Step",
                    "Mode / state",
                    "Elapsed",
                    "Tool calls",
                    "Tokens in / out",
                    "Estimated cost",
                  ].map((key) => (
                    <th key={key} className="p-2">
                      {key}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.trace.map((step, index) => (
                  <tr
                    key={step.step + index}
                    className="border-t border-lavender/15"
                  >
                    <td className="p-2">{step.step.replace(/_/g, " ")}</td>
                    <td className="p-2">
                      {[step.mode, step.status]
                        .filter(Boolean)
                        .map(String)
                        .join(" · ")}
                    </td>
                    <td className="p-2">{step.latency_ms} ms</td>
                    <td className="p-2">{String(step.tool_calls ?? "—")}</td>
                    <td className="p-2">
                      {step.usage_known === false
                        ? "Unknown"
                        : step.input_tokens != null
                          ? `${step.input_tokens} / ${step.output_tokens}`
                          : "—"}
                    </td>
                    <td className="p-2">
                      {step.usage_known === false
                        ? "Unknown"
                        : step.cost_usd != null
                          ? `$${step.cost_usd}`
                          : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </details>
    </div>
  );
}
