import { expect, test } from "vitest";
import type { Failure, RunKind } from "@/api/client";
import { failureText } from "./failure-text";

const say = (failure: Partial<Failure>, { action = "search", kept = true }: { action?: RunKind; kept?: boolean } = {}) =>
  failureText({ code: "internal", runId: null, ...failure }, action, kept);

test("a limit says whose it is and what would help", () => {
  const limit = { code: "limit_reached", scope: "user", needed: 5, left: 0 } as const;
  expect(say(limit)).toBe("You have used today's searches. You can still sort, switch views and update the ranking.");
  expect(say(limit, { kept: false })).toBe("You have used today's searches. You can search again tomorrow.");
  expect(say({ ...limit, left: 2 })).toBe("This search needs 5 city searches and you have 2 left today. Choose fewer cities.");
  expect(say(limit, { action: "rerank" })).toBe("You have updated the ranking as often as today allows. You can still sort and switch views.");
  expect(say({ ...limit, scope: "app", left: 2 })).toBe("The app has reached today's limit for everyone. Try again tomorrow.");
});

test("homes that are still there are only mentioned when there are some", () => {
  expect(say({ code: "source_unavailable" })).toContain("Your earlier homes are still here.");
  expect(say({ code: "source_unavailable" }, { kept: false })).not.toContain("homes");
  expect(say({ code: "paused" })).toBe("Searching is paused for now. Your homes are still here. Try again later.");
  expect(say({ code: "paused" }, { kept: false })).toBe("Searching is paused for now. Try again later.");
});

test("trouble on our side comes with a number when there is one", () => {
  expect(say({ code: "worker_lost", runId: "1a2b3c4d-0000-4000-8000-000000000000" })).toBe(
    "Something went wrong on our side. Try again. If it keeps happening, tell us this number: 1a2b3c4d.",
  );
  expect(say({ code: "internal" })).toBe("Something went wrong on our side. Try again.");
});

test("a run that could not start says what it was", () => {
  expect(say({ code: "not_started" })).toBe(
    "We are busy right now and could not start your search. It did not use any of today's searches. Try again in a few minutes.",
  );
  expect(say({ code: "not_started" }, { action: "rerank" })).toBe("We are busy right now and could not update the ranking. Try again in a few minutes.");
});

test("the assistant speaks of messages, not of searches", () => {
  const chat = { action: "chat" } as const;
  expect(say({ code: "limit_reached", scope: "user", needed: 1, left: 0 }, chat)).toBe(
    "You have sent as many messages as today allows. The search form still works, and you can write again tomorrow.",
  );
  expect(say({ code: "limit_reached", scope: "app" }, chat)).toBe("The app has reached today's limit for everyone. Try again tomorrow.");
  expect(say({ code: "cancelled" }, chat)).toBe("Stopped.");
  expect(say({ code: "worker_lost" }, chat)).toBe("Something went wrong on our side. Try again.");
});
