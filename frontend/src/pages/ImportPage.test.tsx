import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { ImportPreviewResponse } from "../api/types";
import ImportPage from "./ImportPage";
import { mockFetch } from "../test/mockFetch";

const VALID_CSV = `asset_tag,name,category,manufacturer,model,serial_number,specifications,location,custodian,condition,purchase_date,warranty_expires_on,next_maintenance_due_on,notes
IT-IMP-0001,Imported Laptop,Laptop,Dell,Latitude,SN-IMP-1,,,Import Room (new),Dewi Lestari,good,2026-01-15,2029-01-15,,
IT-IMP-0002,Imported Monitor,Monitor,Lenovo,T27i,SN-IMP-2,,,Import Room (new),,fair,,,,`;

const previewResponse: ImportPreviewResponse = {
  summary: {
    total_rows: 2,
    valid: 2,
    invalid: 0,
    warning_count: 0,
    new_locations: ["Import Room (new)"],
    new_custodians: [],
  },
  rows: [
    {
      row_number: 2,
      result: "valid",
      errors: [],
      warnings: [],
      asset_tag: "IT-IMP-0001",
      name: "Imported Laptop",
      category: "Laptop",
      location: "Import Room (new)",
      location_action: "new",
      custodian: "Dewi Lestari",
      custodian_action: "existing",
    },
    {
      row_number: 3,
      result: "valid",
      errors: [],
      warnings: [],
      asset_tag: "IT-IMP-0002",
      name: "Imported Monitor",
      category: "Monitor",
      location: "Import Room (new)",
      location_action: "new",
      custodian: "",
      custodian_action: "none",
    },
  ],
  rows_truncated: false,
  preview_token: "v1:abc:def",
  file_sha256: "abc",
};

function renderImport() {
  return render(
    <MemoryRouter initialEntries={["/import"]}>
      <ImportPage />
    </MemoryRouter>,
  );
}

describe("ImportPage", () => {
  it("previews a file, marks NEW references, and commits with token + idempotency key", async () => {
    const fetchMock = mockFetch([
      { match: (url: string) => url === "/api/imports/assets/preview", body: previewResponse },
      {
        match: (url: string) => url === "/api/imports/assets/commit",
        body: {
          created_assets: 2,
          created_locations: 1,
          created_custodians: 0,
          asset_ids: [21, 22],
          file_sha256: "abc",
        },
      },
    ]);
    renderImport();

    const input = screen.getByLabelText("CSV file to import") as HTMLInputElement;
    const file = new File([VALID_CSV], "assets.csv", { type: "text/csv" });
    await userEvent.upload(input, file);
    expect(input.files?.[0]?.name).toBe("assets.csv");

    await userEvent.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText("Step 2 — Review the preview")).toBeInTheDocument();
    // Each valid row cell carries the location name; the summary line embeds
    // it inside a longer sentence (matched via the sentence fragment below).
    expect(screen.getAllByText("Import Room (new)").length).toBe(2);
    expect(screen.getByText(/The server will create 1 new location/)).toBeInTheDocument();
    expect(screen.getAllByText("location (new)").length).toBe(2);
    expect(screen.getByRole("button", { name: "Commit import" })).toBeEnabled();

    await userEvent.click(screen.getByRole("button", { name: "Commit import" }));

    await waitFor(() => {
      expect(screen.getByText("Import committed.")).toBeInTheDocument();
    });
    expect(screen.getByText(/Created 2 asset\(s\), 1 location\(s\)/)).toBeInTheDocument();

    const posts = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(posts).toHaveLength(2);
    const commitInit = posts[1]![1] as RequestInit;
    const headers = commitInit.headers as Record<string, string>;
    expect(headers["X-Preview-Token"]).toBe("v1:abc:def");
    expect(headers["Idempotency-Key"]).toBeTruthy();
  });

  it("disables commit while rows are invalid and explains the policy", async () => {
    mockFetch([
      {
        match: (url: string) => url === "/api/imports/assets/preview",
        body: {
          ...previewResponse,
          summary: {
            ...previewResponse.summary,
            valid: 1,
            invalid: 1,
            warning_count: 0,
            new_locations: [],
          },
          rows: [
            previewResponse.rows[0],
            {
              row_number: 3,
              result: "invalid",
              errors: ["asset_tag: an asset with this tag already exists."],
              warnings: [],
              asset_tag: "IT-IMP-0002",
              name: "Imported Monitor",
              category: "Monitor",
              location: "Import Room (new)",
              location_action: "new",
              custodian: "",
              custodian_action: "none",
            },
          ],
        },
      },
    ]);
    renderImport();

    const input = screen.getByLabelText("CSV file to import") as HTMLInputElement;
    await userEvent.upload(input, new File([VALID_CSV], "assets.csv", { type: "text/csv" }));
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText("Invalid")).toBeInTheDocument();
    const commitButton = screen.getByRole("button", { name: "Commit import" });
    expect(commitButton).toBeDisabled();
    expect(
      screen.getByText(/Commit is disabled while rows are invalid/),
    ).toBeInTheDocument();
  });

  it("shows an error banner when the preview fails", async () => {
    mockFetch([
      {
        match: (url: string) => url === "/api/imports/assets/preview",
        status: 422,
        body: {
          error: { code: "csv_header_invalid", message: "The CSV header does not match the template." },
        },
      },
    ]);
    renderImport();

    const input = screen.getByLabelText("CSV file to import") as HTMLInputElement;
    await userEvent.upload(input, new File([VALID_CSV], "bad.csv", { type: "text/csv" }));
    await userEvent.click(screen.getByRole("button", { name: "Preview" }));

    expect(
      await screen.findByText(/The CSV header does not match the template\. \(code: csv_header_invalid\)/),
    ).toBeInTheDocument();
    // The preview failed, so there is nothing to commit.
    expect(screen.queryByRole("button", { name: "Commit import" })).not.toBeInTheDocument();
  });
});
