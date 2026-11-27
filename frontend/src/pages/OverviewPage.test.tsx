import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { OverviewData } from "../api/types";
import OverviewPage from "./OverviewPage";
import { mockFetch } from "../test/mockFetch";

const overviewFixture: OverviewData = {
  total_assets: 14,
  by_status: { available: 9, in_use: 3, under_maintenance: 1, retired: 1 },
  by_condition: { good: 8, fair: 4, poor: 2, unknown: 0 },
  active_maintenance: { open: 1, in_progress: 1, total_active: 2 },
  maintenance_follow_ups: {
    overdue: {
      count: 1,
      items: [
        {
          asset_id: 3,
          asset_tag: "IT-LT-0003",
          name: "MacBook Air M2",
          next_maintenance_due_on: "2026-10-05",
        },
      ],
    },
    due_soon: { count: 0, items: [] },
  },
  warranty: {
    expiring_soon: {
      count: 1,
      items: [
        {
          asset_id: 2,
          asset_tag: "IT-LT-0002",
          name: "ThinkPad E14 Gen 5",
          warranty_expires_on: "2026-12-20",
        },
      ],
    },
    expired: 3,
  },
  maintenance_costs: [
    { currency: "IDR", total_minor_units: 250000, records: 1 },
    { currency: "USD", total_minor_units: 500, records: 1 },
  ],
};

function renderOverview() {
  return render(
    <MemoryRouter initialEntries={["/overview"]}>
      <OverviewPage />
    </MemoryRouter>,
  );
}

describe("OverviewPage", () => {
  it("renders computed metrics and follow-up lists", async () => {
    mockFetch([{ match: (url: string) => url === "/api/overview", body: overviewFixture }]);
    renderOverview();

    expect(await screen.findByText("Total assets")).toBeInTheDocument();
    expect(screen.getByText("14")).toBeInTheDocument();
    expect(screen.getByText("IT-LT-0003")).toBeInTheDocument();
    expect(screen.getByText("IT-LT-0002")).toBeInTheDocument();

    // Costs are shown per currency, never summed.
    expect(screen.getByText("IDR 2,500.00")).toBeInTheDocument();
    expect(screen.getByText("USD 5.00")).toBeInTheDocument();

    // Definitions are rendered (honest metric framing).
    expect(screen.getByText(/Overdue maintenance:/)).toBeInTheDocument();
  });

  it("shows the error state with retry when the API fails", async () => {
    mockFetch([{ match: (url: string) => url === "/api/overview", fail: new Error("boom") }]);
    renderOverview();
    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});
