import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import type { QuotationDraft, ReviewedQuotation } from "@/api/generated";
import { investigations } from "@/api/investigations";
import { Button, ErrorBlock } from "@/components/ui";

const fields = [
  ["quote_id", "Quotation identifier", "text"],
  ["revision", "Revision", "number"],
  ["supplier_id", "Supplier ID", "text"],
  ["item_code", "Catalog item code", "text"],
  ["quantity", "Offered quantity", "text"],
  ["unit", "Unit of measure", "text"],
  ["currency", "Currency code", "text"],
  ["unit_price", "Unit price", "text"],
  ["issued", "Issue date", "date"],
  ["validity", "Expiry date", "date"],
  ["delivery", "Delivery date", "date"],
] as const;

export function QuotationReview() {
  const [file, setFile] = useState<File>();
  const upload = useMutation({ mutationFn: investigations.uploadQuotation });
  return (
    <details className="surface-dark space-y-4 p-5">
      <summary className="font-semibold">Review a supplier quotation</summary>
      <form
        className="toolbar items-end pt-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (file) upload.mutate(file);
        }}
      >
        <label className="field">
          Quotation document
          <input
            type="file"
            accept=".txt,.json,.pdf"
            onChange={(event) => setFile(event.target.files?.[0])}
          />
        </label>
        <Button type="submit" disabled={!file} busy={upload.isPending}>
          Extract quotation draft
        </Button>
        {upload.error ? <ErrorBlock error={upload.error} /> : null}
      </form>
      {upload.data ? (
        <DraftReview key={upload.data.id} draft={upload.data} />
      ) : null}
    </details>
  );
}

function DraftReview({ draft }: { draft: QuotationDraft }) {
  const [error, setError] = useState("");
  const review = useMutation({
    mutationFn: (body: ReviewedQuotation) =>
      investigations.reviewQuotation(draft.id, body),
  });
  if (review.isSuccess)
    return <p role="status">Quotation evidence approved.</p>;

  return (
    <form
      className="space-y-4 border-t border-lavender/20 pt-4"
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const value = (key: string) => String(form.get(key) ?? "").trim();
        let specifications: Record<string, string>;
        try {
          specifications = JSON.parse(value("specifications") || "{}");
          if (
            !specifications ||
            typeof specifications !== "object" ||
            Array.isArray(specifications) ||
            Object.values(specifications).some(
              (entry) => typeof entry !== "string",
            )
          )
            throw new Error();
        } catch {
          setError("Enter specifications as a JSON object with text values.");
          return;
        }
        setError("");
        review.mutate({
          quote_id: value("quote_id"),
          supplier_id: value("supplier_id"),
          item_code: value("item_code"),
          revision: Number(value("revision")),
          currency: value("currency").toUpperCase(),
          unit: value("unit").toUpperCase(),
          quantity: value("quantity"),
          unit_price: value("unit_price"),
          issued: value("issued"),
          validity: value("validity"),
          delivery: value("delivery") || null,
          confirmed: form.has("confirmed"),
          reason: value("reason"),
          specifications,
        });
      }}
    >
      <h2 className="font-semibold">Check the extracted terms</h2>
      <p className="text-sm text-lavender">{draft.filename}</p>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {fields.map(([key, label, type]) => (
          <label className="field" key={key}>
            {label}
            <input
              name={key}
              type={type}
              required={key !== "delivery"}
              defaultValue={draft.candidate[key] ?? ""}
            />
            {draft.excerpts[key] ? (
              <span className="text-xs text-lavender">
                {draft.excerpts[key]}
              </span>
            ) : null}
          </label>
        ))}
      </div>
      <label className="check-field">
        <input
          type="checkbox"
          name="confirmed"
          defaultChecked={draft.candidate.confirmed === "true"}
        />
        The supplier confirmed delivery on this date.
      </label>
      <label className="field">
        Technical specifications (JSON)
        <input name="specifications" placeholder='{"pressure rating":"PN40"}' />
      </label>
      <label className="field">
        Review reason
        <textarea
          name="reason"
          required
          minLength={10}
          maxLength={1000}
          rows={2}
        />
      </label>
      <Button type="submit" variant="lime" busy={review.isPending}>
        Approve quotation evidence
      </Button>
      {error ? <p role="alert">{error}</p> : null}
      {review.error ? <ErrorBlock error={review.error} /> : null}
    </form>
  );
}
