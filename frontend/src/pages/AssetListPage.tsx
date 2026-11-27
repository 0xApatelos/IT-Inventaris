import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type {
  Asset,
  AssetCondition,
  AssetStatus,
  BulkTransferResult,
  Custodian,
  Location,
  Page,
} from "../api/types";
import { ApiError, api } from "../api/client";
import { ConditionBadge, StatusBadge } from "../components/Badge";
import { PageIntro } from "../components/PageIntro";
import { Pagination } from "../components/Pagination";
import { SelectField, TextField } from "../components/form";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { useApiData } from "../hooks/useApiData";
import { newIdempotencyKey } from "../lib/format";

const STATUS_OPTIONS: { value: AssetStatus; label: string }[] = [
  { value: "available", label: "Available" },
  { value: "in_use", label: "In use" },
  { value: "under_maintenance", label: "Under maintenance" },
  { value: "retired", label: "Retired" },
];

const CONDITION_OPTIONS: { value: AssetCondition; label: string }[] = [
  { value: "good", label: "Good" },
  { value: "fair", label: "Fair" },
  { value: "poor", label: "Poor" },
  { value: "unknown", label: "Unknown" },
];

const SORTABLE_COLUMNS = [
  { key: "asset_tag", label: "Tag" },
  { key: "name", label: "Name" },
  { key: "category", label: "Category" },
  { key: "status", label: "Status" },
  { key: "condition", label: "Condition" },
  { key: "updated_at", label: "Updated" },
] as const;

type SortableKey = (typeof SORTABLE_COLUMNS)[number]["key"];

const PAGE_SIZE_OPTIONS = [
  { value: "10", label: "10 / page" },
  { value: "20", label: "20 / page" },
  { value: "50", label: "50 / page" },
];

