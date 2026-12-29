import { useRef, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api";
import { useRequests } from "@/api/hooks";
import {
  Page,
  RunPicker,
  useRunSelection,
  Json,
  Pagination,
} from "@/components/Workflow";
import { Button, ErrorBlock, LoadingBlock, RouteTag } from "@/components/ui";
import { XRayScene, type XPlate, type ViewState } from "@/components/XRayScene";
import { hasWebGL2, OptionalScene } from "@/components/OptionalScene";
import { ApprovalPanel } from "@/components/ApprovalPanel";
import { InvestigateRequirement } from "@/components/InvestigateRequirement";
import { formatMoney } from "@/lib/format";
import { useAuth } from "@/auth";
const TITLES = [
  "ITEM RESOLUTION",
  "REQUIREMENT GROUPING",
  "VALUATION",
  "POLICY EVALUATION",
  "FINAL ROUTE",
];
export default function DecisionXray() {
  const requester = useAuth().identity?.role === "requester";
  const { requestId } = useParams();
  const navigate = useNavigate();
  const selection = useRunSelection();
  const [paging, setPaging] = useState({ runId: "", offset: 0 });
  const offset = paging.runId === selection.runId ? paging.offset : 0;
  const setOffset = (value: number) =>
    setPaging({ runId: selection.runId, offset: value });
  const requests = useRequests({
    run_id: selection.runId || undefined,
    limit: 25,
    offset,
  });
  const pick = requestId ?? requests.data?.items[0]?.id;
  const req = useQuery({
    queryKey: ["requirement", selection.runId, pick],
    queryFn: () => api.requirement(pick!, selection.runId),
    enabled: !!pick && !!selection.runId,
  });
  const [stage, setStage] = useState(0);
  const [twoD, setTwoD] = useState(false);
  const [canRender3D, setCanRender3D] = useState(hasWebGL2);
  const view = useRef<ViewState>({ yaw: 0, pitch: 0 });
  const drag = useRef<{
    x: number;
    y: number;
    yaw: number;
    pitch: number;
  } | null>(null);
  const r = req.data;
  const e = r?.evidence;
  const plates: XPlate[] = r
    ? [
        { title: TITLES[0], value: r.item_code, sub: r.description },
        {
          title: TITLES[1],
          value: r.id,
          sub: `${r.lines.length} PR lines · ${r.quantity} units`,
        },
        {
          title: TITLES[2],
          value: formatMoney(r.group_value_inr),
          sub: e!.valuation.source,
        },
        {
          title: TITLES[3],
          value: r.policy_version,
          sub: e!.rule_trace
            .filter((x) => x.matched)
            .map((x) => String(x.rule))
            .join(", "),
        },
        { title: TITLES[4], value: r.route, sub: r.approval_status },
      ]
    : TITLES.map((title) => ({ title, value: "AWAITING TRACE", sub: "—" }));
  return (
    <Page
      eyebrow="DECISION X-RAY · IMMUTABLE EVIDENCE"
      title={requester ? "Track your request" : "Inspect the machine."}
      lede={
        requester
          ? "View the status of your own purchase requests."
          : "Matching, grouping, exact valuation and policy evidence come from the stored procurement run."
      }
    >
      <RunPicker
        selection={{
          ...selection,
          setRunId: (value) =>
            navigate(`/decision-xray?run_id=${encodeURIComponent(value)}`),
        }}
      />
      <div className="trace-chooser surface-dark toolbar p-4">
        <label className="field">
          Trace requirement
          <select
            aria-label="Trace requirement"
            value={pick ?? ""}
            onChange={(event) =>
              navigate(
                `/decision-xray/${encodeURIComponent(event.target.value)}?run_id=${encodeURIComponent(selection.runId)}`,
              )
            }
          >
            {pick && !requests.data?.items.some((item) => item.id === pick) ? (
              <option value={pick}>
                {r?.item_code ?? "Requirement"} · {pick}
              </option>
            ) : null}
            {requests.data?.items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.item_code} · {item.id} · {item.route}
              </option>
            ))}
          </select>
        </label>
        <Pagination
          page={requests.data}
          pending={requests.isFetching}
          onChange={setOffset}
        />
      </div>
      {requests.error ? <ErrorBlock error={requests.error} /> : null}
      {req.error ? (
        <ErrorBlock error={req.error} />
      ) : req.isFetching && !r ? (
        <LoadingBlock />
      ) : !r ? (
        <p>No requirement selected.</p>
      ) : requester ? (
        <section
          className="surface-dark space-y-3 p-5"
          aria-label="Request outcome"
        >
          <h2 className="font-display text-xl">{r.description}</h2>
          <p>
            {r.quantity} {r.lines[0]?.uom} · {r.plant}
          </p>
          <p>Needed by {r.need_by_date}</p>
          <RouteTag route={r.route} />
          <p>Status · {r.approval_status}</p>
        </section>
      ) : (
        <>
          <div className="toolbar">
            <RouteTag route={r.route} />
            <span className="num">
              {r.approval_status} · {r.id}
            </span>
            {canRender3D && (
              <Button size="sm" onClick={() => setTwoD(!twoD)}>
                {twoD ? "3D machine" : "2D evidence"}
              </Button>
            )}
            {canRender3D && !twoD && (
              <Button
                size="sm"
                onClick={() => {
                  view.current = { yaw: 0, pitch: 0 };
                }}
              >
                Reset view
              </Button>
            )}
          </div>
          <InvestigateRequirement
            key={selection.runId + r.id}
            requirement={r}
            runId={selection.runId}
          />
          <div className="xray-layout">
            <section className="min-w-0">
              <div className="toolbar">
                {TITLES.map((t, i) => (
                  <Button
                    key={t}
                    size="sm"
                    variant={stage === i ? "lime" : "ghost"}
                    onClick={() => setStage(i)}
                  >
                    {i + 1} · {t}
                  </Button>
                ))}
              </div>
              {canRender3D && !twoD ? (
                <div
                  className="xray-canvas grid-bg"
                  onPointerDown={(event) => {
                    drag.current = {
                      x: event.clientX,
                      y: event.clientY,
                      ...view.current,
                    };
                    event.currentTarget.setPointerCapture(event.pointerId);
                  }}
                  onPointerMove={(event) => {
                    if (drag.current)
                      view.current = {
                        yaw: Math.max(
                          -0.55,
                          Math.min(
                            0.55,
                            drag.current.yaw +
                              (event.clientX - drag.current.x) * 0.004,
                          ),
                        ),
                        pitch: Math.max(
                          -0.3,
                          Math.min(
                            0.3,
                            drag.current.pitch +
                              (event.clientY - drag.current.y) * 0.003,
                          ),
                        ),
                      };
                  }}
                  onPointerUp={() => {
                    drag.current = null;
                  }}
                >
                  <OptionalScene onFailure={() => setCanRender3D(false)}>
                    <XRayScene
                      plates={plates}
                      selected={stage}
                      route={
                        r.decision === "PO"
                          ? "direct"
                          : r.decision === "SOURCING_REQUEST"
                            ? "sourcing"
                            : null
                      }
                      view={view}
                      onSelect={setStage}
                      runId={0}
                    />
                  </OptionalScene>
                </div>
              ) : null}
              <div className="surface-dark mt-4 p-5">
                <h2 className="font-display text-xl">{TITLES[stage]}</h2>
                <p className="mt-2">
                  {plates[stage].value} · {plates[stage].sub}
                </p>
                <Json
                  label="Stage evidence"
                  value={
                    [
                      e!.matching,
                      {
                        anchor: e!.group_anchor,
                        grouping: e!.grouping,
                        lines: r.lines,
                      },
                      e!.valuation,
                      { facts: e!.facts, rule_trace: e!.rule_trace },
                      {
                        route: r.route,
                        reason: r.reason,
                        supplier: r.supplier_id,
                        order_reference: e!.order_reference,
                        selected_contract: e!.selected_contract,
                        po_anchor: e!.po_anchor,
                      },
                    ][stage]
                  }
                />
              </div>
              <div className="paper-texture mt-5 p-5 text-ink">
                <h2 className="font-display text-xl">Contract evaluation</h2>
                <p className="my-3 text-sm">
                  Exact remaining headroom and rejection reasons at processing
                  time.
                </p>
                {e!.contracts.map((contract, i) => (
                  <p key={i} className="mb-2 text-sm">
                    <strong>{String(contract.contract_id)}</strong> · supplier{" "}
                    {String(contract.supplier_id)} · rate ₹
                    {String(contract.rate)} · remaining ₹
                    {String(contract.remaining)} · needed ₹
                    {String(contract.required)} ·{" "}
                    {contract.usable
                      ? "Eligible with sufficient ceiling"
                      : String(contract.rejection)}
                  </p>
                ))}
                <Json value={e!.contracts} label="All evaluated contracts" />
                <h2 className="font-display mt-5 text-xl">
                  Supplier selection
                </h2>
                <ol className="list-decimal pl-5">
                  {e!.ranking.map((supplier, i) => (
                    <li key={i} className="my-2 text-sm">
                      {String(supplier.supplier_id)} · {String(supplier.name)} ·
                      score {String(supplier.score)} · price ₹
                      {String(supplier.reference_price)} from{" "}
                      {String(supplier.reference_source)}
                      {supplier.supplier_id === r.supplier_id
                        ? " · Selected supplier"
                        : ""}
                    </li>
                  ))}
                </ol>
                <Json
                  value={e!.ranking}
                  label="Ranking components and reference prices"
                />
                <p className="mt-3">
                  PO reference price: {formatMoney(r.unit_price)}. Valuation:{" "}
                  {formatMoney(e!.valuation.unit_price)} from{" "}
                  {e!.valuation.reference}.
                </p>
              </div>
            </section>
            <aside className="min-w-0 space-y-5">
              <div className="surface-dark p-5">
                <h2 className="font-display text-xl">Decision explanation</h2>
                <div className="decision-summary">
                  <div className="decision-summary-heading">
                    <RouteTag route={r.route} />
                    <span>{r.approval_status}</span>
                  </div>
                  <p className="decision-item">{r.description}</p>
                  <dl className="decision-facts">
                    <div>
                      <dt>Quantity</dt>
                      <dd>
                        {r.quantity} {r.lines[0]?.uom ?? "units"}
                      </dd>
                    </div>
                    <div>
                      <dt>Plant</dt>
                      <dd>{r.plant}</dd>
                    </div>
                    <div>
                      <dt>Policy version</dt>
                      <dd>{r.policy_version}</dd>
                    </div>
                    <div>
                      <dt>Matched clause</dt>
                      <dd>
                        {e!.rule_trace
                          .filter((x) => x.matched)
                          .map((x) => String(x.rule))
                          .join(", ") || "None"}
                      </dd>
                    </div>
                    <div>
                      <dt>Valuation source</dt>
                      <dd>{e!.valuation.source.replace(/_/g, " ")}</dd>
                    </div>
                    <div>
                      <dt>Price reference</dt>
                      <dd>{e!.valuation.reference}</dd>
                    </div>
                  </dl>
                  <div className="decision-amount">
                    <span>Exact group value</span>
                    <strong>{formatMoney(e!.valuation.exact_value)}</strong>
                  </div>
                  <h3 className="text-sm font-semibold">
                    Grouped purchase request lines
                  </h3>
                  <ul className="decision-lines">
                    {r.lines.map((line, i) => (
                      <li key={i}>
                        <span>{line.pr_no}</span>
                        <small>
                          Line {line.pr_line} · {line.quantity} {line.uom}
                        </small>
                      </li>
                    ))}
                  </ul>
                  <div className="decision-commitment">
                    <span>Planned purchase order</span>
                    <p>
                      {r.po_id ||
                        (r.decision === "SOURCING_REQUEST"
                          ? "Sourcing workflow · no PO planned"
                          : "No purchase order planned")}
                    </p>
                    <small>
                      Batch processing creates recommendations. Commitment
                      requires a separate authorized approval.
                    </small>
                  </div>
                  <details className="decision-reason">
                    <summary>Full backend explanation</summary>
                    <p>{r.reason}</p>
                  </details>
                </div>
              </div>
              <ApprovalPanel
                key={selection.runId + r.id}
                requirement={r}
                runId={selection.runId}
              />
              <Json value={r} label="Complete structured decision" />
            </aside>
          </div>
        </>
      )}
    </Page>
  );
}
