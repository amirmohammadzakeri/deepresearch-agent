// Human-in-the-loop tool UI for the pre-run clarification step.
//
// The research adapter yields a call to `ask_clarifications` (with the scoping
// questions as args) and the run pauses. This component renders a small form
// inline in the thread; submitting it (or skipping) supplies the tool result,
// which resumes the run and is read back by the adapter as `clarifications`.

import { useState, type FC } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

export const CLARIFY_TOOL_NAME = "ask_clarifications";

export type Clarification = { question: string; answer: string };
export type ClarifyToolResult = {
  skipped?: boolean;
  clarifications?: Clarification[];
};

type ClarifyArgs = { questions?: string[] };

type ClarifyToolProps = {
  args: ClarifyArgs;
  result?: ClarifyToolResult;
  addResult: (result: ClarifyToolResult) => void;
};

/** JSON schema for the tool's arguments (the model-facing contract). */
const clarifyParameters = {
  type: "object",
  properties: {
    questions: {
      type: "array",
      items: { type: "string" },
      description: "Short scoping questions to ask the user before researching.",
    },
  },
  required: ["questions"],
} as const;

export const ClarifyTool: FC<ClarifyToolProps> = ({ args, result, addResult }) => {
  const questions = Array.isArray(args?.questions)
    ? args.questions.filter((q) => typeof q === "string" && q.trim())
    : [];
  const [answers, setAnswers] = useState<string[]>(() => questions.map(() => ""));
  const [submitted, setSubmitted] = useState(false);

  // Already answered (re-rendered after addResult resumed the run).
  if (result) {
    const clarifications = Array.isArray(result.clarifications)
      ? result.clarifications
      : [];
    if (result.skipped || clarifications.length === 0) {
      return (
        <div className="my-1 rounded-xl border bg-muted/30 px-4 py-3 text-sm text-muted-foreground">
          Skipped guidance — starting the research.
        </div>
      );
    }
    return (
      <div className="my-1 flex flex-col gap-3 rounded-xl border bg-muted/30 px-4 py-3">
        <p className="text-sm font-medium">Research guidance</p>
        <dl className="flex flex-col gap-2.5">
          {clarifications.map((c, i) => (
            <div key={i} className="flex flex-col gap-0.5">
              <dt className="text-xs text-muted-foreground">{c.question}</dt>
              <dd className="text-sm">{c.answer}</dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }

  if (questions.length === 0) return null;

  const answeredCount = answers.filter((a) => a.trim()).length;
  const locked = submitted;

  const submit = () => {
    if (locked) return;
    setSubmitted(true);
    const clarifications = questions
      .map((question, i) => ({ question, answer: (answers[i] ?? "").trim() }))
      .filter((c) => c.answer);
    addResult(
      clarifications.length
        ? { skipped: false, clarifications }
        : { skipped: true, clarifications: [] },
    );
  };

  const skip = () => {
    if (locked) return;
    setSubmitted(true);
    addResult({ skipped: true, clarifications: [] });
  };

  return (
    <div
      data-slot="aui_clarify-tool"
      className="my-1 flex flex-col gap-4 rounded-xl border bg-muted/30 px-4 py-4"
    >
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium">
          A few questions to steer the research
        </p>
        <p className="text-xs text-muted-foreground">
          Answer any that matter — the report will be shaped by your replies.
          Or skip straight to researching.
        </p>
      </div>

      <div className="flex flex-col gap-3">
        {questions.map((question, i) => (
          <div key={i} className="flex flex-col gap-1.5">
            <label
              htmlFor={`clarify-q-${i}`}
              className="flex gap-1.5 text-sm leading-snug font-medium"
            >
              <span className="text-muted-foreground">{i + 1}.</span>
              <span>{question}</span>
            </label>
            <Textarea
              id={`clarify-q-${i}`}
              value={answers[i] ?? ""}
              disabled={locked}
              placeholder="Your answer…"
              onChange={(event) => {
                const value = event.target.value;
                setAnswers((prev) => {
                  const next = prev.slice();
                  next[i] = value;
                  return next;
                });
              }}
              className="min-h-9"
            />
          </div>
        ))}
      </div>

      <div className="flex items-center justify-between gap-3">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={locked}
          onClick={skip}
        >
          Skip
        </Button>
        <Button
          type="button"
          size="sm"
          disabled={locked || answeredCount === 0}
          onClick={submit}
          className={cn(answeredCount === 0 && "opacity-60")}
        >
          Start research
        </Button>
      </div>
    </div>
  );
};

/** Toolkit entry registering the human-in-the-loop clarification tool. */
export const clarifyToolkit = {
  [CLARIFY_TOOL_NAME]: {
    type: "human",
    description:
      "Ask the user a few clarifying questions whose answers guide the upcoming research.",
    parameters: clarifyParameters,
    render: ClarifyTool,
  },
} as const;
