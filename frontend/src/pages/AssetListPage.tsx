import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { Asset, AssetCondition, AssetStatus, Custodian, Location, Page } from "../api/types";
import { ConditionBadge, StatusBadge } from "../components/Badge";
import { PageIntro } from "../components/PageIntro";
import { Pagination } from "../components/Pagination";
import { SelectField, TextField } from "../components/form";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { useApiData } from "../hooks/useApiData";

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
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                <tr>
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
