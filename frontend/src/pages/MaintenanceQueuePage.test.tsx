import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { MaintenanceRecord, Page } from "../api/types";
import MaintenanceQueuePage from "./MaintenanceQueuePage";
import { mockFetch } from "../test/mockFetch";

const recordFixture: MaintenanceRecord = {
  id: 11,
  asset: {
    id: 5,
    asset_tag: "IT-LT-001",
    name: "Demo Laptop",
    status: "under_maintenance",
    custodian_display_name: "Dewi Lestari",
  },
  type: "repair",
  status: "in_progress",
  summary: "Cooling fan replacement",
  reported_issue: "Loud noise",
  diagnosis: null,
  action_taken: null,
  outcome: null,
  opened_at: "2026-11-27T01:30:00Z",
  completed_at: null,
  follow_up_due_on: "2026-12-15",
  cost_minor_units: null,
  currency: null,
  notes: null,
  downtime_applied: true,
  status_before_downtime: "in_use",
};

const countsFixture = { open: 1, in_progress: 1, completed: 0, cancelled: 0 };

function renderQueue(initialUrl = "/maintenance") {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <MaintenanceQueuePage />
    </MemoryRouter>,
  );
}

describe("MaintenanceQueuePage", () => {
  it("renders records returned by the API", async () => {
    mockFetch([
      { match: (url) => url === "/api/maintenance/counts", body: countsFixture },
      {
        match: (url) => url.startsWith("/api/maintenance?"),
        body: {
          items: [recordFixture],
          page: 1,
          page_size: 20,
          total: 1,
          total_pages: 1,
        } satisfies Page<MaintenanceRecord>,
      },
    ]);
    renderQueue();

    expect(await screen.findByText("Cooling fan replacement")).toBeInTheDocument();
    const row = screen.getByText("Cooling fan replacement").closest("tr");
    expect(row).toHaveTextContent("IT-LT-001");
    expect(row).toHaveTextContent("In progress");
    expect(row).toHaveTextContent("2026-12-15");
  });

  it("shows the empty state when there are no records", async () => {
    mockFetch([
      { match: (url) => url === "/api/maintenance/counts", body: countsFixture },
      {
        match: (url) => url.startsWith("/api/maintenance?"),
        body: { items: [], page: 1, page_size: 20, total: 0, total_pages: 1 },
      },
    ]);
    renderQueue();
    expect(await screen.findByText("No maintenance records yet.")).toBeInTheDocument();
  });

  it("shows an error state with retry when the API fails", async () => {
    mockFetch([
      { match: (url) => url === "/api/maintenance/counts", body: countsFixture },
      { match: (url) => url.startsWith("/api/maintenance?"), fail: new Error("boom") },
    ]);
    renderQueue();
    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });

  it("requests a filtered list when the status filter changes", async () => {
    const fetchMock = mockFetch([
      { match: (url) => url === "/api/maintenance/counts", body: countsFixture },
      {
        match: (url) => url.startsWith("/api/maintenance?"),
        body: { items: [recordFixture], page: 1, page_size: 20, total: 1, total_pages: 1 },
      },
    ]);
    renderQueue();
    await screen.findByText("Cooling fan replacement");

    await userEvent.selectOptions(screen.getByLabelText("Status"), "in_progress");
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).includes("status=in_progress")),
      ).toBe(true);
    });
  });
});
