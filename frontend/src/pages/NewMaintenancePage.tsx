import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import type { Asset, MaintenanceType } from "../api/types";
import { PageIntro } from "../components/PageIntro";
import { SelectField, TextAreaField, TextField } from "../components/form";
import { ErrorState, LoadingBlock } from "../components/states";
import { newIdempotencyKey } from "../lib/format";
import { useApiData } from "../hooks/useApiData";
import { ApiError, api } from "../api/client";

export default function NewMaintenancePage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const assetId = Number(id);
  const valid = id !== undefined && Number.isInteger(assetId) && assetId > 0;
  const assetQuery = useApiData<Asset>(valid ? `/api/assets/${assetId}` : null);

  const [type, setType] = useState<MaintenanceType>("inspection");
  const [summary, setSummary] = useState("");
  const [requiresDowntime, setRequiresDowntime] = useState(false);
  const [reportedIssue, setReportedIssue] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [cost, setCost] = useState("");
  const [currency, setCurrency] = useState("");
  const [notes, setNotes] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [idempotencyKey] = useState(() => newIdempotencyKey());

  if (!valid) {
    return (
      <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-700">
        Invalid asset link.{" "}
        <Link to="/assets" className="underline">
          Back to assets
        </Link>
      </div>
    );
  }
  if (assetQuery.loading) return <LoadingBlock label="Loading asset…" />;
  if (assetQuery.error) return <ErrorState error={assetQuery.error} onRetry={assetQuery.retry} />;
  const asset = assetQuery.data;
  if (!asset) return null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting) return;
    setBanner(null);
    const clientErrors: Record<string, string> = {};
    if (!summary.trim()) clientErrors.summary = "Summary is required.";
    if ((cost !== "") !== (currency !== "")) {
      clientErrors.currency = "Provide cost and currency together, or leave both empty.";
    } else if (cost !== "" && (!/^\d+$/.test(cost.trim()) || Number(cost) < 0)) {
      clientErrors.currency = "Cost must be a non-negative integer of minor units.";
    }
    setErrors(clientErrors);
    if (Object.keys(clientErrors).length > 0) return;

    setSubmitting(true);
    try {
      const body: Record<string, unknown> = {
        type,
        summary: summary.trim(),
        requires_downtime: type === "repair" ? requiresDowntime : false,
      };
      if (reportedIssue.trim()) body.reported_issue = reportedIssue.trim();
      if (followUp) body.follow_up_due_on = followUp;
      if (cost !== "" && currency !== "") {
        body.cost_minor_units = Number(cost.trim());
        body.currency = currency.trim().toUpperCase();
      }
      if (notes.trim()) body.notes = notes.trim();

      const created = await api.post<{ maintenance: { id: number } }>(
        `/api/assets/${assetId}/maintenance`,
        body,
        { headers: { "Idempotency-Key": idempotencyKey } },
      );
      navigate(`/maintenance/${created.maintenance.id}`);
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldError = error.fieldErrors.find((item) =>
          ["summary", "currency", "cost_minor_units", "requires_downtime", "type"].includes(item.field),
        );
        if (fieldError) setErrors({ [fieldError.field]: fieldError.message });
        else setBanner(`${error.message} (code: ${error.code})`);
      } else {
        setBanner("Unexpected error. Your input is preserved — you can retry.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      <PageIntro
        title="Log maintenance"
        description={`Asset ${asset.asset_tag} · ${asset.name}`}
        actions={
          <Link
            to={`/assets/${assetId}`}
            className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm font-medium text-zinc-700 shadow-sm hover:bg-zinc-50"
          >
            Cancel
          </Link>
        }
      />

      {banner ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {banner}
        </div>
      ) : null}
      {asset.status === "retired" ? (
        <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          This asset is retired — the server will reject maintenance records for it.
        </div>
      ) : null}

      <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <div className="grid gap-4 md:grid-cols-2">
          <SelectField
            id="maintenance-type"
            label="Type"
            required
            value={type}
            onChange={(v) => setType(v as MaintenanceType)}
            options={[
              { value: "inspection", label: "Inspection" },
              { value: "preventive", label: "Preventive maintenance" },
              { value: "repair", label: "Repair" },
            ]}
          />
          <TextField
            id="maintenance-summary"
            label="Summary"
            required
            value={summary}
            onChange={setSummary}
            error={errors.summary}
            hint="One line describing the work, e.g. “Cooling fan replacement”."
          />
        </div>
        {type === "repair" ? (
          <div className="mt-4 flex items-start gap-2">
            <input
              id="maintenance-downtime"
              type="checkbox"
              checked={requiresDowntime}
              onChange={(event) => setRequiresDowntime(event.target.checked)}
              className="mt-1 h-4 w-4 rounded border-zinc-300"
            />
            <label htmlFor="maintenance-downtime" className="text-sm text-zinc-700">
              Requires downtime{" "}
              <span className="text-xs text-zinc-500">
                — takes the asset out of service (status becomes “Under maintenance” until the
                repair is completed or cancelled)
              </span>
            </label>
          </div>
        ) : null}
      </section>

      <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
        <div className="grid gap-4 md:grid-cols-2">
          <TextAreaField
            id="maintenance-issue"
            label="Reported issue"
            rows={3}
            value={reportedIssue}
            onChange={setReportedIssue}
          />
          <TextField
            id="maintenance-follow-up"
            label="Follow-up due on"
            type="date"
            value={followUp}
            onChange={setFollowUp}
          />
          <TextField
            id="maintenance-cost"
            label="Cost (minor units)"
            type="text"
            value={cost}
            onChange={setCost}
            error={errors.currency}
            hint="Integer, e.g. 150000 = 1,500.00"
          />
          <TextField
            id="maintenance-currency"
            label="Currency"
            type="text"
            value={currency}
            onChange={setCurrency}
            hint="3 letters, e.g. IDR or USD"
          />
        </div>
        <div className="mt-4">
          <TextAreaField
            id="maintenance-notes"
            label="Notes"
            rows={2}
            value={notes}
            onChange={setNotes}
          />
        </div>
      </section>

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={submitting}
          className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting ? "Saving…" : "Log maintenance record"}
        </button>
      </div>
    </form>
  );
}
