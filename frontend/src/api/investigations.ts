import { call } from "./http";
import {
  InvestigationEvidenceSchema,
  InvestigationIndexSchema,
  InvestigationResponseSchema,
} from "./generated";
import type { Command, InvestigationResponse } from "./generated";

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
  list: () => call(root, InvestigationIndexSchema),
  start: (question: string, external: boolean) =>
    call(
      root,
      InvestigationResponseSchema,
      post({
        question,
        provider: external ? "openai" : "deterministic",
        fictional_prompt_approved: external,
      }),
    ),
  fromRequirement: (
    run_id: string,
    requirement_id: string,
    proposed_order_date?: string,
  ) =>
    call(
      root + "/from-requirement",
      InvestigationResponseSchema,
      post({ run_id, requirement_id, proposed_order_date }),
    ),
  case: (id: string) => call(path(id), InvestigationResponseSchema),
  command: (
    id: string,
    expected_revision: number,
    action: InvestigationCommand,
    item_code?: string,
    specification?: string,
  ) =>
    call(
      path(id) + "/commands",
      InvestigationResponseSchema,
      post({ expected_revision, action, item_code, specification }),
    ),
  evidence: (id: string, source: string) =>
    call(
      path(id) + "/evidence/" + encodeURIComponent(source),
      InvestigationEvidenceSchema,
    ),
};
