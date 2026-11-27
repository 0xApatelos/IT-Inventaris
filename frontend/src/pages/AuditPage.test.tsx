import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { AuditEventEntry, Page } from "../api/types";
import AuditPage from "./AuditPage";
import { mockFetch } from "../test/mockFetch";

const eventsFixture: Page<AuditEventEntry> = {
  items: [
    {
      id: 12,
      entity_type: "asset",
      entity_id: 4,
      action: "asset.assign",
      before: { custodian_id: null, status: "available" },
      after: { custodian_id: 2, status: "in_use" },
      actor_label: "local-operator",
      occurred_at: "2026-11-27T02:10:00Z",
      request_id: "req-abcdef12-3456",
    },
    {
      id: 11,
      entity_type: "location",
      entity_id: 3,
      action: "location.created",
      before: null,
      after: { name: "Server Room", description: null },
      actor_label: "local-operator",
      occurred_at: "2026-11-27T02:00:00Z",
      request_id: null,
    },
  ],
  page: 1,
  page_size: 20,
  total: 2,
  total_pages: 1,
};

const emptyFixture: Page<AuditEventEntry> = {
  items: [],
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 1,
};

function renderAudit(initial = "/audit") {
  return render(
    <MemoryRouter initialEntries={[initial]}>
      <AuditPage />
    </MemoryRouter>,
  );
}

describe("AuditPage", () => {
  it("renders events newest first with entity links and payload detail", async () => {
    const fetchMock = mockFetch([{ match: (url) => url.startsWith("/api/audit"), body: eventsFixture }]);
    renderAudit();

    expect(await screen.findByText("asset.assign")).toBeInTheDocument();
    expect(screen.getByText("location.created")).toBeInTheDocument();
    // Newest first: the assign row appears above the location row.
    const rows = screen.getAllByRole("row");
    expect(rows[1]).toHaveTextContent("asset.assign");

    // Entity link for the asset event falls back to "asset #4" (no tag in payload).
    expect(screen.getByRole("link", { name: "asset #4" })).toHaveAttribute("href", "/assets/4");
    // Location event shows its name, linking to the management page.
    expect(screen.getByRole("link", { name: "Server Room" })).toHaveAttribute(
      "href",
      "/locations-custodians",
    );
    // Payload-derived detail: status transition for assign, name for location.
    expect(screen.getByText("available → in_use")).toBeInTheDocument();
    // Request id is shortened to 8 characters; missing request id renders an em dash.
    expect(screen.getByText("req-abcd")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);

    expect(fetchMock.mock.calls[0][0]).toBe("/api/audit?page=1");
  });

  it("refetches with the selected filters and resets the page", async () => {
    const fetchMock = mockFetch([
      { match: (url) => url.startsWith("/api/audit"), body: eventsFixture },
    ]);
    renderAudit();
    await screen.findByText("asset.assign");

    fireEvent.change(screen.getByLabelText("Entity type"), { target: { value: "asset" } });
    fireEvent.change(screen.getByLabelText("Action"), { target: { value: "asset.created" } });

    await vi.waitFor(() => {
      expect(
        fetchMock.mock.calls.some(
          (call) =>
            String(call[0]) === "/api/audit?entity_type=asset&action=asset.created&page=1",
        ),
      ).toBe(true);
    });
    // A filter change must not carry a stale page number.
    expect(
      fetchMock.mock.calls.some((call) => String(call[0]).includes("page=2")),
    ).toBe(false);
  });

  it("shows the filtered empty state", async () => {
    mockFetch([{ match: (url) => url.startsWith("/api/audit"), body: emptyFixture }]);
    renderAudit("/audit?entity_type=custodian");

    expect(
      await screen.findByText("No audit events match the current filters."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset filters" })).toBeInTheDocument();
  });
});
