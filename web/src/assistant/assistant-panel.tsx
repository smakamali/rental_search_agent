"use client";

import { ArrowLeftIcon, XIcon } from "lucide-react";
import { useEffect, useLayoutEffect, useRef } from "react";
import type { ChatMessage } from "@/api/client";
import type { SearchView } from "@/api/types";
import { Button } from "@/components/ui/button";
import { useIsLaptop } from "@/lib/use-is-laptop";
import { failureText } from "@/workspace/failure-text";
import { Failed } from "@/workspace/states";
import type { useRun } from "@/workspace/use-run";
import { Composer } from "./composer";
import { Conversation, Live } from "./conversation";
import { useAboveKeyboard } from "./use-above-keyboard";

export type ChatRun = Pick<ReturnType<typeof useRun>, "running" | "action" | "stopping" | "stop" | "reconnecting" | "failure" | "reply">;

const IDEAS = {
  start: ["Find 2 bedroom homes to rent in Vancouver up to $3,000", "I want to buy a house in Burnaby with 3 bedrooms", "Help me work out what to look for"],
  homes: ["Show only homes with parking", "Compare the best three", "Which of these are close to a SkyTrain station?"],
};

interface AssistantPanelProps {
  view: SearchView;
  run: ChatRun;
  /** What is in the box. Kept by the page, so that it outlives this panel. */
  text: string;
  onText: (text: string) => void;
  onSend: (message: ChatMessage) => void;
  onClose: () => void;
}

/** Beside the results on a laptop, and a page of its own on a phone. */
export function AssistantPanel({ view, run, text, onText, onSend, onClose }: AssistantPanelProps) {
  const laptop = useIsLaptop();
  const heading = useRef<HTMLHeadingElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const area = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  const room = useAboveKeyboard(!laptop);
  const items = view.conversation;
  const waiting = items.find((item) => item.kind === "question" && !item.answer);
  const reply = run.running && run.action === "chat" ? run.reply : null;
  const doing = reply?.steps.findLast((step) => step.state === "doing");

  useEffect(() => {
    // On a phone the keyboard would cover the conversation.
    (laptop ? box : heading).current?.focus({ preventScroll: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- as it opens
  }, []);
  useLayoutEffect(() => {
    if (atEnd.current && area.current) area.current.scrollTop = area.current.scrollHeight;
  }, [items, reply]);

  const send = (message: ChatMessage) => {
    atEnd.current = true;
    // A pressed choice goes, so focus needs a place. On a phone the box would bring up the keyboard.
    if (laptop) box.current?.focus({ preventScroll: true });
    else if ("selected" in message) heading.current?.focus({ preventScroll: true });
    onSend(message);
  };

  return (
    // Laid over a space of its own, so that a long conversation scrolls instead of stretching the page.
    <div className="laptop:relative laptop:w-[390px] laptop:shrink-0">
      <section
        aria-label="Assistant"
        style={room}
        className="fixed inset-0 z-40 flex flex-col bg-white laptop:absolute laptop:overflow-hidden laptop:rounded-panel laptop:border"
      >
        <div className="flex items-center gap-1 border-b px-2 py-1.5 laptop:justify-between laptop:pl-4">
          <Button look="quiet" aria-label="Back to homes" onClick={onClose} className="px-3 laptop:hidden">
            <ArrowLeftIcon aria-hidden />
          </Button>
          <h2 ref={heading} tabIndex={-1} className="text-lead focus-visible:outline-none">
            Assistant
          </h2>
          <Button look="quiet" aria-label="Close assistant" onClick={onClose} className="px-3 max-laptop:hidden">
            <XIcon aria-hidden />
          </Button>
        </div>
        <div
          ref={area}
          data-testid="scroll"
          tabIndex={0}
          role="group"
          aria-label="Messages"
          onScroll={({ currentTarget: at }) => void (atEnd.current = at.scrollHeight - at.scrollTop - at.clientHeight < 40)}
          className="scroll-quiet min-h-0 flex-1 overflow-y-auto px-4 py-4 outline-offset-[-3px]"
        >
          <Conversation items={items} onSend={run.running ? null : send} />
          {!items.length && !reply && (
            <div className="grid gap-3">
              <p className="text-soft">Say what you are looking for in your own words. It can search, narrow the homes, rank them and answer questions about them.</p>
              <div role="group" aria-label="Ideas" className="grid justify-items-start gap-2">
                {IDEAS[view.homes?.length ? "homes" : "start"].map((idea) => (
                  <Button
                    key={idea}
                    look="plain"
                    className="h-auto max-w-full py-2 text-left whitespace-normal"
                    onClick={() => {
                      onText(idea);
                      box.current?.focus();
                    }}
                  >
                    {idea}
                  </Button>
                ))}
              </div>
            </div>
          )}
          {reply && <Live reply={reply} now={run.reconnecting ? "Reconnecting" : run.stopping ? "Stopping" : (doing?.label ?? "Thinking")} />}
          {run.failure && run.action === "chat" && (
            <div className="mt-4">
              <Failed>{failureText(run.failure, "chat", view.homes !== null)}</Failed>
            </div>
          )}
        </div>
        <Composer
          ref={box}
          text={text}
          onText={onText}
          onSend={(words) => send(waiting ? { questionId: waiting.id, text: words } : { text: words })}
          waitingFor={!run.running ? "nothing" : run.action === "chat" ? "assistant" : run.action === "rerank" ? "ranking" : "search"}
          onStop={run.stop}
          asking={Boolean(waiting)}
        />
      </section>
    </div>
  );
}
