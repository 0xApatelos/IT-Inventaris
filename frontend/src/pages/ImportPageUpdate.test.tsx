import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { ImportUpdatePreviewResponse } from "../api/types";
import ImportPage from "./ImportPage";
import { mockFetch } from "../test/mockFetch";

const UPDATE_CSV = `asset_tag,name,category,manufacturer,model,serial_number,specifications,location,custodian,condition,purchase_date,warranty_expires_on,next_maintenance_due_on,notes
IT-IMP-0001,Renamed Laptop,,,,,,,,,,Model X,,
IT-IMP-0002,,,,,,,,,,,Notes refreshed,`;

const updatePreviewResponse: ImportUpdatePreviewResponse = {
  summary: {
    total_rows: 2,
    valid: 2,
    invalid: 0,
    warning_count: 1,
    update_count: 1,
    no_change_count: 1,
  },
  rows: [
    {
      row_number: 2,
      result: "valid",
      errors: [],
      warnings: [],
      asset_tag: "IT-IMP-0001",
      action: "update",
      changes: [{ field: "model", from: "Latitude", to: "Model X" }],
    },
    {
      row_number: 3,
      result: "valid",
      errors: [],
      warnings: ["no changes: every provided value already matches the asset."],
      asset_tag: "IT-IMP-0002",
      action: "none",
      changes: [],
    },
  ],
  rows_truncated: false,
  preview_token: "v1:upd:tok",
  file_sha256: "upd-sha",
};

const invalidPreviewResponse: ImportUpdatePreviewResponse = {
  summary: {
    total_rows: 1,
    valid: 0,
    invalid: 1,
    warning_count: 0,
    update_count: 0,
    no_change_count: 0,
  },
  rows: [
    {
      row_number: 2,
      result: "invalid",
      errors: ["asset_tag: no asset with this tag exists; the update mode cannot create assets (use the create mode for that)."],
      warnings: [],
      asset_tag: "IT-GHOST-9999",
      action: "none",
      changes: [],
    },
  ],
  rows_truncated: false,
  preview_token: "v1:upd:tok2",
  file_sha256: "upd-sha2",
};

function renderImport() {
  return render(
    <MemoryRouter initialEntries={["/import"]}>
      <ImportPage />
    </MemoryRouter>,
  );
}

async function selectUpdateModeAndUpload(csv: string) {
  const input = screen.getByLabelText("CSV file to import") as HTMLInputElement;
  await userEvent.upload(input, new File([csv], "updates.csv", { type: "text/csv" }));
  await userEvent.click(screen.getByRole("button", { name: "Update existing assets" }));
  await userEvent.click(screen.getByRole("button", { name: "Preview" }));
}

describe("ImportPage (update mode)", () => {
  it("previews diffs against /updates/preview and commits with token + key", async () => {
    const fetchMock = mockFetch([
      {
        match: (url: string) => url === "/api/imports/assets/updates/preview",
        body: updatePreviewResponse,
      },
      {
        match: (url: string) => url === "/api/imports/assets/updates/commit",
        body: { updated_assets: 1, unchanged_rows: 1, asset_ids: [21], file_sha256: "upd-sha" },
      },
    ]);
    renderImport();

    await selectUpdateModeAndUpload(UPDATE_CSV);

    expect(await screen.findByText("Step 2 — Review the preview")).toBeInTheDocument();
    // The diff text is split across inline elements; assert on the <li> as a whole.
    expect(
      screen.getByText(
        (_content, element) =>
          element?.tagName === "LI" && element.textContent === "model: Latitude → Model X",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("no change")).toBeInTheDocument();
    expect(screen.getByText(/Empty cells leave fields unchanged/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Commit import" }));
    expect(await screen.findByText("Update committed.")).toBeInTheDocument();
    expect(screen.getByText(/Updated 1 asset\(s\); 1 row\(s\) needed no changes/)).toBeInTheDocument();

    // The commit call carried the update-scoped token and an idempotency key.
    const commitCall = fetchMock.mock.calls.find(
      (call) => String(call[0]) === "/api/imports/assets/updates/commit",
    );
    expect(commitCall).toBeDefined();
    const init = commitCall?.[1] as RequestInit;
    const headers = init.headers as Record<string, string>;
    expect(headers["X-Preview-Token"]).toBe("v1:upd:tok");
    expect(headers["Idempotency-Key"]).toMatch(/^[\w-]+$/);
  });

  it("disables commit while an update row is invalid", async () => {
    mockFetch([
      {
        match: (url: string) => url === "/api/imports/assets/updates/preview",
        body: invalidPreviewResponse,
      },
    ]);
    renderImport();

    await selectUpdateModeAndUpload(
      "asset_tag,name,category,manufacturer,model,serial_number,specifications,location,custodian,condition,purchase_date,warranty_expires_on,next_maintenance_due_on,notes\nIT-GHOST-9999,,,,,,,,,,,,,",
    );

    expect(await screen.findByText("Invalid")).toBeInTheDocument();
    expect(
      screen.getByText(/no asset with this tag exists/),
    ).toBeInTheDocument();
    const commitButton = screen.getByRole("button", { name: "Commit import" });
    expect(commitButton).toBeDisabled();
    expect(screen.getByText(/Commit is disabled while rows are invalid/)).toBeInTheDocument();
  });

  it("switching modes resets the current preview", async () => {
    mockFetch([
      {
        match: (url: string) => url === "/api/imports/assets/preview",
        body: {
          summary: {
            total_rows: 1,
            valid: 1,
            invalid: 0,
            warning_count: 0,
            new_locations: [],
            new_custodians: [],
          },
          rows: [
            {
              row_number: 2,
              result: "valid",
              errors: [],
              warnings: [],
              asset_tag: "IT-IMP-0003",
              name: "Fresh Laptop",
              category: "Laptop",
              location: "Import Room",
              location_action: "existing",
              custodian: "",
              custodian_action: "none",
            },
          ],
          rows_truncated: false,
          preview_token: "v1:create:tok",
          file_sha256: "create-sha",
        },
      },
    ]);
    renderImport();

    const input = screen.getByLabelText("CSV file to import") as HTMLInputElement;
    await userEvent.upload(
      input,
      new File(["asset_tag,name,category,location\nIT-IMP-0003,Fresh Laptop,Laptop,Import Room"], "create.csv", {
        type: "text/csv",
      }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(await screen.findByText("Fresh Laptop")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Update existing assets" }));
    expect(screen.queryByText("Step 2 — Review the preview")).not.toBeInTheDocument();
    expect(screen.queryByText("Fresh Laptop")).not.toBeInTheDocument();
    expect(screen.getByText(/Rows with a tag that does not exist are rejected/)).toBeInTheDocument();
  });
});
