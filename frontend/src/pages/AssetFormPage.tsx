import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import type { Asset, AssetCondition, Custodian, Location } from "../api/types";
import { PageIntro } from "../components/PageIntro";
import { SelectField, TextAreaField, TextField } from "../components/form";
import { ErrorState, LoadingBlock } from "../components/states";
import { useApiData } from "../hooks/useApiData";
import { ApiError, api } from "../api/client";

export interface AssetFormFields {
  asset_tag: string;
  name: string;
  category: string;
  manufacturer: string;
  model: string;
  serial_number: string;
  specifications: string;
  location_id: string;
  custodian_id: string;
  condition: AssetCondition;
  purchase_date: string;
  warranty_expires_on: string;
  next_maintenance_due_on: string;
  notes: string;
}

export const EMPTY_FIELDS: AssetFormFields = {
  asset_tag: "",
  name: "",
  category: "",
  manufacturer: "",
  model: "",
  serial_number: "",
  specifications: "",
  location_id: "",
  custodian_id: "",
  condition: "unknown",
  purchase_date: "",
  warranty_expires_on: "",
  next_maintenance_due_on: "",
  notes: "",
};

export const ASSET_TAG_PATTERN = /^[A-Z0-9][A-Z0-9 ._/-]{0,63}$/;

export function hydrateFields(asset: Asset): AssetFormFields {
  return {
    asset_tag: asset.asset_tag,
    name: asset.name,
    category: asset.category,
    manufacturer: asset.manufacturer ?? "",
    model: asset.model ?? "",
    serial_number: asset.serial_number ?? "",
    specifications: asset.specifications ?? "",
    location_id: String(asset.location.id),
    custodian_id: asset.custodian ? String(asset.custodian.id) : "",
    condition: asset.condition,
    purchase_date: asset.purchase_date ?? "",
    warranty_expires_on: asset.warranty_expires_on ?? "",
    next_maintenance_due_on: asset.next_maintenance_due_on ?? "",
    notes: asset.notes ?? "",
  };
}

export function validateAssetForm(
  fields: AssetFormFields,
  isEdit: boolean,
): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!isEdit) {
    const tag = fields.asset_tag.trim().toUpperCase();
    if (!tag) errors.asset_tag = "Asset tag is required.";
    else if (!ASSET_TAG_PATTERN.test(tag))
      errors.asset_tag =
        "Use letters, digits, spaces, dots, dashes, underscores or slashes; max 64 characters.";
  }
  if (!fields.name.trim()) errors.name = "Name is required.";
  else if (fields.name.trim().length > 200)
    errors.name = "Keep the name at 200 characters or fewer.";
  if (!fields.category.trim()) errors.category = "Category is required.";
  else if (fields.category.trim().length > 100)
    errors.category = "Keep the category at 100 characters or fewer.";
  if (!fields.location_id) errors.location_id = "Location is required.";
  if (fields.manufacturer.length > 120)
    errors.manufacturer = "Keep the manufacturer at 120 characters or fewer.";
  if (fields.model.length > 120) errors.model = "Keep the model at 120 characters or fewer.";
  if (fields.serial_number.length > 120)
    errors.serial_number = "Keep the serial number at 120 characters or fewer.";
  if (fields.specifications.length > 2000)
    errors.specifications = "Keep specifications at 2000 characters or fewer.";
  if (fields.notes.length > 2000) errors.notes = "Keep notes at 2000 characters or fewer.";
  if (
    fields.purchase_date &&
    fields.warranty_expires_on &&
    fields.warranty_expires_on < fields.purchase_date
  ) {
    errors.warranty_expires_on = "Warranty expiry cannot be earlier than the purchase date.";
  }
  return errors;
}

