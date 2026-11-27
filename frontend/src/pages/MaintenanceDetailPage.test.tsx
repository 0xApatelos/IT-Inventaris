import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { MaintenanceRecord } from "../api/types";
import MaintenanceDetailPage from "./MaintenanceDetailPage";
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
  follow_up_due_on: null,
  cost_minor_units: null,
  currency: null,
  notes: null,
  downtime_applied: true,
  status_before_downtime: "in_use",
};

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/maintenance/11"]}>
      <Routes>
        <Route path="/maintenance/:id" element={<MaintenanceDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("MaintenanceDetailPage", () => {
  it("renders the record and offers workflow actions for an active repair", async () => {
    mockFetch([{ match: (url) => url === "/api/maintenance/11", body: recordFixture }]);
    renderDetail();

    expect(await screen.findByText("Cooling fan replacement")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /complete…/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /cancel record…/i })).toBeInTheDocument();
    expect(screen.getByText("Under maintenance")).toBeInTheDocument();
  });

  it("validates the complete modal and posts with an Idempotency-Key", async () => {
    const fetchMock = mockFetch([
      { match: (url) => url === "/api/maintenance/11", body: recordFixture },
      { match: (url) => url === "/api/maintenance/11/complete", body: { maintenance: recordFixture } },
    ]);
    renderDetail();
    await screen.findByText("Cooling fan replacement");

    await userEvent.click(screen.getByRole("button", { name: /complete…/i }));
    expect(screen.getByRole("dialog", { name: "Complete maintenance" })).toBeInTheDocument();

    // Missing required fields → client-side errors, no POST.
    await userEvent.click(screen.getByRole("button", { name: "Complete maintenance" }));
    expect(screen.getByText("Action taken is required.")).toBeInTheDocument();
    expect(screen.getByText("Choose the final asset status.")).toBeInTheDocument();
    const postsBefore = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(postsBefore).toHaveLength(0);

    await userEvent.type(screen.getByLabelText("Action taken"), "Replaced fan");
    await userEvent.type(screen.getByLabelText("Outcome"), "Fixed and verified");
    await userEvent.selectOptions(screen.getByLabelText("Final asset status"), "in_use");
    await userEvent.type(screen.getByLabelText("Cost (minor units)"), "150000");
    await userEvent.type(screen.getByLabelText("Currency"), "idr");
    await userEvent.click(screen.getByRole("button", { name: "Complete maintenance" }));

    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeDefined();
      const init = post![1] as RequestInit;
      expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBeTruthy();
      const body = JSON.parse(init.body as string);
      expect(body.action_taken).toBe("Replaced fan");
      expect(body.final_asset_status).toBe("in_use");
      expect(body.currency).toBe("IDR"); // normalized client-side
      expect(body.cost_minor_units).toBe(150000);
    });
  });
});
