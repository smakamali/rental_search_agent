"use client";

import { CheckIcon, LoaderCircleIcon, XIcon } from "lucide-react";
import type { ChatMessage } from "@/api/client";
import type { ChatItem } from "@/api/types";
import type { Reply } from "@/workspace/use-run";
import { Choices } from "./question";
import { RichText } from "./rich-text";

const Mine = ({ label, children }: { label: string; children: string }) => (
  <p className="ml-auto w-fit max-w-[85%] rounded-panel bg-hover px-3.5 py-2 break-words whitespace-pre-line">
    <span className="sr-only">{label}: </span>
    {children}
  </p>
);

function Item({ item, onSend }: { item: ChatItem; onSend: ((message: ChatMessage) => void) | null }) {
  if (item.kind === "user") return <Mine label="You said">{item.text}</Mine>;
  if (item.kind === "note") return <p className="border-l-2 border-control pl-3 text-small break-words text-soft">{item.text}</p>;
  if (item.kind === "assistant") return <RichText>{item.text}</RichText>;
  return (
    <>
      <p className="font-medium break-words">{item.text}</p>
      {item.answer && (
        <div className="mt-3">
          <Mine label="You answered">{item.answer.join(", ")}</Mine>
        </div>
      )}
      {!item.answer && onSend && <Choices item={item} onSend={onSend} />}
    </>
  );
}

/** `onSend` is null while something runs. */
export function Conversation({ items, onSend }: { items: ChatItem[]; onSend: ((message: ChatMessage) => void) | null }) {
  return (
    <div role="log" aria-label="Conversation">
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-4">
        {items.map((item) => (
          <li key={item.id}>
            <Item item={item} onSend={onSend} />
          </li>
        ))}
      </ul>
    </div>
  );
}

const MARKS = {
  doing: <LoaderCircleIcon className="size-4 animate-spin" aria-hidden />,
  done: <CheckIcon className="size-4 text-met" aria-label="Done" role="img" />,
  failed: <XIcon className="size-4 text-unmet" aria-label="Did not work" role="img" />,
};

/** The answer as it is written. Apart from the log, which reads out only what is finished. */
export function Live({ reply, now }: { reply: Reply; now: string }) {
  return (
    <section aria-label="Being written" className="grid grid-cols-[minmax(0,1fr)] gap-4 not-first:mt-4">
      {reply.sent && <Mine label="You said">{reply.sent}</Mine>}
      {reply.steps.length > 0 && (
        <ul className="grid gap-1 text-small text-soft">
          {reply.steps.map((step) => (
            <li key={step.seq} className="flex items-center gap-2">
              {MARKS[step.state]}
              {step.label}
            </li>
          ))}
        </ul>
      )}
      {reply.text && (
        <div>
          <RichText>{reply.text}</RichText>
        </div>
      )}
      <p role="status" className={reply.steps.length || reply.text ? "sr-only" : "text-small text-soft"}>
        {now}
      </p>
    </section>
  );
}
