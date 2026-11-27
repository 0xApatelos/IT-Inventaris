import { useRef, useState, type ChangeEvent } from "react";
import { Link } from "react-router-dom";
import type {
  ImportCommitResponse,
  ImportPreviewResponse,
  ImportUpdateCommitResponse,
  ImportUpdatePreviewResponse,
} from "../api/types";
import { PageIntro } from "../components/PageIntro";
import { ApiError, api } from "../api/client";
import { newIdempotencyKey } from "../lib/format";

const MAX_FILE_BYTES = 1_000_000;

type ImportMode = "create" | "update";

function NewMark({ label }: { label: string }) {
  return (
    <span className="ml-1 whitespace-nowrap rounded-full border border-sky-300 bg-sky-50 px-1.5 py-0.5 text-xs font-medium text-sky-800">
      {label} (new)
    </span>
  );
}

function modeButtonClass(active: boolean) {
  return `rounded-md px-3 py-2 text-sm font-medium shadow-sm ${
    active
      ? "bg-indigo-600 text-white"
      : "border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50"
  }`;
}

export default function ImportPage() {
  const [mode, setMode] = useState<ImportMode>("create");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null);
  const [updatePreview, setUpdatePreview] = useState<ImportUpdatePreviewResponse | null>(null);
  const [result, setResult] = useState<ImportCommitResponse | null>(null);
  const [updateResult, setUpdateResult] = useState<ImportUpdateCommitResponse | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [committing, setCommitting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const commitKeyRef = useRef<string | null>(null);

  function switchMode(next: ImportMode) {
    if (next === mode) return;
    setMode(next);
    setPreview(null);
    setUpdatePreview(null);
    setResult(null);
    setUpdateResult(null);
    setBanner(null);
  }

  async function downloadTemplate() {
    try {
      const response = await fetch("/api/imports/assets/template");
      if (!response.ok) throw new Error("template fetch failed");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "asset-import-template.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setBanner("Could not download the template. Is the backend running?");
    }
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    setBanner(null);
    setPreview(null);
    setUpdatePreview(null);
    setResult(null);
    setUpdateResult(null);
    const selected = event.target.files?.[0] ?? null;
    if (selected && selected.size > MAX_FILE_BYTES) {
      setBanner("The file is larger than the 1 MB limit.");
      event.target.value = "";
      setFile(null);
      return;
    }
    setFile(selected);
  }

  async function runPreview() {
    if (!file || previewing) return;
    setBanner(null);
    setPreview(null);
    setUpdatePreview(null);
    setResult(null);
    setUpdateResult(null);
    setPreviewing(true);
    try {
      if (mode === "create") {
        const response = await api.postRaw<ImportPreviewResponse>(
          "/api/imports/assets/preview",
          file,
          { "Content-Type": "text/csv" },
        );
        setPreview(response);
      } else {
        const response = await api.postRaw<ImportUpdatePreviewResponse>(
          "/api/imports/assets/updates/preview",
          file,
          { "Content-Type": "text/csv" },
        );
        setUpdatePreview(response);
      }
    } catch (error) {
      setBanner(
        error instanceof ApiError
          ? `${error.message} (code: ${error.code})`
          : "Unexpected error while previewing. Your file is still selected — you can retry.",
      );
    } finally {
      setPreviewing(false);
    }
  }

  async function runCommit() {
    if (!file || committing) return;
    if (mode === "create" && (!preview || result)) return;
    if (mode === "update" && (!updatePreview || updateResult)) return;
    setBanner(null);
    setCommitting(true);
    commitKeyRef.current = newIdempotencyKey();
    try {
      if (mode === "create") {
        const response = await api.postRaw<ImportCommitResponse>(
          "/api/imports/assets/commit",
          file,
          {
            "Content-Type": "text/csv",
            "X-Preview-Token": preview?.preview_token ?? "",
            "Idempotency-Key": commitKeyRef.current,
          },
        );
        setResult(response);
      } else {
        const response = await api.postRaw<ImportUpdateCommitResponse>(
          "/api/imports/assets/updates/commit",
          file,
          {
            "Content-Type": "text/csv",
            "X-Preview-Token": updatePreview?.preview_token ?? "",
            "Idempotency-Key": commitKeyRef.current,
          },
        );
        setUpdateResult(response);
      }
    } catch (error) {
      setBanner(
        error instanceof ApiError
          ? `${error.message} (code: ${error.code})`
          : "Unexpected error while committing. Nothing was changed if the operation failed.",
      );
    } finally {
      setCommitting(false);
    }
  }

  function resetAll() {
    setFile(null);
    setPreview(null);
    setUpdatePreview(null);
    setResult(null);
    setUpdateResult(null);
    setBanner(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  const hasErrors =
    mode === "create"
      ? (preview?.summary.invalid ?? 0) > 0
      : (updatePreview?.summary.invalid ?? 0) > 0;

  return (
    <div className="space-y-5">
      <PageIntro
        title="Import assets (CSV)"
        description={
          mode === "create"
            ? "Import creates NEW assets only, always with status “available”. The commit is all-or-nothing: if any row is invalid, nothing is imported."
            : "Match rows by asset_tag to update EXISTING assets. Empty cells leave fields unchanged; custodian/status changes and creating locations or custodians are not possible here. The commit is all-or-nothing."
        }
        actions={
          <button
            type="button"
            onClick={downloadTemplate}
            className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
          >
            Download template
          </button>
        }
      />

      <section
        aria-label="Import mode"
        className="flex flex-wrap items-center gap-2 rounded-lg border border-zinc-200 bg-white p-4 shadow-sm"
      >
        <span className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Mode</span>
        <div className="flex gap-2">
          <button
            type="button"
            aria-pressed={mode === "create"}
            onClick={() => switchMode("create")}
            className={modeButtonClass(mode === "create")}
          >
            Create assets
          </button>
          <button
            type="button"
            aria-pressed={mode === "update"}
            onClick={() => switchMode("update")}
            className={modeButtonClass(mode === "update")}
          >
            Update existing assets
          </button>
        </div>
        <p className="w-full text-xs text-zinc-500">
          {mode === "create"
            ? "Rows with a tag that already exists are rejected."
            : "Rows with a tag that does not exist are rejected. Fill only the columns you want to change."}
        </p>
      </section>

      {banner ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {banner}
        </div>
      ) : null}

      <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
          Step 1 — Choose a CSV file
        </h2>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,text/csv"
            onChange={handleFileChange}
            aria-label="CSV file to import"
            className="block max-w-full text-sm text-zinc-700 file:mr-3 file:rounded-md file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-indigo-700 hover:file:bg-indigo-100"
          />
          <button
            type="button"
            onClick={runPreview}
            disabled={!file || previewing}
            className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {previewing ? "Checking…" : "Preview"}
          </button>
          {file ? (
            <span className="text-sm text-zinc-500">
              {file.name} · {(file.size / 1024).toFixed(1)} KB
            </span>
          ) : (
            <span className="text-sm text-zinc-500">
              UTF-8 CSV, max 1 MB and 1000 rows. A sample file ships in
              sample-data/assets-sample.csv.
            </span>
          )}
        </div>
      </section>

      {mode === "create" && preview ? (
        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Step 2 — Review the preview
            </h2>
            <p className="text-sm text-zinc-600">
              <span className="font-semibold text-emerald-700">{preview.summary.valid}</span>{" "}
              valid ·{" "}
              <span className="font-semibold text-red-700">{preview.summary.invalid}</span>{" "}
              invalid · {preview.summary.warning_count} warning(s)
            </p>
          </div>
          <p className="mt-1 text-sm text-zinc-600">
            The preview does NOT write to the database. The server will create{" "}
            {preview.summary.new_locations.length} new location(s)
            {preview.summary.new_locations.length > 0
              ? `: ${preview.summary.new_locations.join(", ")}`
              : ""}
            {" "}and {preview.summary.new_custodians.length} new custodian(s)
            {preview.summary.new_custodians.length > 0
              ? `: ${preview.summary.new_custodians.join(", ")}`
              : ""}
            .
          </p>

          <div className="mt-3 max-h-96 overflow-auto rounded-md border border-zinc-200">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="sticky top-0 bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                <tr>
                  <th scope="col" className="px-2 py-1.5">Row</th>
                  <th scope="col" className="px-2 py-1.5">Result</th>
                  <th scope="col" className="px-2 py-1.5">Tag</th>
                  <th scope="col" className="px-2 py-1.5">Name</th>
                  <th scope="col" className="px-2 py-1.5">Location</th>
                  <th scope="col" className="px-2 py-1.5">Custodian</th>
                  <th scope="col" className="px-2 py-1.5">Problems</th>
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((row) => (
                  <tr
                    key={row.row_number}
                    className={`border-t ${
                      row.result === "invalid" ? "bg-red-50/60" : "border-zinc-200"
                    }`}
                  >
                    <td className="px-2 py-1.5 font-mono text-xs text-zinc-500">
                      {row.row_number}
                    </td>
                    <td className="px-2 py-1.5">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-xs font-medium ${
                          row.result === "valid"
                            ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                            : "border-red-300 bg-red-100 text-red-800"
                        }`}
                      >
                        {row.result === "valid" ? "Valid" : "Invalid"}
                      </span>
                    </td>
                    <td className="px-2 py-1.5 font-mono">{row.asset_tag}</td>
                    <td className="px-2 py-1.5">{row.name}</td>
                    <td className="px-2 py-1.5">
                      {row.location}
                      {row.location_action === "new" ? <NewMark label="location" /> : null}
                    </td>
                    <td className="px-2 py-1.5">
                      {row.custodian || "—"}
                      {row.custodian_action === "new" ? <NewMark label="custodian" /> : null}
                    </td>
                    <td className="px-2 py-1.5 text-xs">
                      {row.errors.length > 0 ? (
                        <ul className="list-disc pl-4 text-red-700">
                          {row.errors.map((error) => (
                            <li key={error}>{error}</li>
                          ))}
                        </ul>
                      ) : null}
                      {row.warnings.map((warning) => (
                        <p key={warning} className="text-amber-800">
                          ⚠ {warning}
                        </p>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {preview.rows_truncated ? (
            <p className="mt-2 text-xs text-zinc-500">
              Showing the first {preview.rows.length} of {preview.summary.total_rows} rows.
            </p>
          ) : null}

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={runCommit}
              disabled={hasErrors || committing || Boolean(result)}
              title={
                hasErrors
                  ? "Fix the invalid rows first — commit is all-or-nothing"
                  : "Imports every valid row in one transaction"
              }
              className="rounded-md bg-emerald-700 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {committing ? "Committing…" : "Commit import"}
            </button>
            <button
              type="button"
              onClick={resetAll}
              className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
            >
              {result ? "Import another file" : "Discard"}
            </button>
            {hasErrors ? (
              <span className="text-sm text-red-700">
                Commit is disabled while rows are invalid (all-or-nothing policy).
              </span>
            ) : null}
          </div>
        </section>
      ) : null}

      {mode === "update" && updatePreview ? (
        <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Step 2 — Review the preview
            </h2>
            <p className="text-sm text-zinc-600">
              <span className="font-semibold text-indigo-700">{updatePreview.summary.update_count}</span>{" "}
              update(s) ·{" "}
              <span className="font-semibold text-zinc-600">{updatePreview.summary.no_change_count}</span>{" "}
              no-change ·{" "}
              <span className="font-semibold text-emerald-700">{updatePreview.summary.valid}</span>{" "}
              valid ·{" "}
              <span className="font-semibold text-red-700">{updatePreview.summary.invalid}</span>{" "}
              invalid · {updatePreview.summary.warning_count} warning(s)
            </p>
          </div>
          <p className="mt-1 text-sm text-zinc-600">
            The preview does NOT write to the database. The diff shown here is recomputed against
            the current data at commit time; each updated asset gets one audit row
            (asset.updated, source csv_import).
          </p>

          <div className="mt-3 max-h-96 overflow-auto rounded-md border border-zinc-200">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="sticky top-0 bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                <tr>
                  <th scope="col" className="px-2 py-1.5">Row</th>
                  <th scope="col" className="px-2 py-1.5">Result</th>
                  <th scope="col" className="px-2 py-1.5">Tag</th>
                  <th scope="col" className="px-2 py-1.5">Action</th>
                  <th scope="col" className="px-2 py-1.5">Changes</th>
                  <th scope="col" className="px-2 py-1.5">Problems</th>
                </tr>
              </thead>
              <tbody>
                {updatePreview.rows.map((row) => (
                  <tr
                    key={row.row_number}
                    className={`border-t ${
                      row.result === "invalid" ? "bg-red-50/60" : "border-zinc-200"
                    }`}
                  >
                    <td className="px-2 py-1.5 font-mono text-xs text-zinc-500">
                      {row.row_number}
                    </td>
                    <td className="px-2 py-1.5">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-xs font-medium ${
                          row.result === "valid"
                            ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                            : "border-red-300 bg-red-100 text-red-800"
                        }`}
                      >
                        {row.result === "valid" ? "Valid" : "Invalid"}
                      </span>
                    </td>
                    <td className="px-2 py-1.5 font-mono">{row.asset_tag}</td>
                    <td className="px-2 py-1.5">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-xs font-medium ${
                          row.action === "update"
                            ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                            : "border-zinc-200 bg-zinc-50 text-zinc-600"
                        }`}
                      >
                        {row.action === "update" ? "update" : "no change"}
                      </span>
                    </td>
                    <td className="px-2 py-1.5 text-xs text-zinc-700">
                      {row.changes.length > 0 ? (
                        <ul className="space-y-0.5">
                          {row.changes.map((change) => (
                            <li key={change.field} className="font-mono">
                              {change.field}:{" "}
                              <span className="text-zinc-500">
                                {change.from === null ? "empty" : change.from}
                              </span>{" "}
                              → <span className="font-medium">{change.to}</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-2 py-1.5 text-xs">
                      {row.errors.length > 0 ? (
                        <ul className="list-disc pl-4 text-red-700">
                          {row.errors.map((error) => (
                            <li key={error}>{error}</li>
                          ))}
                        </ul>
                      ) : null}
                      {row.warnings.map((warning) => (
                        <p key={warning} className="text-amber-800">
                          ⚠ {warning}
                        </p>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {updatePreview.rows_truncated ? (
            <p className="mt-2 text-xs text-zinc-500">
              Showing the first {updatePreview.rows.length} of {updatePreview.summary.total_rows}{" "}
              rows.
            </p>
          ) : null}

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={runCommit}
              disabled={hasErrors || committing || Boolean(updateResult)}
              title={
                hasErrors
                  ? "Fix the invalid rows first — commit is all-or-nothing"
                  : "Applies every valid row in one transaction"
              }
              className="rounded-md bg-emerald-700 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-600 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {committing ? "Committing…" : "Commit import"}
            </button>
            <button
              type="button"
              onClick={resetAll}
              className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
            >
              {updateResult ? "Import another file" : "Discard"}
            </button>
            {hasErrors ? (
              <span className="text-sm text-red-700">
                Commit is disabled while rows are invalid (all-or-nothing policy).
              </span>
            ) : null}
          </div>
        </section>
      ) : null}

      {mode === "create" && result ? (
        <section
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"
        >
          <p className="font-semibold">Import committed.</p>
          <p className="mt-1">
            Created {result.created_assets} asset(s), {result.created_locations} location(s) and{" "}
            {result.created_custodians} custodian(s). All rows were imported in a single
            transaction; a retry with the same file and key is a no-op (idempotent).
          </p>
          <p className="mt-1">
            Open the asset list to see the imported devices.{" "}
            <Link to="/assets" className="underline">
              Go to assets
            </Link>
          </p>
        </section>
      ) : null}

      {mode === "update" && updateResult ? (
        <section
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900"
        >
          <p className="font-semibold">Update committed.</p>
          <p className="mt-1">
            Updated {updateResult.updated_assets} asset(s); {updateResult.unchanged_rows} row(s)
            needed no changes and were skipped. All changes landed in a single transaction; each
            updated asset has one asset.updated audit row. A retry with the same file and key is a
            no-op (idempotent).
          </p>
          <p className="mt-1">
            <Link to="/assets" className="underline">
              Go to assets
            </Link>{" "}
            or{" "}
            <Link to="/audit" className="underline">
              review the audit trail
            </Link>
            .
          </p>
        </section>
      ) : null}

      <p className="text-xs text-zinc-500">
        {mode === "create"
          ? "Import cannot change existing assets, create assignments, or import retired devices."
          : "Updates cannot change the custodian or status (use the workflows), create locations or custodians, or modify retired assets."}
      </p>
    </div>
  );
}
