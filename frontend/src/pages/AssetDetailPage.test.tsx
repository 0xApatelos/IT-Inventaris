import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Asset, AssetHistory, Custodian } from "../api/types";
import AssetDetailPage from "./AssetDetailPage";
import { mockFetch } from "../test/mockFetch";

const assetFixture: Asset = {
  id: 5,
  asset_tag: "IT-LT-001",
  name: "Demo Laptop",
  category: "Laptop",
  manufacturer: "Dell",
  model: "Latitude",
  serial_number: "SN-1",
  specifications: null,
  location: { id: 1, name: "Main Office" },
  custodian: null,
  custodian_id: null,
  status: "available",
  condition: "good",
  purchase_date: null,
  warranty_expires_on: null,
  next_maintenance_due_on: null,
  notes: null,
  version: 1,
  created_at: "2026-11-27T00:00:00Z",
  updated_at: "2026-11-27T00:00:00Z",
};

const historyFixture: AssetHistory = {
  assignments: [
    {
      id: 3,
      asset_id: 5,
      operation: "return",
      previous_custodian: { id: 2, display_name: "Dewi Lestari" },
      new_custodian: null,
      reason: "Project ended",
      changed_at: "2026-11-27T01:00:00Z",
    },
  ],
  status_history: [
    {
      id: 2,
      asset_id: 5,
      previous_status: "in_use",
      new_status: "available",
      reason: "Project ended",
      changed_at: "2026-11-27T01:00:00Z",
    },
  ],
  maintenance: [],
  audit: [
    {
      id: 9,
      entity_type: "asset",
      entity_id: 5,
      action: "asset.created",
      before: null,
      after: { asset_tag: "IT-LT-001" },
      actor_label: "local-operator",
      occurred_at: "2026-11-27T00:00:00Z",
      request_id: "abc123",
    },
  ],
};

const custodiansFixture: Custodian[] = [
  {
    id: 2,
    display_name: "Dewi Lestari",
    department: "IT Operations",
    active: true,
    created_at: "2026-11-27T00:00:00Z",
    updated_at: "2026-11-27T00:00:00Z",
  },
];

function baseRoutes() {
  return [
    { match: (url: string) => url === "/api/assets/5", body: assetFixture },
    { match: (url: string) => url === "/api/assets/5/history", body: historyFixture },
  ];
}

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/assets/5"]}>
      <Routes>
        <Route path="/assets/:id" element={<AssetDetailPage />} />
        <Route path="/assets/:id/maintenance/new" element={<div>new maintenance stub</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("AssetDetailPage", () => {
  it("renders the asset and its history tabs", async () => {
    mockFetch(baseRoutes());
    renderDetail();

    expect(await screen.findByText("IT-LT-001")).toBeInTheDocument();

    expect(screen.getByRole("button", { name: "Assign" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Transfer" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Return" })).toBeDisabled();

    // Assignments tab is open by default and shows the returned row.
    expect(screen.getByText(/Dewi Lestari → unassigned/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Audit \(1\)/i }));
    expect(screen.getByText("asset.created")).toBeInTheDocument();
  });

  it("validates the assign modal and posts with an Idempotency-Key", async () => {
    const fetchMock = mockFetch([
      ...baseRoutes(),
      { match: (url) => url === "/api/custodians", body: custodiansFixture },
      {
        match: (url) => url === "/api/assets/5/assign",
        body: { asset: assetFixture, assignment: null, status_changed: true },
      },
    ]);
    renderDetail();
    await screen.findByText("IT-LT-001");

    await userEvent.click(screen.getByRole("button", { name: "Assign" }));
    const dialog = screen.getByRole("dialog", { name: "Assign asset" });

    // Submitting without a reason shows the field error and sends nothing.
    await userEvent.click(within(dialog).getByRole("button", { name: "Assign asset" }));
    expect(await screen.findByText("Reason is required.")).toBeInTheDocument();
    const postsBefore = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(postsBefore).toHaveLength(0);

    await userEvent.selectOptions(screen.getByLabelText("New custodian"), "2");
    await userEvent.type(screen.getByLabelText("Reason"), "New hire setup");
    await userEvent.click(within(dialog).getByRole("button", { name: "Assign asset" }));

    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeDefined();
      const headers = (post![1] as RequestInit).headers as Record<string, string>;
      expect(headers["Idempotency-Key"]).toBeTruthy();
      expect(JSON.parse((post![1] as RequestInit).body as string)).toEqual({
        custodian_id: 2,
        reason: "New hire setup",
      });
    });
  });
});
