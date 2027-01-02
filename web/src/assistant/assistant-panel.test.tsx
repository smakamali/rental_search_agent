import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import type { ChatItem, SearchView } from "@/api/types";
import { aView } from "@/testing/view";
import { AssistantPanel, type ChatRun } from "./assistant-panel";

const quiet: ChatRun = { running: false, action: "chat", stopping: false, stop: null, reconnecting: false, failure: null, reply: null };
const item = (id: string, kind: ChatItem["kind"], text: string, more: Partial<ChatItem> = {}): ChatItem => ({
  id, kind, text, choices: [], multiple: false, answer: null, ...more,
});
const question = (more: Partial<ChatItem> = {}) => item("q1", "question", "Which city?", { choices: ["Vancouver", "Burnaby"], ...more });

function setUp(change: Partial<SearchView> = {}, run: Partial<ChatRun> = {}, text = "") {
  const onSend = vi.fn();
  const onClose = vi.fn();
  function Panel(props: { view: SearchView; run: ChatRun }) {
    const [typed, setTyped] = useState(text);
    return <AssistantPanel {...props} text={typed} onText={setTyped} onSend={onSend} onClose={onClose} />;
  }
  const first = { view: aView(change), run: { ...quiet, ...run } };
  const { rerender } = render(<Panel {...first} />);
  return { onSend, onClose, show: (next: Partial<typeof first>) => rerender(<Panel {...first} {...next} />) };
}

const box = () => screen.getByRole("textbox", { name: "Message" });
const log = () => screen.getByRole("log", { name: "Conversation" });

test("says what was said, in order, with what changed", () => {
  setUp({ conversation: [item("0", "user", "Cheaper"), item("n", "note", "Search changed. Rent up to $2,500."), item("1", "assistant", "Here are **six** homes.")] });
  expect(within(log()).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "You said: Cheaper",
    "Search changed. Rent up to $2,500.",
    "Here are six homes.",
  ]);
  expect(screen.getByText("six").tagName).toBe("STRONG");
});

