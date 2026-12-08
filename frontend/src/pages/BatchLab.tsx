import { useEffect, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type RunResponse } from "@/api";
import type { IntakeDraft } from "@/api/generated";
import { usePolicies } from "@/api/hooks";
import { useAuth } from "@/auth";
import {
  Page,
  RunPicker,
  useRunSelection,
  Json,
  RequirementsTable,
} from "@/components/Workflow";
import { Button, ErrorBlock, LoadingBlock, RouteTag } from "@/components/ui";
import { IndustrialImage } from "@/components/media/IndustrialImage";
import { VISUALS } from "@/components/media/assets";
import { parseCsv, downloadBlob } from "@/lib/csv";
import { DemoSandbox } from "@/components/DemoSandbox";
export const INPUT_HEADERS = [
  "pr_no",
  "pr_line",
  "created_at",
  "requester",
  "department",
  "plant",
  "item_code",
  "description",
  "quantity",
  "uom",
  "estimated_unit_price",
  "need_by_date",
  "urgency",
];
export const OUTPUT_HEADERS = [
  "pr_no",
  "pr_line",
  "resolved_item_code",
  "group_id",
  "po_id",
  "decision",
  "route",
  "supplier_id",
  "unit_price",
  "group_value_inr",
  "suggested_supplier_ids",
  "policy_version",
  "reason",
];
export default function BatchLab() {
  const { identity } = useAuth();
  const requester = identity?.role === "requester";
  const selection = useRunSelection();
  const location = useLocation();
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const policies = usePolicies();
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState<IntakeDraft | null>(null);
  const [draftPage, setDraftPage] = useState(0);
  const [narrative, setNarrative] = useState(() =>
    typeof location.state?.narrative === "string"
      ? location.state.narrative
      : "",
  );
  const [acknowledged, setAcknowledged] = useState(false);
  const ai = useQuery({ queryKey: ["ai-status"], queryFn: api.aiStatus });
  const [preview, setPreview] = useState<string[][]>([]);
  const [fileError, setFileError] = useState<unknown>(null);
  const [version, setVersion] = useState("");
  const [policyMode, setPolicyMode] = useState<"pinned" | "calendar">(
    "calendar",
  );
  const [local, setLocal] = useState<RunResponse | null>(null);
  const [other, setOther] = useState("");
  const [page, setPage] = useState(0);
  const existing = useQuery({
    queryKey: ["run", selection.runId],
    queryFn: () => api.run(selection.runId),
    enabled: !!selection.runId,
  });
  const run = local?.id === selection.runId ? local : existing.data;
  const process = useMutation({
    mutationFn: () =>
      draft
        ? api.processIntake({
            rows: draft.rows.map((entry) => entry.row),
            policy_version: version || null,
            policy_mode: policyMode,
          })
        : api.processBatch(file!, version, policyMode),
    onSuccess: (r) => {
      setLocal(r);
      selection.setRunId(r.id);
      setPage(0);
      comparison.reset();
      void qc.invalidateQueries();
    },
  });
  const replay = useMutation({ mutationFn: api.replay });
  const download = useMutation({
    mutationFn: api.exportRun,
    onSuccess: (blob, runId) => downloadBlob(blob, `${runId}.csv`),
  });
  const comparison = useMutation({
    mutationFn: async () => {
      const right = await api.run(other);
      if (right.input_hash !== run!.input_hash)
        throw new Error(
          "Choose two runs with identical input hashes for a policy comparison.",
        );
      return api.compare(run!.id, other);
    },
  });
  useEffect(() => {
    replay.reset();
    comparison.reset();
    download.reset();
    setPage(0);
  }, [selection.runId]);
  const extraction = useMutation({
    mutationFn: async (input: File | string) => {
      if (typeof input === "string") {
        return {
          draft: await api.draftIntake({
            text: input,
            request_id: crypto.randomUUID(),
            fictional_acknowledged: acknowledged,
          }),
        };
      }
      if (input.size > 4_000_000) throw new Error("Choose a file up to 4 MB.");
      if (input.name.toLowerCase().endsWith(".csv")) {
        try {
          const parsed = parseCsv((await input.text()).replace(/^\uFEFF/, ""));
          const header = parsed[0];
          if (
            header &&
            parsed.length > 1 &&
            new Set(header).size === header.length &&
            INPUT_HEADERS.every((name) => header.includes(name)) &&
            parsed.every((line) => line.length === header.length)
          ) {
            return { file: input, preview: parsed.slice(0, 6) };
          }
        } catch {
          // The intake reader can recover headers and alternate delimiters.
        }
      }
      return { draft: await api.extractIntake(input) };
    },
    onSuccess: (result) => {
      setDraft(result.draft ?? null);
      setFile(result.file ?? null);
      setPreview(result.preview ?? []);
      setDraftPage(0);
    },
    onError: setFileError,
  });
  function load(input?: File | string) {
    if (!input) return;
    setFile(null);
    setDraft(null);
    setFileError(null);
    setPreview([]);
    process.reset();
    extraction.mutate(input);
  }
  function updateDraft(index: number, field: string, value: string) {
    setDraft(
      (current) =>
        current && {
          ...current,
          rows: current.rows.map((entry, rowIndex) =>
            rowIndex === index
              ? { ...entry, row: { ...entry.row, [field]: value } }
              : entry,
          ),
        },
    );
  }
  function addRow() {
    const now = new Date();
    const date = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Kolkata",
    }).format(now);
    const row = Object.fromEntries(INPUT_HEADERS.map((field) => [field, ""]));
    row.pr_no =
      draft?.rows[0]?.row.pr_no ||
      "PR-MANUAL-" + crypto.randomUUID().slice(0, 12).toUpperCase();
    row.pr_line = String(
      1 +
        Math.max(
          0,
          ...(draft?.rows.map((entry) => Number(entry.row.pr_line) || 0) ?? []),
        ),
    );
    row.created_at = date;
    row.urgency = "Normal";
    setFile(null);
    setPreview([]);
    setFileError(null);
    process.reset();
    const entries = [...(draft?.rows ?? []), { row, source: "Manual entry" }];
    setDraft({
      ...draft,
      rows: entries,
      issues: [],
      warnings: draft?.warnings ?? [],
      mode: draft?.mode ?? "manual",
    });
    setDraftPage(Math.floor((entries.length - 1) / 20) * 20);
  }
  return (
    <Page
      eyebrow="REQUEST STUDIO"
      title="Review and process request lines"
      lede="Upload a file or describe several items. Review the extracted rows before creating a processing run."
    >
      <DemoSandbox />
      <div className="batch-upload-layout">
        <section className="surface-dark p-6">
          <label className="field">
            Request file
            <input
              aria-label="Request file"
              type="file"
              disabled={extraction.isPending || process.isPending}
              onChange={(e) => load(e.target.files?.[0])}
            />
          </label>
          <p className="text-sm text-lavender">
            CSV, TSV, Excel XLSX, JSON, Word DOCX, plain text and text-based
            PDF. Up to 4 MB.
          </p>
          <details
            className="json-details"
            open={params.get("method") === "text" || undefined}
          >
            <summary>Describe several items</summary>
            <label className="field mt-3">
              Item details
              <textarea
                rows={4}
                maxLength={16000}
                value={narrative}
                onChange={(e) => setNarrative(e.target.value)}
                placeholder="Enter one item per line with its quantity, plant and need-by date."
              />
            </label>
            {ai.data?.external_eligible ? (
              <label className="check-field">
                <input
                  type="checkbox"
                  checked={acknowledged}
                  onChange={(e) => setAcknowledged(e.target.checked)}
                />
                Allow model-assisted extraction for this fictional text.
              </label>
            ) : null}
            <Button
              disabled={
                !narrative.trim() || process.isPending || extraction.isPending
              }
              busy={extraction.isPending}
              onClick={() => load(narrative)}
            >
              Extract items
            </Button>
          </details>
          {!requester ? (
            <>
              <label className="field">
                Processing mode
                <select
                  aria-label="Batch processing mode"
                  value={policyMode}
                  onChange={(e) =>
                    setPolicyMode(e.target.value as "pinned" | "calendar")
                  }
                >
                  <option value="pinned">
                    Historical: pin selected policy
                  </option>
                  <option value="calendar">
                    Run 2: dated calendar through selected amendment
                  </option>
                </select>
              </label>
              <p className="text-sm text-lavender">
                Calendar mode keeps earlier effective policies for older PRs.
                Pinned mode never applies a policy before its effective date.
                Choose automatic dated selection to use the full active
                calendar.
              </p>
              <label className="field">
                Policy version
                <select
                  aria-label="Batch policy version"
                  value={version}
                  onChange={(e) => setVersion(e.target.value)}
                >
                  <option value="">Automatic dated selection</option>
                  {policies.data?.items
                    .filter(
                      (p) => p.status !== "draft" && p.status !== "approved",
                    )
                    .map((p) => (
                      <option key={p.version}>{p.version}</option>
                    ))}
                </select>
              </label>
            </>
          ) : null}
          {!draft ? (
            <Button
              variant="lime"
              disabled={!file || extraction.isPending}
              busy={process.isPending}
              onClick={() => process.mutate()}
            >
              Process batch
            </Button>
          ) : null}
          <Button
            className="ml-3"
            onClick={() =>
              downloadBlob(
                new Blob([INPUT_HEADERS.join(",") + "\n"], {
                  type: "text/csv",
                }),
                "pr-template.csv",
              )
            }
          >
            Download input template
          </Button>
          {!file && !draft ? (
            <Button
              className="ml-3"
              disabled={extraction.isPending}
              onClick={addRow}
            >
              Enter a row manually
            </Button>
          ) : null}
          {extraction.isPending ? (
            <p role="status">Extracting request lines…</p>
          ) : null}
          {fileError ? (
            <>
              <ErrorBlock error={fileError} />
              <p className="text-sm text-lavender">
                You can paste the source text above or enter the rows manually.
              </p>
            </>
          ) : null}
          {!draft && process.error ? (
            <ErrorBlock error={process.error} />
          ) : null}
          <Json label="Required input headers" value={INPUT_HEADERS} />
          {preview.length ? (
            <details className="json-details">
              <summary>CSV preview (first five data rows)</summary>
              <div
                className="evidence-table-wrap evidence-body"
                role="region"
                aria-label="Scrollable CSV preview"
                tabIndex={0}
              >
                <table
                  className="evidence-table"
                  aria-label="CSV input preview"
                >
                  <thead>
                    <tr>
                      {preview[0].map((header) => (
                        <th key={header} scope="col">
                          {header}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.slice(1).map((row, rowIndex) => (
                      <tr key={rowIndex}>
                        {row.map((cell, columnIndex) => (
                          <td key={preview[0][columnIndex]}>{cell}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          ) : null}
        </section>
        <IndustrialImage
          className="h-full min-h-[260px] w-full"
          asset={VISUALS.gears}
          grade="violet"
        />
      </div>
      {draft ? (
        <section
          className="surface-dark space-y-3 p-5"
          aria-label="Review extracted rows"
        >
          <h2 className="font-display text-2xl">
            Review {draft.rows.length} extracted lines
          </h2>
          <p className="text-sm text-lavender">
            Extraction mode {draft.mode}. Edit any field before processing the
            batch.
          </p>
          {draft.warnings.map((warning) => (
            <p className="text-sm text-lavender" key={warning}>
              {warning}
            </p>
          ))}
          {draft.issues.length ? (
            <details className="json-details">
              <summary>
                {draft.issues.length} lines flagged during extraction
              </summary>
              {draft.issues.map((issue) => (
                <p key={issue.line}>
                  Row {issue.line} · {issue.messages.join(", ")}
                </p>
              ))}
            </details>
          ) : null}
          {draft.rows.slice(draftPage, draftPage + 20).map((entry, index) => {
            const rowIndex = draftPage + index;
            return (
              <details
                key={rowIndex}
                className="json-details"
                open={draft.rows.length <= 3 || undefined}
              >
                <summary>
                  Row {rowIndex + 1} ·{" "}
                  {entry.row.description ||
                    entry.row.item_code ||
                    "Item details missing"}{" "}
                  · {entry.source}
                </summary>
                <div className="grid gap-3 p-3 sm:grid-cols-2 lg:grid-cols-3">
                  {INPUT_HEADERS.map((field) => (
                    <label className="field" key={field}>
                      {field.replace(/_/g, " ")}
                      <input
                        value={entry.row[field] ?? ""}
                        maxLength={2000}
                        disabled={process.isPending}
                        onChange={(e) =>
                          updateDraft(rowIndex, field, e.target.value)
                        }
                      />
                    </label>
                  ))}
                </div>
                <Button
                  className="m-3"
                  disabled={process.isPending || draft.rows.length === 1}
                  onClick={() => {
                    setDraft({
                      ...draft,
                      issues: [],
                      rows: draft.rows.filter((_, item) => item !== rowIndex),
                    });
                    if (draft.rows.length - 1 <= draftPage)
                      setDraftPage(Math.max(0, draftPage - 20));
                  }}
                >
                  Remove row {rowIndex + 1}
                </Button>
              </details>
            );
          })}
          <div className="toolbar">
            <Button
              disabled={!draftPage}
              onClick={() => setDraftPage(draftPage - 20)}
            >
              Previous lines
            </Button>
            <Button
              disabled={draftPage + 20 >= draft.rows.length}
              onClick={() => setDraftPage(draftPage + 20)}
            >
              Next lines
            </Button>
            <Button
              disabled={process.isPending || draft.rows.length >= 2000}
              onClick={addRow}
            >
              Add row
            </Button>
            <Button
              variant="lime"
              busy={process.isPending}
              onClick={() => process.mutate()}
            >
              Process reviewed lines
            </Button>
          </div>
          {process.error ? <ErrorBlock error={process.error} /> : null}
        </section>
      ) : null}
      <RunPicker selection={selection} />
      {existing.error ? (
        <ErrorBlock error={existing.error} />
      ) : !run ? (
        selection.runId ? (
          <LoadingBlock label="Reading stored run" />
        ) : (
          <p className="surface-dark p-6">
            No run selected. Process request lines or select a stored run above.
          </p>
        )
      ) : (
        <>
          <div className="toolbar">
            <span className="num break-all">{run.id}</span>
            <Button
              busy={download.isPending}
              onClick={() => download.mutate(run.id)}
            >
              {requester ? "Export request results" : "Export exact CSV"}
            </Button>
            {!requester ? (
              <Button
                busy={replay.isPending}
                onClick={() => replay.mutate(run.id)}
              >
                Replay snapshot
              </Button>
            ) : null}
          </div>
          {download.error ? <ErrorBlock error={download.error} /> : null}
          {replay.error ? (
            <ErrorBlock error={replay.error} />
          ) : replay.data ? (
            <p
              role="status"
              className={replay.data.matches ? "text-mint" : "text-coral"}
            >
              Replay{" "}
              {replay.data.matches
                ? "matches original output"
                : "differs from original output"}{" "}
              · {replay.data.output_hash}
            </p>
          ) : null}
          <div className="toolbar">
            {Object.entries(run.counts).map(([route, count]) => (
              <span key={route}>
                <RouteTag route={route} /> <span className="num">{count}</span>
              </span>
            ))}
          </div>
          <p>
            {run.rows.length} output lines · {run.requirements.length}{" "}
            requirements · {run.issues.length} invalid lines. Planned orders
            have not been approved.
          </p>
          <Json value={run.issues} label="All validation issues" />
          <div className="paper-texture table-wrap">
            <table>
              <thead>
                <tr>
                  {OUTPUT_HEADERS.map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {run.rows.slice(page * 25, (page + 1) * 25).map((r, i) => (
                  <tr key={i}>
                    {OUTPUT_HEADERS.map((h) => (
                      <td key={h} className="num">
                        {String(r[h] ?? "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pagination">
            <span>
              Lines {page * 25 + 1}–{Math.min((page + 1) * 25, run.rows.length)}{" "}
              of {run.rows.length}
            </span>
            <Button disabled={!page} onClick={() => setPage(page - 1)}>
              Previous lines
            </Button>
            <Button
              disabled={(page + 1) * 25 >= run.rows.length}
              onClick={() => setPage(page + 1)}
            >
              Next lines
            </Button>
          </div>
          {!requester ? (
            <Json
              value={{
                input_hash: run.input_hash,
                output_hash: run.output_hash,
                data_hash: run.data_hash,
                policy_hash: run.policy_hash,
              }}
              label="Snapshot hashes"
            />
          ) : null}
          <details>
            <summary>
              {requester
                ? "Request outcomes"
                : "Requirements and decision traces"}
            </summary>
            <RequirementsTable items={run.requirements} runId={run.id} />
          </details>
          {!requester ? (
            <section className="surface-dark p-5">
              <h2 className="font-display text-xl">
                Before / after comparison
              </h2>
              <label className="field">
                Compare with run ID
                <input
                  aria-label="Compare with run ID"
                  value={other}
                  onChange={(e) => setOther(e.target.value)}
                  placeholder="RUN-…"
                />
              </label>
              <Button
                disabled={!other || other === run.id}
                busy={comparison.isPending}
                onClick={() => comparison.mutate()}
              >
                Compare runs
              </Button>
              {comparison.error ? (
                <ErrorBlock error={comparison.error} />
              ) : comparison.data ? (
                <>
                  <p className="mt-4" role="status">
                    {comparison.data.affected_lines} affected lines ·{" "}
                    {comparison.data.explanation_changes} explanation changes
                  </p>
                  <Json
                    value={comparison.data.changes}
                    label="Exact before / after values"
                  />
                </>
              ) : null}
            </section>
          ) : null}
        </>
      )}
    </Page>
  );
}
