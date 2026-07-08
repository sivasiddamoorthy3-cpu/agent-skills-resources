import { useState } from "react";
import { Plus, Trash2, X, Database } from "lucide-react";
import { useEntitlements, useCreateEntitlement, useDeleteEntitlement } from "@/hooks/queries";
import { Spinner, EmptyState } from "@/components/shared/StatusBadge";
import type { EntitlementCreateRequest } from "@/types";

const emptyForm: EntitlementCreateRequest = {
  role: "",
  business_unit: "",
  resource_type: "",
  resource_id: "",
  access_level: "",
  approval_required: false,
};

export function EntitlementMatrixAdmin() {
  const [filters, setFilters] = useState<{ role?: string; business_unit?: string }>({});
  const { data: entitlements, isLoading } = useEntitlements(filters);
  const createMut = useCreateEntitlement();
  const deleteMut = useDeleteEntitlement();

  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState<EntitlementCreateRequest>(emptyForm);
  const [deleteConfirm, setDeleteConfirm] = useState<number | null>(null);

  const roles = [...new Set(entitlements?.map((e) => e.role) ?? [])];
  const bus = [...new Set(entitlements?.map((e) => e.business_unit) ?? [])];

  function handleCreate() {
    if (!form.role || !form.business_unit || !form.resource_type || !form.resource_id || !form.access_level) return;
    createMut.mutate(form, {
      onSuccess: () => { setForm(emptyForm); setShowAdd(false); },
    });
  }

  function handleDelete(id: number) {
    deleteMut.mutate(id, { onSuccess: () => setDeleteConfirm(null) });
  }

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-semibold text-gray-900">Entitlement Matrix</h1>
        <div className="flex gap-2">
          <button
            onClick={() => { setShowAdd(!showAdd); setForm(emptyForm); }}
            className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" /> Add Entry
          </button>
        </div>
      </div>

      <div className="flex gap-3 mb-4">
        <select
          value={filters.role ?? ""}
          onChange={(e) => setFilters({ ...filters, role: e.target.value || undefined })}
          className="px-3 py-2 border border-gray-200 rounded-lg text-sm bg-white"
        >
          <option value="">All Roles</option>
          {roles.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <select
          value={filters.business_unit ?? ""}
          onChange={(e) => setFilters({ ...filters, business_unit: e.target.value || undefined })}
          className="px-3 py-2 border border-gray-200 rounded-lg text-sm bg-white"
        >
          <option value="">All Business Units</option>
          {bus.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
      </div>

      {showAdd && (
        <div className="bg-white rounded-xl border border-indigo-200 p-5 mb-6">
          <h3 className="text-sm font-medium text-gray-900 mb-3">New Entitlement</h3>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <input placeholder="Role *" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <input placeholder="Business Unit *" value={form.business_unit} onChange={(e) => setForm({ ...form, business_unit: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <input placeholder="Team" value={form.team ?? ""} onChange={(e) => setForm({ ...form, team: e.target.value || undefined })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <input placeholder="Resource Type *" value={form.resource_type} onChange={(e) => setForm({ ...form, resource_type: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <input placeholder="Resource ID *" value={form.resource_id} onChange={(e) => setForm({ ...form, resource_id: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <input placeholder="Access Level *" value={form.access_level} onChange={(e) => setForm({ ...form, access_level: e.target.value })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <input type="number" placeholder="Duration (days)" value={form.duration_days ?? ""} onChange={(e) => setForm({ ...form, duration_days: e.target.value ? Number(e.target.value) : undefined })}
              className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
            <label className="flex items-center gap-2 text-sm text-gray-700">
              <input type="checkbox" checked={form.approval_required ?? false} onChange={(e) => setForm({ ...form, approval_required: e.target.checked })}
                className="rounded border-gray-300" />
              Requires Approval
            </label>
          </div>
          <div className="flex gap-2 mt-4">
            <button onClick={handleCreate} disabled={createMut.isPending}
              className="px-4 py-2 bg-green-600 text-white rounded-lg text-sm hover:bg-green-700 disabled:opacity-50">
              {createMut.isPending ? "Saving..." : "Save"}
            </button>
            <button onClick={() => setShowAdd(false)} className="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg text-sm hover:bg-gray-200">
              <X className="h-4 w-4 inline mr-1" /> Cancel
            </button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        {isLoading ? (
          <div className="flex justify-center py-12"><Spinner className="text-indigo-600" /></div>
        ) : !entitlements?.length ? (
          <EmptyState icon={<Database className="h-10 w-10" />} title="No entitlements" description="No entitlement rows match the current filters." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100 text-left text-gray-500 bg-gray-50">
                  <th className="px-4 py-3 font-medium">Role</th>
                  <th className="px-4 py-3 font-medium">BU</th>
                  <th className="px-4 py-3 font-medium">Team</th>
                  <th className="px-4 py-3 font-medium">Resource</th>
                  <th className="px-4 py-3 font-medium">Access</th>
                  <th className="px-4 py-3 font-medium">Approval</th>
                  <th className="px-4 py-3 font-medium">Duration</th>
                  <th className="px-4 py-3 font-medium">Active</th>
                  <th className="px-4 py-3 font-medium"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {entitlements.map((ent) => (
                  <tr key={ent.id} className="hover:bg-gray-50">
                    <td className="px-4 py-3 font-medium text-gray-900">{ent.role}</td>
                    <td className="px-4 py-3 text-gray-600">{ent.business_unit}</td>
                    <td className="px-4 py-3 text-gray-500">{ent.team ?? "-"}</td>
                    <td className="px-4 py-3">
                      <span className="text-gray-900">{ent.resource_type}</span>
                      <span className="text-gray-400 mx-1">/</span>
                      <span className="text-gray-600">{ent.resource_id}</span>
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex px-2 py-0.5 rounded text-xs font-medium bg-indigo-50 text-indigo-700">{ent.access_level}</span>
                    </td>
                    <td className="px-4 py-3">
                      {ent.approval_required ? (
                        <span className="text-xs font-medium text-amber-700 bg-amber-50 px-2 py-0.5 rounded">Required</span>
                      ) : (
                        <span className="text-xs text-gray-400">Auto</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-gray-500">{ent.duration_days ? `${ent.duration_days}d` : "Permanent"}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-block w-2 h-2 rounded-full ${ent.is_active ? "bg-green-500" : "bg-gray-300"}`} />
                    </td>
                    <td className="px-4 py-3">
                      {deleteConfirm === ent.id ? (
                        <div className="flex gap-1">
                          <button onClick={() => handleDelete(ent.id)} className="text-xs text-red-600 hover:text-red-800 font-medium">Confirm</button>
                          <button onClick={() => setDeleteConfirm(null)} className="text-xs text-gray-500 hover:text-gray-700">Cancel</button>
                        </div>
                      ) : (
                        <button onClick={() => setDeleteConfirm(ent.id)} className="p-1 text-gray-400 hover:text-red-600 rounded hover:bg-red-50">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