export default function AssetListPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const q = searchParams.get("q") ?? "";
  const status = searchParams.get("status") ?? "";
  const condition = searchParams.get("condition") ?? "";
  const category = searchParams.get("category") ?? "";
  const locationId = searchParams.get("location_id") ?? "";
  const custodianId = searchParams.get("custodian_id") ?? "";
  const sort = searchParams.get("sort") ?? "asset_tag";
  const order = searchParams.get("order") === "desc" ? "desc" : "asc";
  const page = Math.max(1, Number(searchParams.get("page") ?? "1") || 1);
  const pageSize = searchParams.get("page_size") ?? "20";

  function updateParams(changes: Record<string, string | null>, options?: { resetPage?: boolean }) {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    }
    if (options?.resetPage) next.delete("page");
    setSearchParams(next);
  }

  const [qInput, setQInput] = useState(q);
  useEffect(() => setQInput(q), [q]);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (qInput !== q) updateParams({ q: qInput }, { resetPage: true });
    }, 300);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qInput, q]);

  const queryString = useMemo(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (status) params.set("status", status);
    if (condition) params.set("condition", condition);
    if (category) params.set("category", category);
    if (locationId) params.set("location_id", locationId);
    if (custodianId) params.set("custodian_id", custodianId);
    params.set("sort", sort);
    params.set("order", order);
    params.set("page", String(page));
    params.set("page_size", pageSize);
    return params.toString();
  }, [q, status, condition, category, locationId, custodianId, sort, order, page, pageSize]);

  const assetsQuery = useApiData<Page<Asset>>(`/api/assets?${queryString}`);
  const facetsQuery = useApiData<{ categories: string[] }>("/api/assets/facets");
  const locationsQuery = useApiData<Location[]>("/api/locations");
  const custodiansQuery = useApiData<Custodian[]>("/api/custodians");

  function toggleSort(key: SortableKey) {
    if (sort === key) updateParams({ sort: key, order: order === "asc" ? "desc" : "asc" });
    else updateParams({ sort: key, order: "asc" });
  }

  function resetFilters() {
    setQInput("");
    setSearchParams({});
  }

  const filtersActive = Boolean(q || status || condition || category || locationId || custodianId);
  const data = assetsQuery.data;
  const items = data?.items ?? [];

  // ------------------------------------------------ bulk transfer (ADR 0015)
  // Selection is page-scoped on purpose: a batch should be reviewed from the
  // rows the operator actually sees.
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkTargetId, setBulkTargetId] = useState("");
  const [bulkReason, setBulkReason] = useState("");
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [bulkSubmitting, setBulkSubmitting] = useState(false);
  const [bulkResult, setBulkResult] = useState<BulkTransferResult | null>(null);

  useEffect(() => {
    // Filters/page changed → the visible rows changed → drop the selection.
    setSelectedIds(new Set());
    setBulkOpen(false);
    setBulkResult(null);
    setBulkError(null);
  }, [queryString]);

  function toggleSelected(id: number) {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const allVisibleSelected = items.length > 0 && items.every((asset) => selectedIds.has(asset.id));
  const selectedCount = selectedIds.size;

  function resetBulkForm() {
    setBulkTargetId("");
    setBulkReason("");
    setBulkError(null);
    setBulkResult(null);
  }

  async function submitBulkTransfer() {
    if (bulkSubmitting || bulkTargetId === "" || bulkReason.trim() === "") return;
    setBulkError(null);
    setBulkSubmitting(true);
    try {
      const result = await api.post<BulkTransferResult>("/api/assets/bulk-transfer", {
        asset_ids: [...selectedIds],
        target_custodian_id: Number(bulkTargetId),
        reason: bulkReason,
      }, { headers: { "Idempotency-Key": newIdempotencyKey() } });
      setBulkResult(result);
      assetsQuery.retry();
    } catch (error) {
      setBulkError(
        error instanceof ApiError
          ? `${error.message} (code: ${error.code})`
          : "Unexpected error during the bulk transfer.",
      );
    } finally {
      setBulkSubmitting(false);
    }
  }

  // Export follows the ACTIVE FILTERS (not the page) and includes ALL
  // matching rows — documented next to the button.
  const exportHref = useMemo(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (status) params.set("status", status);
    if (condition) params.set("condition", condition);
    if (category) params.set("category", category);
    if (locationId) params.set("location_id", locationId);
    if (custodianId) params.set("custodian_id", custodianId);
    const query = params.toString();
    return query ? `/api/exports/assets.csv?${query}` : "/api/exports/assets.csv";
  }, [q, status, condition, category, locationId, custodianId]);

  const sortAria = (key: SortableKey) =>
    sort === key ? (order === "asc" ? "ascending" : "descending") : "none";
  const sortArrow = (key: SortableKey) => (sort === key ? (order === "asc" ? "▲" : "▼") : "");

  return (
    <div className="space-y-5">
      <PageIntro
        title="Assets"
        description="Search, filter, and open devices. Filters, sorting, and the page are stored in the URL."
        actions={
          <>
            <a
              href={exportHref}
              title="Exports ALL rows matching the current filters (not just this page), ordered by tag."
              className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
            >
              Export CSV
            </a>
            <Link
              to="/assets/new"
              className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500"
            >
              Add asset
            </Link>
          </>
        }
      />

      <section
        aria-label="Filters"
        className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm"
      >
        <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-6">
          <TextField
            id="filter-q"
            label="Search"
            type="search"
            value={qInput}
            onChange={setQInput}
            placeholder="Tag, name, or serial"
          />
          <SelectField
            id="filter-status"
            label="Status"
            value={status}
            onChange={(v) => updateParams({ status: v }, { resetPage: true })}
            options={STATUS_OPTIONS}
            blankOption="All statuses"
          />
          <SelectField
            id="filter-condition"
            label="Condition"
            value={condition}
            onChange={(v) => updateParams({ condition: v }, { resetPage: true })}
            options={CONDITION_OPTIONS}
            blankOption="All conditions"
          />
          <SelectField
            id="filter-category"
            label="Category"
            value={category}
            onChange={(v) => updateParams({ category: v }, { resetPage: true })}
            options={(facetsQuery.data?.categories ?? []).map((c) => ({ value: c, label: c }))}
            blankOption="All categories"
          />
          <SelectField
            id="filter-location"
            label="Location"
            value={locationId}
            onChange={(v) => updateParams({ location_id: v }, { resetPage: true })}
            options={(locationsQuery.data ?? []).map((l) => ({ value: String(l.id), label: l.name }))}
            blankOption="All locations"
          />
          <SelectField
            id="filter-custodian"
            label="Custodian"
            value={custodianId}
            onChange={(v) => updateParams({ custodian_id: v }, { resetPage: true })}
            options={(custodiansQuery.data ?? []).map((c) => ({
              value: String(c.id),
              label: c.display_name,
            }))}
            blankOption="All custodians"
          />
        </div>
        {filtersActive ? (
          <div className="mt-3 flex justify-end">
            <button
              type="button"
              onClick={resetFilters}
              className="text-sm font-medium text-indigo-700 hover:underline"
            >
              Reset filters
            </button>
          </div>
        ) : null}
      </section>

      {selectedCount > 0 && !bulkResult ? (
        <div
          role="region"
          aria-label="Bulk actions"
          className="flex flex-wrap items-center gap-3 rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-sm"
        >
          <span className="font-medium text-indigo-900">
            {selectedCount} asset(s) selected on this page.
          </span>
          <button
            type="button"
            onClick={() => {
              setBulkError(null);
              setBulkOpen(true);
            }}
            className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500"
          >
            Transfer selected…
          </button>
          <button
            type="button"
            onClick={() => setSelectedIds(new Set())}
            className="text-sm font-medium text-indigo-700 hover:underline"
          >
            Clear selection
          </button>
        </div>
      ) : null}

      {bulkOpen ? (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-zinc-900/40 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Transfer selected assets"
            className="w-full max-w-md rounded-lg border border-zinc-200 bg-white p-5 shadow-lg"
          >
            <h2 className="text-base font-semibold text-zinc-900">Transfer selected assets</h2>
            <p className="mt-1 text-sm text-zinc-600">
              Moves {selectedCount} asset(s) to one target custodian in a single audited
              operation. Assets that cannot transfer (retired, under maintenance, unassigned, or
              already at the target) are skipped with a reason — nothing else changes.
            </p>

            {bulkError ? (
              <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                {bulkError}
              </div>
            ) : null}

            {bulkResult ? (
              <div role="status" className="mt-4 space-y-3">
                <p className="text-sm font-semibold text-emerald-800">
                  Bulk transfer committed: {bulkResult.transferred_count} transferred,{" "}
                  {bulkResult.skipped_count} skipped.
                </p>
                {bulkResult.skipped.length > 0 ? (
                  <ul className="space-y-1 text-xs text-zinc-600">
                    {bulkResult.skipped.map((item) => (
                      <li key={item.asset_id}>
                        <span className="font-mono">{item.asset_tag}</span> — {item.reason}
                      </li>
                    ))}
                  </ul>
                ) : null}
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => {
                      setBulkOpen(false);
                      setSelectedIds(new Set());
                      resetBulkForm();
                    }}
                    className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
                  >
                    Close
                  </button>
                </div>
              </div>
            ) : (
              <form
                className="mt-4 space-y-3"
                onSubmit={(event) => {
                  event.preventDefault();
                  void submitBulkTransfer();
                }}
              >
                <SelectField
                  id="bulk-target-custodian"
                  label="Target custodian"
                  value={bulkTargetId}
                  onChange={setBulkTargetId}
                  options={(custodiansQuery.data ?? []).map((custodian) => ({
                    value: String(custodian.id),
                    label: custodian.active
                      ? custodian.display_name
                      : `${custodian.display_name} (inactive)`,
                  }))}
                  blankOption="Choose a custodian…"
                />
                <TextField
                  id="bulk-reason"
                  label="Reason"
                  value={bulkReason}
                  onChange={setBulkReason}
                  placeholder="e.g. offboarding — handover to replacement"
                  required
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setBulkOpen(false);
                      setBulkError(null);
                    }}
                    className="rounded-md border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={bulkSubmitting || bulkTargetId === "" || bulkReason.trim() === ""}
                    className="rounded-md bg-emerald-700 px-3 py-1.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-600 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {bulkSubmitting ? "Transferring…" : "Transfer"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      ) : null}

      {assetsQuery.loading ? (
        <LoadingBlock label="Loading assets…" />
      ) : assetsQuery.error ? (
        <ErrorState error={assetsQuery.error} onRetry={assetsQuery.retry} />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title={filtersActive ? "No assets match the current filters." : "No assets yet."}
          hint={
            filtersActive
              ? "Try different keywords or clear the filters."
              : "Register your first device with the “Add asset” button."
          }
        />
      ) : (
        <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                <tr>
                  <th scope="col" className="px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label="Select all assets on this page"
                      checked={allVisibleSelected}
                      onChange={() =>
                        setSelectedIds(
                          allVisibleSelected
                            ? new Set()
                            : new Set(items.map((asset) => asset.id)),
                        )
                      }
                      className="h-4 w-4"
                    />
                  </th>
                  {SORTABLE_COLUMNS.map((column) => (
                    <th
                      key={column.key}
                      scope="col"
                      className="px-3 py-2"
                      aria-sort={sortAria(column.key)}
                    >
                      <button
                        type="button"
                        className="inline-flex items-center gap-1 font-medium hover:text-indigo-700"
                        onClick={() => toggleSort(column.key)}
                      >
                        {column.label}
                        <span aria-hidden="true">{sortArrow(column.key)}</span>
                      </button>
                    </th>
                  ))}
                  <th scope="col" className="px-3 py-2">
                    Location
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Custodian
                  </th>
                </tr>
              </thead>
              <tbody>
                {items.map((asset) => (
                  <tr key={asset.id} className="border-t border-zinc-200 hover:bg-zinc-50">
                    <td className="px-3 py-2">
                      <input
                        type="checkbox"
                        aria-label={`Select ${asset.asset_tag}`}
                        checked={selectedIds.has(asset.id)}
                        onChange={() => toggleSelected(asset.id)}
                        className="h-4 w-4"
                      />
                    </td>
                    <td className="px-3 py-2 font-mono text-indigo-700">
                      <Link to={`/assets/${asset.id}`} className="hover:underline">
                        {asset.asset_tag}
                      </Link>
                    </td>
                    <td className="px-3 py-2 font-medium text-zinc-900">{asset.name}</td>
                    <td className="px-3 py-2 text-zinc-600">{asset.category}</td>
                    <td className="px-3 py-2">
                      <StatusBadge status={asset.status} />
                    </td>
                    <td className="px-3 py-2">
                      <ConditionBadge condition={asset.condition} />
                    </td>
                    <td className="px-3 py-2 text-zinc-600">{asset.location.name}</td>
                    <td className="px-3 py-2 text-zinc-600">
                      {asset.custodian?.display_name ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-zinc-200 px-3 py-3">
            <Pagination
              page={data.page}
              totalPages={data.total_pages}
              total={data.total}
              noun="assets"
              onPage={(p) => updateParams({ page: String(p) })}
            />
            <div className="mt-3 max-w-40">
              <SelectField
                id="page-size"
                label="Page size"
                value={pageSize}
                onChange={(v) => updateParams({ page_size: v }, { resetPage: true })}
                options={PAGE_SIZE_OPTIONS}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