function optionalText(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

export function buildCreatePayload(fields: AssetFormFields): Record<string, unknown> {
  return {
    asset_tag: fields.asset_tag.trim().toUpperCase(),
    name: fields.name.trim(),
    category: fields.category.trim(),
    manufacturer: optionalText(fields.manufacturer),
    model: optionalText(fields.model),
    serial_number: optionalText(fields.serial_number),
    specifications: optionalText(fields.specifications),
    location_id: Number(fields.location_id),
    custodian_id: fields.custodian_id ? Number(fields.custodian_id) : null,
    condition: fields.condition,
    purchase_date: fields.purchase_date || null,
    warranty_expires_on: fields.warranty_expires_on || null,
    next_maintenance_due_on: fields.next_maintenance_due_on || null,
    notes: optionalText(fields.notes),
  };
}

export function buildUpdatePayload(
  fields: AssetFormFields,
  version: number,
): Record<string, unknown> {
  // asset_tag is immutable after creation and custodian changes belong to the
  // assignment workflow — both are deliberately excluded from this payload.
  return {
    version,
    name: fields.name.trim(),
    category: fields.category.trim(),
    manufacturer: optionalText(fields.manufacturer),
    model: optionalText(fields.model),
    serial_number: optionalText(fields.serial_number),
    specifications: optionalText(fields.specifications),
    location_id: Number(fields.location_id),
    condition: fields.condition,
    purchase_date: fields.purchase_date || null,
    warranty_expires_on: fields.warranty_expires_on || null,
    next_maintenance_due_on: fields.next_maintenance_due_on || null,
    notes: optionalText(fields.notes),
  };
}

interface ConflictInfo {
  serverVersion: number;
  current: Asset | null;
}

const submitButtonClass =
  "rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60";
const cancelButtonClass =
  "rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50";

export default function AssetFormPage() {
  const params = useParams();
  const isEdit = params.id !== undefined;
  const assetId = isEdit ? Number(params.id) : null;
  const navigate = useNavigate();

  const assetQuery = useApiData<Asset>(isEdit && assetId ? `/api/assets/${assetId}` : null);
  const locationsQuery = useApiData<Location[]>("/api/locations");
  const custodiansQuery = useApiData<Custodian[]>("/api/custodians");

  const [fields, setFields] = useState<AssetFormFields>(EMPTY_FIELDS);
  const [version, setVersion] = useState<number | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [conflict, setConflict] = useState<ConflictInfo | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (assetQuery.data) {
      setFields(hydrateFields(assetQuery.data));
      setVersion(assetQuery.data.version);
    }
  }, [assetQuery.data]);

  function setField<K extends keyof AssetFormFields>(key: K, value: AssetFormFields[K]) {
    setFields((previous) => ({ ...previous, [key]: value }));
    setErrors((previous) => {
      if (!(key in previous)) return previous;
      const next = { ...previous };
      delete next[key];
      return next;
    });
  }

  async function doSubmit(overrideVersion?: number) {
    setBanner(null);
    setConflict(null);
    const clientErrors = validateAssetForm(fields, isEdit);
    if (Object.keys(clientErrors).length > 0) {
      setErrors(clientErrors);
      return;
    }
    setSubmitting(true);
    try {
      if (isEdit && assetId) {
        const effectiveVersion = overrideVersion ?? version;
        if (effectiveVersion === null) {
          setBanner("Missing version information — reload the form and try again.");
          return;
        }
        const updated = await api.patch<Asset>(
          `/api/assets/${assetId}`,
          buildUpdatePayload(fields, effectiveVersion),
        );
        navigate(`/assets/${updated.id}`);
      } else {
        const created = await api.post<Asset>("/api/assets", buildCreatePayload(fields));
        navigate(`/assets/${created.id}`);
      }
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 422 && error.fieldErrors.length > 0) {
          const mapped: Record<string, string> = {};
          for (const item of error.fieldErrors) {
            if (!(item.field in mapped)) mapped[item.field] = item.message;
          }
          setErrors(mapped);
          setBanner("Please fix the highlighted fields.");
        } else if (error.status === 409 && error.code === "version_conflict") {
          setConflict({
            serverVersion: Number(error.details?.current_version ?? 0),
            current: (error.details?.current as Asset | undefined) ?? null,
          });
        } else {
          setBanner(`${error.message} (code: ${error.code})`);
        }
      } else {
        setBanner("Unexpected error while saving. Your input is preserved — you can retry.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!submitting) await doSubmit();
  }

  function discardDraftAndReload() {
    setConflict(null);
    setErrors({});
    setBanner(null);
    assetQuery.retry();
  }

  function keepDraftAndSaveOverLatest() {
    if (conflict?.current) void doSubmit(conflict.current.version);
  }

  if (isEdit && assetQuery.loading) return <LoadingBlock label="Loading asset…" />;
  if (isEdit && assetQuery.error) {
    return <ErrorState error={assetQuery.error} onRetry={assetQuery.retry} />;
  }

  const locationOptions = (locationsQuery.data ?? []).map((l) => ({
    value: String(l.id),
    label: l.name,
  }));
  const custodianOptions = [
    { value: "", label: "Unassigned" },
    ...(custodiansQuery.data ?? [])
      .filter((c) => c.active)
      .map((c) => ({
        value: String(c.id),
        label: `${c.display_name} (${c.department ?? "no department"})`,
      })),
  ];

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      <PageIntro
        title={isEdit ? "Edit asset" : "Add asset"}
        description={
          isEdit ? assetQuery.data?.asset_tag : "Register a new device in the inventory."
        }
        actions={
          <Link
            to={isEdit && assetId ? `/assets/${assetId}` : "/assets"}
            className={cancelButtonClass}
          >
            Cancel
          </Link>
        }
      />

      {banner ? (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          {banner}
        </div>
      ) : null}

      {conflict ? (
        <div
          role="alert"
          className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"
        >
          <p className="font-semibold">
            This asset changed on the server while you were editing.
          </p>
          <p className="mt-1">
            Server version: {conflict.serverVersion} · your draft was based on version {version}.
            Current name on the server: {conflict.current?.name ?? "unknown"}.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={discardDraftAndReload}
              className="rounded-md border border-amber-400 bg-white px-3 py-1.5 text-sm font-medium text-amber-900 hover:bg-amber-100"
            >
              Discard my draft and reload latest
            </button>
            <button
              type="button"
              onClick={keepDraftAndSaveOverLatest}
              className="rounded-md bg-amber-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-500"
            >
              Keep my draft and save over the latest version
            </button>
          </div>
        </div>
      ) : null}

      <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
          Identification
        </h2>
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          {isEdit ? (
            <div>
              <span className="mb-1 block text-sm font-medium text-zinc-700">Asset tag</span>
              <p className="rounded-md border border-zinc-200 bg-zinc-100 px-3 py-2 font-mono text-sm text-zinc-500">
                {fields.asset_tag || "—"}
              </p>
              <p className="mt-1 text-xs text-zinc-500">
                Asset tags are immutable after creation.
              </p>
            </div>
          ) : (
            <TextField
              id="asset_tag"
              label="Asset tag"
              required
              value={fields.asset_tag}
              onChange={(v) => setField("asset_tag", v)}
              error={errors.asset_tag}
              hint="Stored uppercase — “it-001” becomes “IT-001”."
            />
          )}
          <TextField
            id="name"
            label="Name"
            required
            value={fields.name}
            onChange={(v) => setField("name", v)}
            error={errors.name}
          />
          <TextField
            id="category"
            label="Category"
            required
            value={fields.category}
            onChange={(v) => setField("category", v)}
            error={errors.category}
            hint="e.g. Laptop, Monitor, Network"
          />
          <TextField
            id="manufacturer"
            label="Manufacturer"
            value={fields.manufacturer}
            onChange={(v) => setField("manufacturer", v)}
            error={errors.manufacturer}
          />
          <TextField
            id="model"
            label="Model"
            value={fields.model}
            onChange={(v) => setField("model", v)}
            error={errors.model}
          />
          <TextField
            id="serial_number"
            label="Serial number"
            value={fields.serial_number}
            onChange={(v) => setField("serial_number", v)}
            error={errors.serial_number}
            hint="Blank becomes empty; duplicates are allowed."
          />
          <div className="md:col-span-2">
            <TextAreaField
              id="specifications"
              label="Specifications"
              rows={3}
              value={fields.specifications}
              onChange={(v) => setField("specifications", v)}
              error={errors.specifications}
            />
          </div>
          <SelectField
            id="condition"
            label="Condition"
            value={fields.condition}
            onChange={(v) => setField("condition", v as AssetCondition)}
            options={[
              { value: "good", label: "Good" },
              { value: "fair", label: "Fair" },
              { value: "poor", label: "Poor" },
              { value: "unknown", label: "Unknown" },
            ]}
            error={errors.condition}
            hint="Physical condition is kept separate from operational status."
          />
        </div>
      </section>

      <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
          Responsibility
        </h2>
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          <SelectField
            id="location_id"
            label="Location"
            required
            value={fields.location_id}
            onChange={(v) => setField("location_id", v)}
            options={locationOptions}
            error={errors.location_id}
            disabled={locationsQuery.loading}
          />
          {isEdit ? (
            <div>
              <span className="mb-1 block text-sm font-medium text-zinc-700">Custodian</span>
              <p className="rounded-md border border-zinc-200 bg-zinc-100 px-3 py-2 text-sm text-zinc-500">
                {assetQuery.data?.custodian?.display_name ?? "Unassigned"}
              </p>
              <p className="mt-1 text-xs text-zinc-500">
                Custodian changes will be handled by the assignment workflow (planned milestone).
              </p>
            </div>
          ) : (
            <SelectField
              id="custodian_id"
              label="Custodian"
              value={fields.custodian_id}
              onChange={(v) => setField("custodian_id", v)}
              options={custodianOptions}
              error={errors.custodian_id}
              disabled={custodiansQuery.loading}
            />
          )}
        </div>
      </section>

      <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Schedule</h2>
        <div className="mt-3 grid gap-4 md:grid-cols-3">
          <TextField
            id="purchase_date"
            label="Purchase date"
            type="date"
            value={fields.purchase_date}
            onChange={(v) => setField("purchase_date", v)}
            error={errors.purchase_date}
          />
          <TextField
            id="warranty_expires_on"
            label="Warranty expires on"
            type="date"
            value={fields.warranty_expires_on}
            onChange={(v) => setField("warranty_expires_on", v)}
            error={errors.warranty_expires_on}
          />
          <TextField
            id="next_maintenance_due_on"
            label="Next maintenance due on"
            type="date"
            value={fields.next_maintenance_due_on}
            onChange={(v) => setField("next_maintenance_due_on", v)}
            error={errors.next_maintenance_due_on}
          />
        </div>
        <div className="mt-4">
          <TextAreaField
            id="notes"
            label="Notes"
            rows={3}
            value={fields.notes}
            onChange={(v) => setField("notes", v)}
            error={errors.notes}
          />
        </div>
      </section>

      <div className="flex items-center justify-end gap-3">
        <span className="mr-auto text-xs text-zinc-500">
          {locationsQuery.loading || custodiansQuery.loading
            ? "Loading reference data…"
            : isEdit
              ? `Form version: ${version ?? "?"}`
              : "New asset"}
        </span>
        <button
          type="submit"
          disabled={submitting || locationsQuery.loading || custodiansQuery.loading}
          className={submitButtonClass}
        >
          {submitting ? "Saving…" : isEdit ? "Save changes" : "Create asset"}
        </button>
      </div>
    </form>
  );
}
