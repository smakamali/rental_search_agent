import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { renderWithService } from "@/testing/service";
import type { Home } from "@/api/types";
import rentJson from "@/sample/rent.json";
import saleJson from "@/sample/sale.json";
import { Details as AnyDetails } from "./details";

const Details = ({ home }: { home: Home }) => <AnyDetails home={home} searchId="s1" version={1} onRoute={() => {}} />;

const rent = rentJson as unknown as Home[];
const sale = saleJson as unknown as Home[];

test("listing text and links are not trusted", () => {
  renderWithService(<Details home={{ ...rent[0], description: "<img src=x onerror=alert(1)> **Bright**", url: "https://evil.example/" }} />);
  expect(screen.getByText("<img src=x onerror=alert(1)> **Bright**")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /original listing/i })).toBeNull();
});

test("an unscored home says why there is no breakdown", () => {
  renderWithService(<Details home={{ ...rent[0], match_pct: null, score_breakdown: null }} />);
  expect(screen.getByText("This home has no match score.")).toBeInTheDocument();
});

test("the score is explained by its parts and by each thing asked for", () => {
  const home = rent[0];
  const components = { ...home.score_breakdown!.components, direction: null };
  renderWithService(<Details home={{ ...home, score_breakdown: { ...home.score_breakdown!, components } }} />);
  expect(screen.getByText("Ranked 1 with a 97% match")).toBeInTheDocument();
  const part = (name: string) => screen.getByText(name).parentElement!;
  expect(part("Wishes")).toHaveTextContent("84%");
  const parts = within(screen.getByRole("list", { name: "Parts of the score" }));
  expect(parts.getByText("Facing").parentElement).toHaveTextContent("Not scored");
  expect(screen.getByText("Meets 8 of 8 things you asked for")).toBeInTheDocument();
  expect(screen.getByText("19 min, up to 40 min")).toBeInTheDocument();
  expect(screen.getByText("815 sq ft, at least 750 sq ft")).toBeInTheDocument();
});

test("lot size shows when there is one, and the original opens in a new tab", () => {
  const { unmount } = renderWithService(<Details home={sale.find((h) => h.lot_size)!} />);
  expect(screen.getByText("33 x 122 ft")).toBeInTheDocument();
  const link = screen.getByRole("link", { name: /^View original listing/ });
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  unmount();
  renderWithService(<Details home={rent[0]} />);
  expect(screen.queryByText("Lot size")).toBeNull();
});
