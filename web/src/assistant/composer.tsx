"use client";

import { type Ref, useId } from "react";
import { Button } from "@/components/ui/button";

const LONGEST = 2000;

interface ComposerProps {
  text: string;
  onText: (text: string) => void;
  onSend: (text: string) => void;
  /** While something runs, what it is. */
  waitingFor: "nothing" | "assistant" | "search" | "ranking";
  onStop: (() => void) | null;
  asking: boolean;
  ref: Ref<HTMLTextAreaElement>;
}

export function Composer({ text, onText, onSend, waitingFor, onStop, asking, ref }: ComposerProps) {
  const id = useId();
  const busy = waitingFor !== "nothing";
  const send = () => {
    if (!busy && text.trim()) onSend(text.trim());
  };
  return (
    <form
      className="border-t px-4 pt-3 pb-4"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <label htmlFor={id} className="sr-only">
        Message
      </label>
      {(waitingFor === "search" || waitingFor === "ranking") && (
        <p className="mb-2 text-small text-soft">You can send this when the {waitingFor} is done.</p>
      )}
      <div className="flex items-end gap-2">
        <textarea
          ref={ref}
          id={id}
          rows={1}
          value={text}
          maxLength={LONGEST}
          autoComplete="off"
          placeholder={asking ? "Or write your own answer" : "Ask for a change"}
          onChange={(event) => onText(event.target.value)}
          onKeyDown={(event) => {
            // Enter also ends a word in scripts such as Japanese.
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            send();
          }}
          className="scroll-quiet field-sizing-content max-h-36 min-h-11 min-w-0 flex-1 resize-none rounded-control border border-control bg-white px-3 py-2.5"
        />
        {busy && waitingFor !== "ranking" ? (
          <Button look="plain" disabled={!onStop} onClick={() => onStop?.()}>
            Stop
          </Button>
        ) : (
          <Button type="submit" disabled={busy || !text.trim()}>
            Send
          </Button>
        )}
      </div>
    </form>
  );
}
