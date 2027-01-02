"use client";

import { useState } from "react";
import type { ChatMessage } from "@/api/client";
import type { ChatItem } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";

/** The choices of a question that waits for an answer. Writing something else is always possible too. */
export function Choices({ item, onSend }: { item: ChatItem; onSend: (message: ChatMessage) => void }) {
  const [chosen, setChosen] = useState<string[]>([]);
  if (!item.choices.length) return null;
  const answer = (selected: string[]) => onSend({ questionId: item.id, selected });
  return (
    <div role="group" aria-label={item.text} className={item.multiple ? "mt-2 grid justify-items-start" : "mt-2 flex flex-wrap gap-2"}>
      {item.choices.map((choice) =>
        item.multiple ? (
          <Checkbox
            key={choice}
            label={choice}
            checked={chosen.includes(choice)}
            onChange={(on) => setChosen(item.choices.filter((c) => (c === choice ? on : chosen.includes(c))))}
          />
        ) : (
          <Button key={choice} look="plain" className="h-auto max-w-full py-2 text-left whitespace-normal" onClick={() => answer([choice])}>
            {choice}
          </Button>
        ),
      )}
      {item.multiple && (
        <Button look="plain" className="mt-1" disabled={!chosen.length} onClick={() => answer(chosen)}>
          Send answer
        </Button>
      )}
    </div>
  );
}