test("what the model or a listing writes cannot put pictures, markup or foreign links on the page", () => {
  setUp({
    conversation: [
      item("0", "assistant", 'Hi <img src=x onerror="alert(1)"><b>bold</b> ![pic](https://evil.example/a.png) [this home](https://www.realtor.ca/real-estate/1) [prize](https://evil.example) [js](javascript:alert(1))'),
    ],
  });
  expect(document.querySelector("img, b, script")).toBeNull();
  expect(screen.getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual(["https://www.realtor.ca/real-estate/1"]);
  expect(screen.getByRole("link")).toHaveAttribute("rel", "noopener noreferrer");
  expect(log()).toHaveTextContent("prize");
});

test("sending", async () => {
  const { onSend } = setUp();
  expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  await userEvent.type(box(), "  Only condos {Enter}");
  expect(onSend).toHaveBeenCalledExactlyOnceWith({ text: "Only condos" });
  onSend.mockClear();
  await userEvent.type(box(), "a{Shift>}{Enter}{/Shift}b");
  expect(onSend).not.toHaveBeenCalled();
  expect(box()).toHaveValue("  Only condos a\nb");
});

test("a key that only finishes a word in another script does not send", async () => {
  const { onSend } = setUp({}, {}, "東京");
  const { fireEvent } = await import("@testing-library/react");
  fireEvent.keyDown(box(), { key: "Enter", isComposing: true });
  expect(onSend).not.toHaveBeenCalled();
});

test("starting points only fill the box, and go once there is a conversation", async () => {
  const { onSend, show } = setUp({ homes: null, conversation: [] });
  const ideas = within(screen.getByRole("group", { name: "Ideas" })).getAllByRole("button");
  expect(ideas).toHaveLength(3);
  await userEvent.click(ideas[0]);
  expect(box()).toHaveValue(ideas[0].textContent);
  expect(box()).toHaveFocus();
  expect(onSend).not.toHaveBeenCalled();
  show({ view: aView({ conversation: [item("0", "user", "Hi")] }) });
  expect(screen.queryByRole("group", { name: "Ideas" })).toBeNull();
});

test("a question is answered with a button", async () => {
  const { onSend } = setUp({ conversation: [question()] });
  await userEvent.click(within(screen.getByRole("group", { name: "Which city?" })).getByRole("button", { name: "Burnaby" }));
  expect(onSend).toHaveBeenCalledExactlyOnceWith({ questionId: "q1", selected: ["Burnaby"] });
});

test("or with several choices, or in one's own words", async () => {
  const { onSend } = setUp({ conversation: [question({ multiple: true })] });
  const answer = screen.getByRole("button", { name: "Send answer" });
  expect(answer).toBeDisabled();
  for (const city of ["Burnaby", "Vancouver"]) await userEvent.click(screen.getByRole("checkbox", { name: city }));
  await userEvent.click(answer);
  expect(onSend).toHaveBeenLastCalledWith({ questionId: "q1", selected: ["Vancouver", "Burnaby"] });
  await userEvent.type(box(), "Anywhere{Enter}");
  expect(onSend).toHaveBeenLastCalledWith({ questionId: "q1", text: "Anywhere" });
});

test("an answered question shows the answer and no buttons", () => {
  setUp({ conversation: [question({ answer: ["Burnaby"] })] });
  expect(log()).toHaveTextContent("Which city?You answered: Burnaby");
  expect(screen.queryByRole("button", { name: "Burnaby" })).toBeNull();
});

test("while it works: the message, the steps, the words so far and a way to stop", async () => {
  const stop = vi.fn();
  const reply = { sent: "Cheaper", text: "Here **are", steps: [{ seq: 1, label: "Searching listings", state: "done" as const }, { seq: 2, label: "Ranking", state: "doing" as const }] };
  setUp({ conversation: [question()] }, { running: true, stop, reply }, "next");
  const live = screen.getByRole("region", { name: "Being written" });
  expect(live).toHaveTextContent("Cheaper");
  expect(live).toHaveTextContent("Here **are");
  expect(log()).not.toContainElement(live); // or every piece would be read out
  expect(screen.getByRole("status")).toHaveTextContent("Ranking");
  expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Burnaby" })).toBeNull();
  await userEvent.type(box(), "{Enter}");
  await userEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(stop).toHaveBeenCalledOnce();
  expect(box()).toHaveValue("next");
});

test("a search under way keeps the assistant waiting", async () => {
  const { onSend } = setUp({}, { running: true, action: "search" }, "Hi");
  expect(screen.getByText("You can send this when the search is done.")).toBeVisible();
  await userEvent.type(box(), "{Enter}");
  expect(onSend).not.toHaveBeenCalled();
  expect(screen.queryByRole("region", { name: "Being written" })).toBeNull();
});

test("a failure says what to do, and only when it was the assistant's", () => {
  const failure = { code: "assistant_unavailable" as const, runId: "r1" };
  const { show } = setUp({}, { failure });
  expect(screen.getByRole("alert")).toHaveTextContent("The assistant could not answer. Your message is back in the box. Try again in a moment.");
  show({ run: { ...quiet, action: "search", failure: { code: "internal", runId: null } } });
  expect(screen.queryByRole("alert")).toBeNull();
});

test("new words scroll into view, unless someone is reading further up", () => {
  const { show } = setUp({ conversation: [item("0", "user", "Hi")] }, { running: true, reply: { sent: "Hi", text: "One", steps: [] } });
  const area = screen.getByTestId("scroll");
  Object.defineProperties(area, { scrollHeight: { value: 1000, configurable: true }, clientHeight: { value: 300 } });
  const say = (text: string) => show({ run: { ...quiet, running: true, reply: { sent: "Hi", text, steps: [] } } });
  say("One two");
  expect(area.scrollTop).toBe(1000);
  area.scrollTop = 200;
  act(() => void area.dispatchEvent(new Event("scroll")));
  say("One two three");
  expect(area.scrollTop).toBe(200);
});
