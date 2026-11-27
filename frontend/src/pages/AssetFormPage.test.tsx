import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Asset, Custodian, Location } from "../api/types";
import AssetFormPage from "./AssetFormPage";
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
  custodian: { id: 2, display_name: "Dewi Lestari", department: "IT Operations", active: true },
  custodian_id: 2,
  status: "available",
  condition: "good",
  purchase_date: "2024-03-15",
  warranty_expires_on: "2027-03-15",
  next_maintenance_due_on: null,
  notes: null,
  version: 1,
  created_at: "2026-11-27T00:00:00Z",
  updated_at: "2026-11-27T00:00:00Z",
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

const referenceRoutes = [
  { match: (url: string) => url.startsWith("/api/locations"), body: locationsFixture },
  { match: (url: string) => url.startsWith("/api/custodians"), body: custodiansFixture },
];

function renderCreate() {
  return render(
    <MemoryRouter initialEntries={["/assets/new"]}>
      <Routes>
        <Route path="/assets/new" element={<AssetFormPage />} />
        <Route path="/assets/:id" element={<div>asset detail stub</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("AssetFormPage (create)", () => {
  it("shows per-field validation errors and does not POST when required fields are missing", async () => {
    const fetchMock = mockFetch(referenceRoutes);
    renderCreate();

    expect(await screen.findByLabelText("Location")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /create asset/i }));

    expect(await screen.findByText("Asset tag is required.")).toBeInTheDocument();
    expect(screen.getByText("Name is required.")).toBeInTheDocument();
    expect(screen.getByText("Category is required.")).toBeInTheDocument();
    expect(screen.getByText("Location is required.")).toBeInTheDocument();

    const postCalls = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(postCalls).toHaveLength(0);
  });

  it("posts a normalized payload when the form is valid", async () => {
    const fetchMock = mockFetch([
      ...referenceRoutes,
      { match: (url: string) => url === "/api/assets", status: 201, body: assetFixture },
    ]);
    renderCreate();

    await userEvent.type(await screen.findByLabelText("Asset tag"), " it-lt-100 ");
    await userEvent.type(screen.getByLabelText("Name"), "Demo Laptop");
    await userEvent.type(screen.getByLabelText("Category"), "Laptop");
    await userEvent.selectOptions(screen.getByLabelText("Location"), "1");
    await userEvent.click(screen.getByRole("button", { name: /create asset/i }));

    await waitFor(() => {
      const post = fetchMock.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === "POST",
      );
      expect(post).toBeDefined();
      const body = JSON.parse((post![1] as RequestInit).body as string);
      expect(body.asset_tag).toBe("IT-LT-100"); // trimmed + uppercased client-side
      expect(body.name).toBe("Demo Laptop");
      expect(body.custodian_id).toBeNull();
    });
  });

  it("maps server field errors back onto the inputs and keeps the draft", async () => {
    mockFetch([
      ...referenceRoutes,
      {
        match: (url: string) => url === "/api/assets",
        status: 422,
        body: {
          error: {
            code: "validation_error",
            message: "The submitted data is invalid.",
            details: {
              field_errors: [{ field: "category", message: "Category must not be empty." }],
            },
          },
        },
      },
    ]);
    renderCreate();

    await userEvent.type(await screen.findByLabelText("Asset tag"), "IT-SRV-1");
    await userEvent.type(screen.getByLabelText("Name"), "Server Check");
    await userEvent.type(screen.getByLabelText("Category"), "Laptop");
    await userEvent.selectOptions(screen.getByLabelText("Location"), "1");
    await userEvent.click(screen.getByRole("button", { name: /create asset/i }));

    expect(await screen.findByText("Please fix the highlighted fields.")).toBeInTheDocument();
    expect(screen.getByText("Category must not be empty.")).toBeInTheDocument();
    // Draft is preserved after the failed request.
    expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe("Server Check");
  });
});

describe("AssetFormPage (edit, version conflict)", () => {
  function renderEdit() {
    return render(
      <MemoryRouter initialEntries={["/assets/5/edit"]}>
        <Routes>
          <Route path="/assets/:id/edit" element={<AssetFormPage />} />
          <Route path="/assets/:id" element={<div>asset detail stub</div>} />
        </Routes>
      </MemoryRouter>,
    );
  }

  it("keeps the draft and offers explicit recovery actions on 409 version_conflict", async () => {
    const conflictEnvelope = {
      error: {
        code: "version_conflict",
        message: "This asset was updated by someone else while you were editing.",
        details: {
          current_version: 2,
          current: { ...assetFixture, version: 2, name: "Server-renamed" },
        },
      },
    };
    const fetchMock = mockFetch([
      { match: (url, init) => url === "/api/assets/5" && init?.method === "GET", body: assetFixture },
      ...referenceRoutes,
      {
        match: (url, init) => url === "/api/assets/5" && init?.method === "PATCH",
        status: 409,
        body: conflictEnvelope,
        times: 1,
      },
      {
        match: (url, init) => url === "/api/assets/5" && init?.method === "PATCH",
        status: 200,
        body: { ...assetFixture, version: 2 },
      },
    ]);
    renderEdit();

    // Wait for hydration.
    await waitFor(() => {
      expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe("Demo Laptop");
    });

    await userEvent.clear(screen.getByLabelText("Name"));
    await userEvent.type(screen.getByLabelText("Name"), "Draft rename");
    await userEvent.click(screen.getByRole("button", { name: /save changes/i }));

    expect(await screen.findByText(/changed on the server/i)).toBeInTheDocument();
    // The draft survives the conflict.
    expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe("Draft rename");

    await userEvent.click(
      screen.getByRole("button", { name: /keep my draft and save over the latest version/i }),
    );

    await waitFor(() => {
      const patches = fetchMock.mock.calls.filter(
        ([, init]) => (init as RequestInit)?.method === "PATCH",
      );
      expect(patches.length).toBe(2);
      const secondBody = JSON.parse((patches[1]![1] as RequestInit).body as string);
      expect(secondBody.version).toBe(2); // re-submitted against the latest version
      expect(secondBody.name).toBe("Draft rename");
      expect(secondBody.asset_tag).toBeUndefined(); // immutable tag never sent on PATCH
    });
    expect(await screen.findByText("asset detail stub")).toBeInTheDocument();
  });
});
