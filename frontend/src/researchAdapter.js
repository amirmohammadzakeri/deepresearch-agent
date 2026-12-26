// Bridges the deep-research backend's custom SSE protocol to assistant-ui's
// `ChatModelAdapter` interface (used by `useLocalRuntime`).
//
// The adapter drives a small conversation instead of a single turn:
//   1. User asks a research question.
//   2. The agent asks a few clarifying questions (`POST /api/clarify`) and
//      yields them as a human-in-the-loop tool call (`ask_clarifications`).
//      The run pauses until the user fills in the rendered form.
//   3. The form supplies the tool result (`addResult`); the runtime resumes,
//      calls the adapter again, and the answers are read back as guidance.
//   4. The run starts (`POST /api/research`) and streams progress + the final
//      report over SSE; the report is yielded back.
//
// Every backend event is forwarded to `onEvent` so the surrounding UI can keep
// the progress timeline and sources panel in sync.

import { createResearch, eventStreamUrl, requestClarifications } from "./api.js";
import { platformStore } from "./platformStore.js";
import { CLARIFY_TOOL_NAME } from "./components/clarify-tool.aui";

const TERMINAL = new Set(["done", "error"]);

/** A minimal async queue that turns EventSource callbacks into an async iterable. */
function createEventQueue() {
  const items = [];
  const waiters = [];
  let closed = false;

  return {
    push(item) {
      if (closed) return;
      const waiter = waiters.shift();
      if (waiter) waiter({ value: item, done: false });
      else items.push(item);
    },
    close() {
      if (closed) return;
      closed = true;
      let waiter;
      while ((waiter = waiters.shift())) waiter({ value: undefined, done: true });
    },
    [Symbol.asyncIterator]() {
      return {
        next() {
          if (items.length) return Promise.resolve({ value: items.shift(), done: false });
          if (closed) return Promise.resolve({ value: undefined, done: true });
          return new Promise((resolve) => waiters.push(resolve));
        },
        return() {
          closed = true;
          return Promise.resolve({ value: undefined, done: true });
        },
      };
    },
  };
}

/** The plain text of a message, joined across its text parts. */
function textOf(message) {
  const parts = Array.isArray(message?.content) ? message.content : [];
  return parts
    .filter((part) => part.type === "text")
    .map((part) => part.text)
    .join("\n")
    .trim();
}

function lastUserIndex(messages) {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === "user") return i;
  }
  return -1;
}

/** The last user message's text. */
function lastUserText(messages) {
  const i = lastUserIndex(messages);
  return i === -1 ? "" : textOf(messages[i]);
}

/** The `ask_clarifications` call on the assistant message being generated. */
function findClarifyCall(message) {
  const parts = Array.isArray(message?.content) ? message.content : [];
  return (
    parts.find(
      (part) => part.type === "tool-call" && part.toolName === CLARIFY_TOOL_NAME,
    ) ?? null
  );
}

/** Turn the tool result supplied by the clarification form into `clarifications`. */
function normalizeClarifications(result) {
  if (!result || typeof result !== "object" || result.skipped) return [];
  const list = Array.isArray(result.clarifications) ? result.clarifications : [];
  return list
    .map((c) => ({
      question: String(c?.question ?? "").trim(),
      answer: String(c?.answer ?? "").trim(),
    }))
    .filter((c) => c.answer);
}

/**
 * Run one research run to completion, streaming its events to `onEvent` and
 * yielding the final report as assistant-ui content.
 */
async function* streamResearch({ query, clarifications, onEvent, abortSignal }) {
  onEvent({ type: "run_reset", query, clarifications });

  let runId;
  try {
    const created = await createResearch(query, clarifications, platformStore.get().projectId);
    runId = created.run_id;
  } catch (err) {
    onEvent({ type: "error", message: err?.message || "Failed to start research" });
    throw err;
  }
  onEvent({ type: "run_connected", runId });

  const queue = createEventQueue();
  let source = null;
  const closeSource = () => {
    try {
      source?.close();
    } catch {
      /* already closed */
    }
  };

  try {
    source = new EventSource(eventStreamUrl(runId));
    source.onmessage = (msg) => {
      let event;
      try {
        event = JSON.parse(msg.data);
      } catch {
        return;
      }
      onEvent(event);
      queue.push(event);
      if (TERMINAL.has(event.type)) {
        closeSource();
        queue.close();
      }
    };
  } catch (err) {
    onEvent({ type: "error", message: "Event stream failed to open" });
    throw err;
  }

  const onAbort = () => {
    closeSource();
    queue.close();
  };
  abortSignal.addEventListener("abort", onAbort);

  let report = "";
  let failure = null;
  try {
    for await (const event of queue) {
      if (event.type === "report") report = event.markdown || "";
      else if (event.type === "error") failure = event.message || "Research failed";
    }
  } finally {
    closeSource();
    abortSignal.removeEventListener("abort", onAbort);
  }

  if (abortSignal.aborted) return;
  if (failure) throw new Error(failure);
  if (report) {
    yield { content: [{ type: "text", text: report }] };
  }
}

/** The paused tool-call content the runtime shows until the user answers. */
function clarifyToolCall(questions, toolCallId) {
  const args = { questions };
  return {
    type: "tool-call",
    toolCallId: toolCallId || `clarify-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    toolName: CLARIFY_TOOL_NAME,
    args,
    argsText: JSON.stringify(args),
  };
}

/**
 * @param {(event: object) => void} onEvent Called for every lifecycle + backend event.
 * @returns {{ run: (options: object) => AsyncGenerator<object, void> }}
 */
export function createResearchAdapter(onEvent) {
  return {
    async *run({ messages, abortSignal, unstable_getMessage }) {
      // The assistant message being generated. On a resumed turn it already
      // holds the `ask_clarifications` call (with the user's answers as its
      // result); `messages` only carries the turns before it.
      const pending = findClarifyCall(unstable_getMessage?.());
      const query = lastUserText(messages);

      // Resumed (or re-rendered) clarification turn.
      if (pending) {
        if (pending.result === undefined) {
          // Still waiting on the user: re-emit the call so the form shows.
          const questions = pending.args?.questions ?? [];
          onEvent({ type: "clarifying", query, questions });
          yield {
            content: [pending],
            status: { type: "requires-action", reason: "tool-calls" },
          };
          return;
        }
        const clarifications = normalizeClarifications(pending.result);
        yield* streamResearch({ query, clarifications, onEvent, abortSignal });
        return;
      }

      // A fresh question: ask the agent for scoping questions first.
      if (!query) return;

      onEvent({ type: "clarify_start", query });
      let questions = [];
      try {
        const res = await requestClarifications(query);
        questions = Array.isArray(res?.questions) ? res.questions : [];
      } catch {
        questions = [];
      }
      if (abortSignal.aborted) return;

      if (questions.length) {
        onEvent({ type: "clarifying", query, questions });
        yield {
          content: [clarifyToolCall(questions)],
          status: { type: "requires-action", reason: "tool-calls" },
        };
        return;
      }

      // Nothing to clarify: start the research immediately.
      yield* streamResearch({ query, clarifications: [], onEvent, abortSignal });
    },
  };
}
