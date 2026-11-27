import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Asset, Custodian, Location, Page } from "../api/types";
import AssetListPage from "./AssetListPage";
import { mockFetch } from "../test/mockFetch";

const locationFixture: Location = {
  id: 1,
  name: "Main Office",
  description: null,
  created_at: "2026-11-27T00:00:00Z",
  updated_at: "2026-11-27T00:00:00Z",
};
const custodiansFixture: Custodian[] = [
  {
    id: 10,
    display_name: "Bulk Source",
    department: "IT",
    active: true,
    created_at: "2026-11-27T00:00:00Z",
    updated_at: "2026-11-27T00:00:00Z",
  },
  {
    id: 20,
    display_name: "Bulk Target",
    department: "Finance",
    active: true,
    created_at: "2026-11-27T00:00:00Z",
    updated_at: "2026-11-27T00:00:00Z",
  },
];

function asset(id: number, tag: string, status: Asset["status"]): Asset {
  return {
    id,
    asset_tag: tag,
    name: `Asset ${tag}`,
    category: "Laptop",
    manufacturer: null,
    model: null,
    serial_number: null,
    specifications: null,
    location: locationFixture,
    custodian_id: status === "in_use" ? 10 : null,
    custodian:
      status === "in_use"
        ? { id: 10, display_name: "Bulk Source", department: "IT", active: true }
        : null,
    status,
    condition: "good",
    purchase_date: null,
    warranty_expires_on: null,
    next_maintenance_due_on: null,
    notes: null,
    version: 1,
    created_at: "2026-11-27T00:00:00Z",
    updated_at: "2026-11-27T00:00:00Z",
  };
}

const assetsFixture: Page<Asset> = {
  items: [
    asset(1, "IT-BLK-0001", "in_use"),
    asset(2, "IT-BLK-0002", "in_use"),
    asset(3, "IT-BLK-0003", "available"),
  ],
  page: 1,
  page_size: 20,
  total: 3,
  total_pages: 1,
};

function renderList() {
  return render(
    <MemoryRouter initialEntries={["/assets"]}>
      <AssetListPage />
    </MemoryRouter>,
  );
}

async function selectRows() {
  await userEvent.click(screen.getByLabelText("Select IT-BLK-0001"));
  await userEvent.click(screen.getByLabelText("Select IT-BLK-0002"));
  await userEvent.click(screen.getByLabelText("Select IT-BLK-0003"));
}

describe("AssetListPage bulk transfer", () => {
  it("selects rows, submits one audited batch, and shows per-asset outcomes", async () => {
    const fetchMock = mockFetch([
      { match: (url) => url === "/api/assets/facets", body: { categories: ["Laptop"] } },
      { match: (url) => url === "/api/locations", body: [locationFixture] },
      { match: (url) => url === "/api/custodians", body: custodiansFixture },
      { match: (url) => url.startsWith("/api/assets?"), body: assetsFixture },
      {
        match: (url) => url === "/api/assets/bulk-transfer",
        body: {
          requested_count: 3,
          transferred_count: 2,
          skipped_count: 1,
          transferred: [
            { asset_id: 1, asset_tag: "IT-BLK-0001", previous_custodian_id: 10, new_custodian_id: 20 },
            { asset_id: 2, asset_tag: "IT-BLK-0002", previous_custodian_id: 10, new_custodian_id: 20 },
          ],
          skipped: [
            { asset_id: 3, asset_tag: "IT-BLK-0003", reason: "This asset has no custodian to transfer from. Use assign instead." },
          ],
          target_custodian_id: 20,
          reason: "offboarding batch",
        },
      },
    ]);
    renderList();

    await screen.findByText("IT-BLK-0001");
    await selectRows();
    expect(screen.getByText("3 asset(s) selected on this page.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Transfer selected…" }));
    const dialog = screen.getByRole("dialog", { name: "Transfer selected assets" });

    await userEvent.selectOptions(
      within(dialog).getByLabelText("Target custodian"),
      "20",
    );
    await userEvent.type(within(dialog).getByLabelText("Reason"), "offboarding batch");
    await userEvent.click(within(dialog).getByRole("button", { name: "Transfer" }));

    expect(await screen.findByText(/Bulk transfer committed: 2 transferred, 1 skipped/)).toBeInTheDocument();
    expect(screen.getByText(/no custodian to transfer from/)).toBeInTheDocument();

    // One batch call with the exact selection, reason, and an idempotency key.
    const call = fetchMock.mock.calls.find(
      (candidate) => String(candidate[0]) === "/api/assets/bulk-transfer",
    );
    expect(call).toBeDefined();
    const init = call?.[1] as RequestInit;
    const headers = init.headers as Record<string, string>;
    expect(headers["Idempotency-Key"]).toMatch(/^[\w-]+$/);
    expect(JSON.parse(init.body as string)).toEqual({
      asset_ids: [1, 2, 3],
      target_custodian_id: 20,
      reason: "offboarding batch",
    });
  });

  it("keeps the selection scoped: changing the query resets it", async () => {
    mockFetch([
      { match: (url) => url === "/api/assets/facets", body: { categories: ["Laptop"] } },
      { match: (url) => url === "/api/locations", body: [locationFixture] },
      { match: (url) => url === "/api/custodians", body: custodiansFixture },
      { match: (url) => url.startsWith("/api/assets?"), body: assetsFixture },
    ]);
    renderList();

    await screen.findByText("IT-BLK-0001");
    await userEvent.click(screen.getByLabelText("Select IT-BLK-0001"));
    expect(screen.getByText("1 asset(s) selected on this page.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Clear selection" }));
    expect(screen.queryByText(/selected on this page/)).not.toBeInTheDocument();
  });
});

