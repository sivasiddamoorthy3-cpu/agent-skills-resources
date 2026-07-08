import { useState, useMemo, useCallback } from "react";
import { Plus, Trash2, Filter, X, Table2, ChevronDown } from "lucide-react";
import {
  useEntitlements,
  useCreateEntitlement,
  useDeleteEntitlement,
} from "@/hooks/queries";
import { Spinner, EmptyState } from "@/components/shared/StatusBadge";
import type { Entitlement, EntitlementCreateRequest } from "@/types";

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

/** Extracts unique non-null values from an array of entitlements for a given key. */
function uniqueValues(data: Entitlement[], key: keyof Entitlement): string[] {
  const set = new Set<string>();
  for (const e of data) {
    const v = e[key];
    if (v != null && v !== "") set.add(String(v));
  }
  return Array.from(set).sort();
}

const EMPTY_FORM: EntitlementCreateRequest = {
  role: "",
  business_unit: "",
  resource_type: "",
  resource_id: "",
  access_level: "",
};

/* ------------------------------------------------------------------ */
/*  Filter dropdown                                                    */
/* ------------------------------------------------------------------ */

interface FilterSelectProps {
  label: string;
  value: string;
  options: string[];
  onChange: (v: string) => void;
}

function FilterSelect({ label, value, options, onChange }: FilterSelectProps) {
  return (
    <div className="relative">
      <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-500 mb-0.5">
        {label}
      </label>
      <div className="relative">
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="appearance-none rounded-md border border-gray-300 bg-white py-1.5 pl-2.5 pr-7 text-xs text-gray-800 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none w-full"
        >
          <option value="">All</option>
          {options.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-gray-400" />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/*  Inline add-entitlement form                                        */
/* ------------------------------------------------------------------ */

interface AddFormProps {
  onSubmit: (data: EntitlementCreateRequest) => void;
  onCancel: () => void;
  isSubmitting: boolean;
}

function AddEntitlementForm({ onSubmit, onCancel, isSubmitting }: AddFormProps) {
  const [form, setForm] = useState<EntitlementCreateRequest & { team?: string; approval_required?: boolean; duration_days?: number }>({
    ...EMPTY_FORM,
  });

  const set = (key: string, value: string | boolean | number | undefined) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const canSubmit = form.role && form.business_unit && form.resource_type && form.resource_id && form.access_level;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    const payload: EntitlementCreateRequest = {
      role: form.role,
      business_unit: form.business_unit,
      resource_type: form.resource_type,
      resource_id: form.resource_id,
      access_level: form.access_level,
    };
    if (form.team) payload.team = form.team;
    if (form.approval_required) payload.approval_required = form.approval_required;
    if (form.duration_days && form.duration_days > 0) payload.duration_days = form.duration_days;
    onSubmit(payload);
  };

  const inputCls =
    "w-full rounded-md border border-gray-300 px-2.5 py-1.5 text-xs text-gray-800 placeholder:text-gray-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 outline-none";

  return (
    <form onSubmit={handleSubmit} className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-indigo-900 flex items-center gap-1.5">
          <Plus className="h-4 w-4" />
          New Entitlement
        </h3>
        <button type="button" onClick={onCancel} className="text-gray-400 hover:text-gray-600">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Role *
          </label>
          <input
            className={inputCls}
            placeholder="e.g. engineer"
            value={form.role}
            onChange={(e) => set("role", e.target.value)}
            required
          />
        </div>
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Business Unit *
          </label>
          <input
            className={inputCls}
            placeholder="e.g. Engineering"
            value={form.business_unit}
            onChange={(e) => set("business_unit", e.target.value)}
            required
          />
        </div>
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Team
          </label>
          <input
            className={inputCls}
            placeholder="Optional"
            value={form.team ?? ""}
            onChange={(e) => set("team", e.target.value)}
          />
        </div>
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Resource Type *
          </label>
          <input
            className={inputCls}
            placeholder="e.g. github_repo"
            value={form.resource_type}
            onChange={(e) => set("resource_type", e.target.value)}
            required
          />
        </div>
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Resource ID *
          </label>
          <input
            className={inputCls}
            placeholder="e.g. org/repo"
            value={form.resource_id}
            onChange={(e) => set("resource_id", e.target.value)}
            required
          />
        </div>
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Access Level *
          </label>
          <input
            className={inputCls}
            placeholder="e.g. write"
            value={form.access_level}
            onChange={(e) => set("access_level", e.target.value)}
            required
          />
        </div>
        <div>
          <label className="block text-[10px] font-medium uppercase tracking-wider text-gray-600 mb-0.5">
            Duration (days)
          </label>
          <input
            type="number"
            min={0}
            className={inputCls}
            placeholder="∞"
            value={form.duration_days ?? ""}
            onChange={(e) => set("duration_days", e.target.value ? Number(e.target.value) : undefined)}
          />
        </div>
        <div className="flex items-end pb-0.5">
          <label className="flex items-center gap-2 text-xs text-gray-700 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={form.approval_required ?? false}
              onChange={(e) => set("approval_required", e.target.checked)}
              className="h-4 w-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
            />
            Approval Required
          </label>
        </div>
      </div>

      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-md px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-100 transition-colors"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={!canSubmit || isSubmitting}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-40 transition-colors"
        >
          {isSubmitting ? <Spinner className="h-3.5 w-3.5 text-white" /> : <Plus className="h-3.5 w-3.5" />}
          Add Entitlement
        </button>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ */
/*  Delete confirmation                                                */
/* ------------------------------------------------------------------ */

interface DeleteButtonProps {
  entitlementId: number;
  onDelete: (id: number) => void;
  isDeleting: boolean;
}

function DeleteButton({ entitlementId, onDelete, isDeleting }: DeleteButtonProps) {
  const [confirming, setConfirming] = useState(false);

  if (confirming) {
    return (
      <div className="flex items-center gap-1.5">
        <span className="text-[10px] text-red-600 font-medium">Delete?</span>
        <button
          onClick={() => {
            onDelete(entitlementId);
            setConfirming(false);
          }}
          disabled={isDeleting}
          className="rounded bg-red-600 px-2 py-0.5 text-[10px] font-medium text-white hover:bg-red-700 disabled:opacity-50"
        >
          {isDeleting ? <Spinner className="h-3 w-3 text-white" /> : "Yes"}
        </button>
        <button
          onClick={() => setConfirming(false)}
          className="rounded bg-gray-200 px-2 py-0.5 text-[10px] font-medium text-gray-600 hover:bg-gray-300"
        >
          No
        </button>
      </div>
    );
  }

  return (
    <button
      onClick={() => setConfirming(true)}
      className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-red-600 hover:bg-red-50 transition-colors"
      title="Delete entitlement"
    >
      <Trash2 className="h-3.5 w-3.5" />
    </button>
  );
}

/* ------------------------------------------------------------------ */
/*  Main component                                                     */
/* ------------------------------------------------------------------ */

export default function PolicyMatrixManager() {
  const [filterRole, setFilterRole] = useState("");
  const [filterBU, setFilterBU] = useState("");
  const [filterTeam, setFilterTeam] = useState("");
  const [showAddForm, setShowAddForm] = useState(false);

  /* Build query filters – pass undefined when empty so the hook fetches all */
  const queryFilters = useMemo(() => {
    const f: { role?: string; business_unit?: string; team?: string } = {};
    if (filterRole) f.role = filterRole;
    if (filterBU) f.business_unit = filterBU;
    if (filterTeam) f.team = filterTeam;
    return Object.keys(f).length > 0 ? f : undefined;
  }, [filterRole, filterBU, filterTeam]);

  const { data: entitlements, isLoading, isError, error } = useEntitlements(queryFilters);
  const createMutation = useCreateEntitlement();
  const deleteMutation = useDeleteEntitlement();

  /* Unique values for filter dropdowns – derived from ALL data (no filters) */
  const allData = useEntitlements();
  const allEntitlements = allData.data ?? [];
  const roleOptions = useMemo(() => uniqueValues(allEntitlements, "role"), [allEntitlements]);
  const buOptions = useMemo(() => uniqueValues(allEntitlements, "business_unit"), [allEntitlements]);
  const teamOptions = useMemo(() => uniqueValues(allEntitlements, "team" as keyof Entitlement), [allEntitlements]);

  const rows = entitlements ?? [];

  const handleCreate = useCallback(
    (data: EntitlementCreateRequest) => {
      createMutation.mutate(data, {
        onSuccess: () => setShowAddForm(false),
      });
    },
    [createMutation],
  );

  const handleDelete = useCallback(
    (id: number) => {
      deleteMutation.mutate(id);
    },
    [deleteMutation],
  );

  const hasActiveFilters = filterRole || filterBU || filterTeam;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
          <Table2 className="h-5 w-5 text-indigo-600" />
          Policy Matrix
        </h2>
        <button
          onClick={() => setShowAddForm((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 transition-colors"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Entitlement
        </button>
      </div>

      {/* Add form (inline, collapsible) */}
      {showAddForm && (
        <AddEntitlementForm
          onSubmit={handleCreate}
          onCancel={() => setShowAddForm(false)}
          isSubmitting={createMutation.isPending}
        />
      )}

      {/* Filter bar */}
      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-gray-200 bg-gray-50 px-3 py-2.5">
        <Filter className="h-4 w-4 text-gray-400 self-center mt-3.5 shrink-0" />
        <FilterSelect label="Role" value={filterRole} options={roleOptions} onChange={setFilterRole} />
        <FilterSelect label="Business Unit" value={filterBU} options={buOptions} onChange={setFilterBU} />
        <FilterSelect label="Team" value={filterTeam} options={teamOptions} onChange={setFilterTeam} />
        {hasActiveFilters && (
          <button
            onClick={() => {
              setFilterRole("");
              setFilterBU("");
              setFilterTeam("");
            }}
            className="self-center mt-3.5 inline-flex items-center gap-1 rounded-md px-2 py-1 text-[10px] font-medium text-gray-500 hover:bg-gray-200 transition-colors"
          >
            <X className="h-3 w-3" />
            Clear
          </button>
        )}
      </div>

      {/* Loading / Error */}
      {isLoading && (
        <div className="flex justify-center py-10">
          <Spinner className="h-6 w-6 text-indigo-600" />
        </div>
      )}

      {isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {(error as Error)?.message ?? "Failed to load entitlements."}
        </div>
      )}

      {/* Empty */}
      {!isLoading && !isError && rows.length === 0 && (
        <EmptyState
          icon={<Table2 className="h-10 w-10" />}
          title="No entitlements found"
          description={hasActiveFilters ? "Try adjusting your filters." : "Add your first entitlement to get started."}
        />
      )}

      {/* Table */}
      {rows.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-gray-200">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50">
              <tr>
                {["Role", "Business Unit", "Team", "Resource Type", "Resource ID", "Access", "Approval", "Duration", "Active", ""].map(
                  (h) => (
                    <th
                      key={h}
                      className="px-3 py-2 text-left text-xs font-medium uppercase tracking-wider text-gray-500"
                    >
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 bg-white">
              {rows.map((ent) => (
                <tr key={ent.id} className="hover:bg-gray-50/60 transition-colors">
                  {/* Role */}
                  <td className="whitespace-nowrap px-3 py-2.5 font-medium text-gray-900">
                    {ent.role}
                  </td>

                  {/* Business Unit */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-gray-700">
                    {ent.business_unit}
                  </td>

                  {/* Team */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-gray-600">
                    {ent.team ?? <span className="italic text-gray-400">--</span>}
                  </td>

                  {/* Resource Type */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-gray-700">
                    {ent.resource_type}
                  </td>

                  {/* Resource ID */}
                  <td className="whitespace-nowrap px-3 py-2.5 font-mono text-xs text-gray-600">
                    {ent.resource_id}
                  </td>

                  {/* Access Level */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <span className="inline-flex items-center rounded-md bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
                      {ent.access_level}
                    </span>
                  </td>

                  {/* Approval Required */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    {ent.approval_required ? (
                      <span className="inline-flex items-center rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">
                        Yes
                      </span>
                    ) : (
                      <span className="inline-flex items-center rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-700">
                        No
                      </span>
                    )}
                  </td>

                  {/* Duration */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-gray-600">
                    {ent.duration_days != null ? (
                      <span>{ent.duration_days}d</span>
                    ) : (
                      <span className="text-gray-400">∞</span>
                    )}
                  </td>

                  {/* Active toggle */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    {ent.is_active ? (
                      <span className="inline-flex items-center rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-700">
                        Active
                      </span>
                    ) : (
                      <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-500">
                        Inactive
                      </span>
                    )}
                  </td>

                  {/* Delete */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <DeleteButton
                      entitlementId={ent.id}
                      onDelete={handleDelete}
                      isDeleting={deleteMutation.isPending}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Row count */}
      {rows.length > 0 && (
        <p className="text-right text-xs text-gray-400">
          Showing {rows.length} entitlement{rows.length !== 1 ? "s" : ""}
        </p>
      )}
    </div>
  );
}
