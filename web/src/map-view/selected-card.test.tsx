import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import { SelectedCard } from "./selected-card";

test("the card can leave room beneath it for Google's logo", () => {
  render(
    <SelectedCard home={(rentJson as unknown as Home[])[0]} hidden={false} lift={32}>
      See details
    </SelectedCard>,
  );
  expect(screen.getByRole("region", { name: "Selected home" }).style.bottom).toBe("31px");
});
