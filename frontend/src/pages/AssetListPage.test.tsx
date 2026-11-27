import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Asset, Custodian, Location } from "../api/types";
import AssetListPage from "./AssetListPage";
import { mockFetch } from "../test/mockFetch";

export const assetFixture: Asset = {
  id: 5,
  asset_tag: "IT-2024-0001",
  name: "Demo Laptop",
  category: "Laptop",
  manufacturer: "Dell",
  model: "Latitude 5440",
  serial_number: "SN-DEMO-001",
  specifications: null,
  location: { id: 1, name: "Main Office" },
  custodian: { id: 2, display_name: "Dewi Lestari", department: "IT Operations", active: true },
  custodian_id: 2,
  status: "available",
  condition: "good",
  purchase_date: "2024-03-15",
  warranty_expires_on: "2027-03-15",
  next_maintenance_due_on: null,
  notes: null,
  version: 1,
  created_at: "2026-11-27T02:00:00Z",
  updated_at: "2026-11-27T02:00:00Z",
};

const locationsFixture: Location[] = [
  {
    id: 1,
    name: "Main Office",
    description: null,
    created_at: "2026-11-27T00:00:00Z",
    updated_at: "2026-11-27T00:00:00Z",
  },
];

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

function referenceRoutes() {
  return [
    {
      match: (url: string) => url.startsWith("/api/assets/facets"),
      body: { categories: ["Laptop"] },
    },
    { match: (url: string) => url.startsWith("/api/locations"), body: locationsFixture },
    { match: (url: string) => url.startsWith("/api/custodians"), body: custodiansFixture },
  ];
}

const listBody = {
  items: [assetFixture],
  page: 1,
  page_size: 20,
  total: 1,
  total_pages: 1,
};

function renderList(initialUrl = "/assets") {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <AssetListPage />
    </MemoryRouter>,
  );
}

describe("AssetListPage", () => {
  it("renders assets returned by the API", async () => {
    mockFetch([...referenceRoutes(), { match: (url) => url.startsWith("/api/assets?"), body: listBody }]);
    renderList();

    expect(await screen.findByText("IT-2024-0001")).toBeInTheDocument();
    const row = screen.getByText("IT-2024-0001").closest("tr");
    expect(row).toHaveTextContent("Demo Laptop");
    expect(row).toHaveTextContent("Available");
    expect(row).toHaveTextContent("Good");
    expect(row).toHaveTextContent("Main Office");
    expect(row).toHaveTextContent("Dewi Lestari");
  });

  it("shows the empty state when there are no assets", async () => {
    mockFetch([
      ...referenceRoutes(),
      {
        match: (url) => url.startsWith("/api/assets?"),
        body: { items: [], page: 1, page_size: 20, total: 0, total_pages: 1 },
      },
    ]);
    renderList();

    expect(await screen.findByText("No assets yet.")).toBeInTheDocument();
  });

  it("shows an error state with a retry action when the API fails", async () => {
    mockFetch([
      ...referenceRoutes(),
      { match: (url) => url.startsWith("/api/assets?"), fail: new Error("boom") },
    ]);
    renderList();

    expect(await screen.findByText("Something went wrong")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });

  it("requests the next page when pagination is used", async () => {
    const fetchMock = mockFetch([
      ...referenceRoutes(),
      {
        match: (url) => url.startsWith("/api/assets?"),
        body: { items: [assetFixture], page: 1, page_size: 20, total: 45, total_pages: 3 },
      },
    ]);
    renderList();
    await screen.findByText("IT-2024-0001");

    await userEvent.click(screen.getByRole("button", { name: "Next" }));

    await waitFor(() => {
      expect(fetchMock.mock.calls.some(([url]) => String(url).includes("page=2"))).toBe(true);
    });
  });

  it("sorts by the clicked column header", async () => {
    const fetchMock = mockFetch([
      ...referenceRoutes(),
      { match: (url) => url.startsWith("/api/assets?"), body: listBody },
    ]);
    renderList();
    await screen.findByText("IT-2024-0001");

    await userEvent.click(screen.getByRole("button", { name: "Name" }));

    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(
          ([url]) => String(url).includes("sort=name") && String(url).includes("order=asc"),
        ),
      ).toBe(true);
    });
  });
});
