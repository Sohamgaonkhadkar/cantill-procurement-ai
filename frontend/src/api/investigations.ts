import { call } from "./http";
import {
  InvestigationEvidenceSchema,
  InvestigationIndexSchema,
  InvestigationResponseSchema,
  QuotationDraftSchema,
  QuotationReviewResultSchema,
} from "./generated";
import type {
  Command,
  InvestigationResponse,
  ReviewedQuotation,
  StartRequirement,
} from "./generated";

export type Investigation = InvestigationResponse;
export type InvestigationCommand = Command["action"];

const root = "/api/investigations";
const path = (id: string) => root + "/" + encodeURIComponent(id);
const post = (body: unknown) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const investigations = {
  list: (offset = 0) =>
    call(`${root}?offset=${offset}`, InvestigationIndexSchema),
  start: (question: string) =>
    call(root, InvestigationResponseSchema, post({ question })),
  fromRequirement: (body: StartRequirement) =>
    call(root + "/from-requirement", InvestigationResponseSchema, post(body)),
  uploadQuotation: (file: File) => {
    const body = new FormData();
    body.set("file", file);
    return call(root + "/quotation-drafts", QuotationDraftSchema, {
      method: "POST",
      body,
    });
  },
  reviewQuotation: (draftId: string, body: ReviewedQuotation) =>
    call(
      root + "/quotation-drafts/" + encodeURIComponent(draftId) + "/review",
      QuotationReviewResultSchema,
      post(body),
    ),
  case: (id: string) => call(path(id), InvestigationResponseSchema),
  command: (
    id: string,
    expected_revision: number,
    action: InvestigationCommand,
    item_code?: string,
    specification?: string,
    field_name?: string,
    delivery_date?: string,
  ) =>
    call(
      path(id) + "/commands",
      InvestigationResponseSchema,
      post({
        expected_revision,
        action,
        item_code,
        specification,
        field_name,
        delivery_date,
      }),
    ),
  evidence: (id: string, source: string) =>
    call(
      path(id) + "/evidence/" + encodeURIComponent(source),
      InvestigationEvidenceSchema,
    ),
};
