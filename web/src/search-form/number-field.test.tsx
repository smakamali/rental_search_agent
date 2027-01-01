import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { expect, test } from "vitest";
import { NumberField } from "./number-field";

function Field({ start = null }: { start?: number | null }) {
  const [value, setValue] = useState<number | null>(start);
  return (
    <>
      <NumberField label="Rent up to" value={value} onChange={setValue} />
      <output>{String(value)}</output>
    </>
  );
}

test.each([
  ["2500", "2500", "2,500"],
  ["$2,500", "2500", "2,500"],
  ["2 500.60", "2501", "2,501"],
  ["", "null", ""],
  ["abc", "null", ""],
  ["-5", "null", ""],
  ["0", "null", ""],
])("typing %s means %s", (typed, value, shown) => {
  render(<Field start={2900} />);
  const input = screen.getByLabelText("Rent up to");
  expect(input).toHaveValue("2,900");
  fireEvent.focus(input);
  fireEvent.change(input, { target: { value: typed } });
  expect(input).toHaveValue(typed);
  expect(screen.getByRole("status")).toHaveTextContent(value);
  fireEvent.blur(input);
  expect(input).toHaveValue(shown);
});
