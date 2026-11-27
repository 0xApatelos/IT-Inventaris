import { useState, type FormEvent } from "react";
import { ApiError, api } from "../api/client";
import type { Custodian, Location } from "../api/types";
import { PageIntro } from "../components/PageIntro";
import { TextField } from "../components/form";
import { EmptyState, ErrorState, LoadingBlock } from "../components/states";
import { useApiData } from "../hooks/useApiData";

const addFormButton =
  "rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60";

function LocationsPanel() {
  const list = useApiData<Location[]>("/api/locations");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    setBanner(null);
    const clientErrors: Record<string, string> = {};
    if (!name.trim()) clientErrors.name = "Name is required.";
    else if (name.trim().length > 120)
      clientErrors.name = "Keep the name at 120 characters or fewer.";
    if (description.length > 500)
      clientErrors.description = "Keep the description at 500 characters or fewer.";
    setErrors(clientErrors);
    if (Object.keys(clientErrors).length > 0) return;

    setSaving(true);
    try {
      await api.post("/api/locations", {
        name: name.trim(),
        description: description.trim() || null,
      });
      setName("");
      setDescription("");
      list.retry();
    } catch (error) {
      if (error instanceof ApiError) {
        const nameError = error.fieldErrors.find((item) => item.field === "name");
        if (nameError) setErrors({ name: nameError.message });
        else setBanner(`${error.message} (code: ${error.code})`);
      } else {
        setBanner("Unexpected error. Your input is preserved — you can retry.");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Locations</h2>
      <form
        onSubmit={handleSubmit}
        noValidate
        className="mt-3 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-start"
      >
        <TextField
          id="location-name"
          label="Name"
          required
          value={name}
          onChange={setName}
          error={errors.name}
        />
        <TextField
          id="location-description"
          label="Description"
          value={description}
          onChange={setDescription}
          error={errors.description}
        />
        <div className="sm:pt-6">
          <button type="submit" disabled={saving} className={addFormButton}>
            {saving ? "Adding…" : "Add location"}
          </button>
        </div>
      </form>
      {banner ? (
        <div
          role="alert"
          className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          {banner}
        </div>
      ) : null}

      <div className="mt-4">
        {list.loading ? (
          <LoadingBlock label="Loading locations…" />
        ) : list.error ? (
          <ErrorState error={list.error} onRetry={list.retry} />
        ) : list.data && list.data.length > 0 ? (
          <ul className="divide-y divide-zinc-100">
            {list.data.map((location) => (
              <li key={location.id} className="py-2">
                <p className="text-sm font-medium text-zinc-900">{location.name}</p>
                {location.description ? (
                  <p className="text-sm text-zinc-500">{location.description}</p>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No locations yet." hint="Add the first location above." />
        )}
      </div>
    </section>
  );
}

function CustodiansPanel() {
  const list = useApiData<Custodian[]>("/api/custodians");
  const [displayName, setDisplayName] = useState("");
  const [department, setDepartment] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    setBanner(null);
    const clientErrors: Record<string, string> = {};
    if (!displayName.trim()) clientErrors.display_name = "Display name is required.";
    else if (displayName.trim().length > 120)
      clientErrors.display_name = "Keep the display name at 120 characters or fewer.";
    if (department.length > 120)
      clientErrors.department = "Keep the department at 120 characters or fewer.";
    setErrors(clientErrors);
    if (Object.keys(clientErrors).length > 0) return;

    setSaving(true);
    try {
      await api.post("/api/custodians", {
        display_name: displayName.trim(),
        department: department.trim() || null,
        active: true,
      });
      setDisplayName("");
      setDepartment("");
      list.retry();
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldError = error.fieldErrors.find(
          (item) => item.field === "display_name" || item.field === "department",
        );
        if (fieldError) setErrors({ [fieldError.field]: fieldError.message });
        else setBanner(`${error.message} (code: ${error.code})`);
      } else {
        setBanner("Unexpected error. Your input is preserved — you can retry.");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="rounded-lg border border-zinc-200 bg-white p-4 shadow-sm">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">Custodians</h2>
      <form
        onSubmit={handleSubmit}
        noValidate
        className="mt-3 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-start"
      >
        <TextField
          id="custodian-display-name"
          label="Display name"
          required
          value={displayName}
          onChange={setDisplayName}
          error={errors.display_name}
        />
        <TextField
          id="custodian-department"
          label="Department"
          value={department}
          onChange={setDepartment}
          error={errors.department}
        />
        <div className="sm:pt-6">
          <button type="submit" disabled={saving} className={addFormButton}>
            {saving ? "Adding…" : "Add custodian"}
          </button>
        </div>
      </form>
      {banner ? (
        <div
          role="alert"
          className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          {banner}
        </div>
      ) : null}

      <div className="mt-4">
        {list.loading ? (
          <LoadingBlock label="Loading custodians…" />
        ) : list.error ? (
          <ErrorState error={list.error} onRetry={list.retry} />
        ) : list.data && list.data.length > 0 ? (
          <ul className="divide-y divide-zinc-100">
            {list.data.map((custodian) => (
              <li key={custodian.id} className="flex items-start justify-between gap-3 py-2">
                <div>
                  <p className="text-sm font-medium text-zinc-900">{custodian.display_name}</p>
                  {custodian.department ? (
                    <p className="text-sm text-zinc-500">{custodian.department}</p>
                  ) : null}
                </div>
                <span
                  className={`whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium ${
                    custodian.active
                      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                      : "border-zinc-300 bg-zinc-200 text-zinc-700"
                  }`}
                >
                  {custodian.active ? "Active" : "Inactive"}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No custodians yet." hint="Add the first custodian above." />
        )}
      </div>
    </section>
  );
}

export default function LocationsCustodiansPage() {
  return (
    <div className="space-y-5">
      <PageIntro
        title="Locations & Custodians"
        description="Reference data used by assets. Custodian records are responsible-person entries, not login accounts."
      />
      <div className="grid gap-5 lg:grid-cols-2">
        <LocationsPanel />
        <CustodiansPanel />
      </div>
      <p className="text-xs text-zinc-500">
        Editing and deactivation controls arrive with the operational workflows milestone. The API
        already enforces that a custodian who still holds assets cannot be deactivated.
      </p>
    </div>
  );
}
