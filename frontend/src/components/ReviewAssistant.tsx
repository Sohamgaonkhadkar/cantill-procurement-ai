import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type ChatResponse } from "@/api";
import { Button, ErrorBlock } from "@/components/ui";

type Props =
  | { scope: "policy"; onReviewProposal?: (source: string) => void }
  | { scope: "decision"; runId: string; requirementId: string };

export function ReviewAssistant(props: Props) {
  const policy = props.scope === "policy";
  const [input, setInput] = useState("");
  const [acknowledged, setAcknowledged] = useState(false);
  const [chat, setChat] = useState<ChatResponse | null>(null);
  const ai = useQuery({
    queryKey: ["ai-status"],
    queryFn: api.aiStatus,
    enabled: policy,
  });
  const send = useMutation({
    mutationFn: (message: string) =>
      api.chat(message, chat?.session_id, {
        scope: props.scope,
        request_id: crypto.randomUUID(),
        expected_revision: chat?.revision ?? 0,
        demo_data_acknowledged: policy && acknowledged,
        ...(props.scope === "decision"
          ? { run_id: props.runId, requirement_id: props.requirementId }
          : {}),
      }),
    onSuccess: (result) => {
      setChat(result);
      setInput("");
    },
  });
  const title = policy ? "Policy assistant" : "Decision assistant";
  const label = policy ? "Ask about policy" : "Ask about this decision";
  const proposal = chat?.state.policy_proposal_text;

  return (
    <section
      className="surface-dark space-y-4 p-5"
      aria-label={title}
      id={policy ? "policy-assistant" : undefined}
    >
      <h2 className="font-display text-xl">{title}</h2>
      <p className="text-sm text-lavender">
        {policy
          ? "Ask about a rule, an effective date, or a comparison between two versions."
          : "Ask about the selected requirement’s route, valuation or contract evidence."}
      </p>
      <div className="space-y-3" aria-live="polite">
        {chat?.messages.map((message, index) => (
          <div
            key={index}
            className={
              message.role === "user" ? "chat-message user" : "chat-message"
            }
          >
            <span className="eyebrow">{String(message.role)}</span>
            <p className="mt-2 whitespace-pre-wrap">
              {String(message.content)}
            </p>
          </div>
        ))}
        {chat?.citations?.length ? (
          <div className="source-cards">
            {chat.citations.map((source) => (
              <details key={source.id}>
                <summary>{source.title}</summary>
                <p className="whitespace-pre-wrap break-all">
                  {source.excerpt}
                </p>
              </details>
            ))}
          </div>
        ) : null}
      </div>
      {props.scope === "policy" &&
      props.onReviewProposal &&
      typeof proposal === "string" ? (
        <Button
          type="button"
          onClick={() => props.onReviewProposal?.(proposal)}
        >
          Review policy proposal
        </Button>
      ) : null}
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (input.trim() && !send.isPending) send.mutate(input.trim());
        }}
      >
        <label className="field">
          {label}
          <textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            maxLength={4000}
            rows={3}
            placeholder={
              policy
                ? "When is a contract-based purchase order selected?"
                : "Why was a contract not selected?"
            }
          />
        </label>
        {policy && ai.data?.external_eligible ? (
          <label className="check-field">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(event) => setAcknowledged(event.target.checked)}
            />
            Allow Gemini to process this fictional demo question.
          </label>
        ) : null}
        <Button
          type="submit"
          disabled={!input.trim() || send.isPending}
          busy={send.isPending}
        >
          Ask
        </Button>
      </form>
      {send.error ? <ErrorBlock error={send.error} /> : null}
    </section>
  );
}
