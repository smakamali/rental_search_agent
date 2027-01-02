import type { Failure, RunKind } from "@/api/client";

/** For the assistant, where it differs from a search. */
function chatText(code: Failure["code"], scope: Failure["scope"]): string | undefined {
  if (code === "limit_reached" && scope !== "app") return "You have sent as many messages as today allows. The search form still works, and you can write again tomorrow.";
  if (code === "assistant_unavailable") return "The assistant could not answer. Your message is back in the box. Try again in a moment.";
  if (code === "paused") return "The assistant is paused for now. Try again later.";
  if (code === "cancelled") return "Stopped.";
  if (code === "stale") return "This search changed in another tab. You are now seeing the latest version. Check it and send your message again.";
  if (code === "busy") return "This search is being changed in another tab. Your message is back in the box. Send it when that is done.";
  if (code === "not_started") return "We are busy right now and the assistant could not start. Your message is back in the box. Try again in a few minutes.";
  if (code === "connection_lost") return "We lost the connection. The assistant may still be working. Reload the page to check.";
}

/** What went wrong and what to do about it. `kept` says whether earlier homes are on screen. */
export function failureText({ code, runId, scope, needed, left }: Failure, action: RunKind, kept: boolean): string {
  if (action === "chat") {
    const text = chatText(code, scope);
    if (text) return text;
  }
  switch (code) {
    case "source_unavailable":
      return `We could not reach the listing source. ${kept ? "Your earlier homes are still here. " : ""}Try again in a few minutes.`;
    case "limit_reached":
      if (scope === "app") return "The app has reached today's limit for everyone. Try again tomorrow.";
      if (action === "rerank") return "You have updated the ranking as often as today allows. You can still sort and switch views.";
      if (left) return `This search needs ${needed} city searches and you have ${left} left today. Choose fewer cities.`;
      return `You have used today's searches. ${kept ? "You can still sort, switch views and update the ranking." : "You can search again tomorrow."}`;
    case "stale":
      return "This search changed in another tab. You are now seeing the latest version. Check it and try again.";
    case "paused":
      return `Searching is paused for now. ${kept ? "Your homes are still here. " : ""}Try again later.`;
    case "cancelled":
      return "Search stopped.";
    case "not_started":
      return action === "rerank"
        ? "We are busy right now and could not update the ranking. Try again in a few minutes."
        : "We are busy right now and could not start your search. It did not use any of today's searches. Try again in a few minutes.";
    case "connection_lost":
      return "We lost the connection. Your search may still be running. Reload the page to check.";
    case "signed_out":
      return "You are signed out. Reload the page to sign in again.";
    default:
      return `Something went wrong on our side. Try again.${runId ? ` If it keeps happening, tell us this number: ${runId.slice(0, 8)}.` : ""}`;
  }
}
