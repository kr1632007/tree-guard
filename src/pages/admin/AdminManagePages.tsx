import {Edit3, Search, UserPlus, X} from 'lucide-react';
import {FormEvent, useCallback, useEffect, useMemo, useState} from 'react';
import {StatusText} from '../../components/StatusText';
import {useRealtimeRefresh} from '../../contexts/AuthContext';
import {api, extractApiError} from '../../services/api';

interface AdminUser {
  id: number;
  full_name: string;
  email: string;
  mobile: string;
  designation: string | null;
  department?: string | null;
  jurisdiction_id?: number | null;
  is_active: boolean;
  roles: string[];
}

interface JurisdictionOption {
  id: number;
  district: string;
  taluk: string;
  village: string;
  subdivision: string;
}

interface RuleItem {
  id: number;
  rule_name: string;
  description?: string | null;
  land_classification: string | null;
  species_category: string | null;
  min_trees: number;
  max_trees: number | null;
  stage_sequence: string[];
  competent_authority_role: string;
  plantation_ratio: number;
  priority: number;
  is_active: boolean;
}

interface SettingItem {
  key: string;
  value: string;
  description: string | null;
}

interface GisLayerRow {
  id: number;
  layer_name: string;
  layer_type: string;
  source_label: string;
  is_sample: boolean;
  is_active: boolean;
}

interface AuditEntry {
  id: number;
  user_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  ip_address: string | null;
  created_at: string;
}

interface AdminApplicationRow {
  id: number;
  application_code: string;
  status: string;
  current_stage: string;
  total_trees: number;
  submitted_at?: string | null;
  applicant?: {full_name?: string; email?: string};
  land_detail?: {village: string; taluk: string; survey_number?: string};
  officer_assignments?: {id: number; officer_id: number; officer_name: string; role_code: string; is_active: boolean}[];
}

const ALL_STAGES = [
  'VAO_VERIFICATION',
  'TAHSILDAR_REVIEW',
  'FOREST_REVIEW',
  'SUB_COLLECTOR_DECISION',
];

export function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [jurisdictions, setJurisdictions] = useState<JurisdictionOption[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('ALL');
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    mobile: '',
    password: '',
    role_code: 'VAO',
    designation: '',
    department: 'Revenue Administration',
    jurisdiction_id: '1',
  });
  const [editingUser, setEditingUser] = useState<AdminUser | null>(null);
  const [editForm, setEditForm] = useState({
    full_name: '',
    mobile: '',
    role_code: 'VAO',
    designation: '',
    department: '',
    jurisdiction_id: '1',
    is_active: true,
  });
  const [creating, setCreating] = useState(false);
  const [savingEdit, setSavingEdit] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const [uRes, jRes] = await Promise.all([
        api.get<AdminUser[]>('/api/admin/users'),
        api.get<JurisdictionOption[]>('/api/gis/jurisdictions'),
      ]);
      setUsers(uRes.data);
      setJurisdictions(jRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load user directory.'));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeRefresh(['admin'], () => {
    load();
  });

  const jurisdictionMap = useMemo(() => {
    const map = new Map<number, JurisdictionOption>();
    for (const j of jurisdictions) map.set(j.id, j);
    return map;
  }, [jurisdictions]);

  const filteredUsers = useMemo(() => {
    return users.filter((u) => {
      if (roleFilter !== 'ALL' && !u.roles.includes(roleFilter)) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hay = `${u.full_name} ${u.email} ${u.mobile} ${u.designation || ''} ${u.roles.join(' ')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [users, roleFilter, searchQuery]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMsg('');
    setCreating(true);
    try {
      await api.post('/api/admin/users', {
        ...form,
        jurisdiction_id: Number(form.jurisdiction_id) || 1,
      });
      setMsg(`Provisioned ${form.role_code} account for ${form.email}.`);
      setForm({
        ...form,
        full_name: '',
        email: '',
        mobile: '',
        password: '',
        designation: '',
      });
      await load();
    } catch (err) {
      setError(extractApiError(err, 'Unable to provision user account.'));
    } finally {
      setCreating(false);
    }
  };

  const handleOpenEdit = (u: AdminUser) => {
    setEditingUser(u);
    setEditForm({
      full_name: u.full_name,
      mobile: u.mobile,
      role_code: u.roles[0] || 'CITIZEN',
      designation: u.designation || '',
      department: u.department || '',
      jurisdiction_id: String(u.jurisdiction_id || 1),
      is_active: u.is_active,
    });
  };

  const handleSaveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingUser) return;
    setSavingEdit(true);
    setError('');
    setMsg('');
    try {
      await api.patch(`/api/admin/users/${editingUser.id}`, {
        full_name: editForm.full_name,
        mobile: editForm.mobile,
        role_code: editForm.role_code,
        designation: editForm.designation || null,
        department: editForm.department || null,
        jurisdiction_id: Number(editForm.jurisdiction_id) || 1,
        is_active: editForm.is_active,
      });
      setMsg(`Updated account profile & jurisdiction for ${editingUser.email}.`);
      setEditingUser(null);
      await load();
    } catch (err) {
      setError(extractApiError(err, 'Unable to update user account.'));
    } finally {
      setSavingEdit(false);
    }
  };

  const handleToggle = async (id: number) => {
    setError('');
    try {
      await api.patch(`/api/admin/users/${id}/toggle`);
      await load();
    } catch (err) {
      setError(extractApiError(err, 'Failed to toggle account status.'));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Access &amp; Jurisdiction Directory
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">Users &amp; Role Management</h1>
        <p className="mt-1 text-sm text-[#465B4C]">
          Provision and assign jurisdictional Revenue &amp; Forest officers across Padmanabhapuram Subdivision.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>}
      {msg && <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-sm font-medium text-[#14532D]">{msg}</div>}

      <form onSubmit={handleCreate} className="tg-surface-card space-y-4 p-6">
        <div className="flex items-center gap-2">
          <UserPlus className="h-4 w-4 text-[#14532D]" />
          <h2 className="text-base font-semibold text-[#112217]">Provision Official / User Account</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <input
            required
            placeholder="Full Name *"
            value={form.full_name}
            onChange={(e) => setForm({...form, full_name: e.target.value})}
            className="tg-input"
          />
          <input
            required
            type="email"
            placeholder="Official Email *"
            value={form.email}
            onChange={(e) => setForm({...form, email: e.target.value})}
            className="tg-input"
          />
          <input
            required
            placeholder="Mobile *"
            value={form.mobile}
            onChange={(e) => setForm({...form, mobile: e.target.value})}
            className="tg-input font-mono"
          />
          <input
            required
            type="password"
            minLength={8}
            placeholder="Initial Password (min 8 chars) *"
            value={form.password}
            onChange={(e) => setForm({...form, password: e.target.value})}
            className="tg-input"
          />
          <select
            value={form.role_code}
            onChange={(e) => setForm({...form, role_code: e.target.value})}
            className="tg-input"
          >
            <option value="VAO">Village Administrative Officer (VAO)</option>
            <option value="TAHSILDAR">Tahsildar</option>
            <option value="FOREST_OFFICER">Forest Officer</option>
            <option value="SUB_COLLECTOR">Sub-Collector</option>
            <option value="ADMIN">System Administrator</option>
            <option value="CITIZEN">Citizen</option>
          </select>
          <select
            value={form.jurisdiction_id}
            onChange={(e) => setForm({...form, jurisdiction_id: e.target.value})}
            className="tg-input"
          >
            {jurisdictions.map((j) => (
              <option key={j.id} value={j.id}>
                {j.village} ({j.taluk})
              </option>
            ))}
          </select>
          <input
            placeholder="Designation (e.g. VAO, Range Officer)"
            value={form.designation}
            onChange={(e) => setForm({...form, designation: e.target.value})}
            className="tg-input"
          />
          <input
            placeholder="Department"
            value={form.department}
            onChange={(e) => setForm({...form, department: e.target.value})}
            className="tg-input"
          />
        </div>
        <button type="submit" disabled={creating} className="tg-btn-primary">
          {creating ? 'Creating Account...' : 'Create Account'}
        </button>
      </form>

      {/* Filter Toolbar */}
      <div className="tg-surface-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, email, mobile..."
              className="tg-input w-64 pl-9"
            />
          </div>
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="tg-input w-48"
          >
            <option value="ALL">All Roles</option>
            <option value="VAO">VAO</option>
            <option value="TAHSILDAR">Tahsildar</option>
            <option value="FOREST_OFFICER">Forest Officer</option>
            <option value="SUB_COLLECTOR">Sub-Collector</option>
            <option value="ADMIN">Admin</option>
            <option value="CITIZEN">Citizen</option>
          </select>
        </div>
        <span className="font-mono text-xs text-[#465B4C] tabular-nums">
          {filteredUsers.length} account(s)
        </span>
      </div>

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Name &amp; Designation</th>
              <th className="px-4 py-3">Email &amp; Mobile</th>
              <th className="px-4 py-3">Role(s)</th>
              <th className="px-4 py-3">Jurisdiction</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D9E2D9]">
            {filteredUsers.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-sm text-[#465B4C]">
                  No user accounts match the current filters.
                </td>
              </tr>
            ) : (
              filteredUsers.map((u) => {
                const jur = u.jurisdiction_id ? jurisdictionMap.get(u.jurisdiction_id) : undefined;
                return (
                  <tr key={u.id} className="transition-colors hover:bg-[#F5F7F4]/70">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-[#112217]">{u.full_name}</p>
                      {u.designation && <p className="text-xs text-[#465B4C]">{u.designation}</p>}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-[#465B4C]">
                      <p>{u.email}</p>
                      <p>{u.mobile}</p>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-[#14532D]">
                      {u.roles.join(', ')}
                    </td>
                    <td className="px-4 py-3 text-xs text-[#465B4C]">
                      {jur ? `${jur.village}, ${jur.taluk}` : u.jurisdiction_id ? `Zone #${u.jurisdiction_id}` : 'District-wide'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusText status={u.is_active ? 'ACTIVE_MONITORING' : 'DISABLED'} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleOpenEdit(u)}
                          className="tg-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 text-xs"
                        >
                          <Edit3 className="h-3 w-3" />
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => handleToggle(u.id)}
                          className="tg-btn-secondary px-2.5 py-1 text-xs"
                        >
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Edit User Modal */}
      {editingUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#112217]/40 p-4">
          <form onSubmit={handleSaveEdit} className="tg-surface-card w-full max-w-lg space-y-4 p-6">
            <div className="flex items-center justify-between border-b border-[#D9E2D9] pb-3">
              <div>
                <h3 className="text-base font-bold text-[#112217]">Edit Account — {editingUser.email}</h3>
                <p className="text-xs text-[#465B4C]">Update role, taluk/village jurisdiction, or status.</p>
              </div>
              <button
                type="button"
                onClick={() => setEditingUser(null)}
                className="rounded-md p-1 text-[#465B4C] hover:bg-[#F5F7F4]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Full Name</label>
                <input
                  required
                  value={editForm.full_name}
                  onChange={(e) => setEditForm({...editForm, full_name: e.target.value})}
                  className="tg-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Mobile</label>
                <input
                  required
                  value={editForm.mobile}
                  onChange={(e) => setEditForm({...editForm, mobile: e.target.value})}
                  className="tg-input font-mono"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Role</label>
                <select
                  value={editForm.role_code}
                  onChange={(e) => setEditForm({...editForm, role_code: e.target.value})}
                  className="tg-input"
                >
                  <option value="VAO">VAO</option>
                  <option value="TAHSILDAR">TAHSILDAR</option>
                  <option value="FOREST_OFFICER">FOREST_OFFICER</option>
                  <option value="SUB_COLLECTOR">SUB_COLLECTOR</option>
                  <option value="ADMIN">ADMIN</option>
                  <option value="CITIZEN">CITIZEN</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Jurisdiction</label>
                <select
                  value={editForm.jurisdiction_id}
                  onChange={(e) => setEditForm({...editForm, jurisdiction_id: e.target.value})}
                  className="tg-input"
                >
                  {jurisdictions.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.village} ({j.taluk})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Designation</label>
                <input
                  value={editForm.designation}
                  onChange={(e) => setEditForm({...editForm, designation: e.target.value})}
                  className="tg-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Department</label>
                <input
                  value={editForm.department}
                  onChange={(e) => setEditForm({...editForm, department: e.target.value})}
                  className="tg-input"
                />
              </div>
            </div>
            <label className="inline-flex items-center gap-2 text-xs font-medium text-[#112217]">
              <input
                type="checkbox"
                checked={editForm.is_active}
                onChange={(e) => setEditForm({...editForm, is_active: e.target.checked})}
              />
              Account active for portal sign-in
            </label>
            <div className="flex justify-end gap-2 border-t border-[#D9E2D9] pt-3">
              <button type="button" onClick={() => setEditingUser(null)} className="tg-btn-secondary">
                Cancel
              </button>
              <button type="submit" disabled={savingEdit} className="tg-btn-primary">
                {savingEdit ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function AdminWorkflowsPage() {
  const [rules, setRules] = useState<RuleItem[]>([]);
  const [settings, setSettings] = useState<SettingItem[]>([]);
  const [settingValues, setSettingValues] = useState<Record<string, string>>({});
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [ruleName, setRuleName] = useState('');
  const [landClass, setLandClass] = useState('');
  const [speciesCat, setSpeciesCat] = useState('');
  const [minTrees, setMinTrees] = useState('1');
  const [maxTrees, setMaxTrees] = useState('');
  const [authorityRole, setAuthorityRole] = useState<'SUB_COLLECTOR' | 'TAHSILDAR'>('SUB_COLLECTOR');
  const [ratio, setRatio] = useState('5');
  const [priority, setPriority] = useState('35');
  const [selectedStages, setSelectedStages] = useState<string[]>([...ALL_STAGES]);
  const [creatingRule, setCreatingRule] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const [rulesRes, setRes] = await Promise.all([
        api.get<RuleItem[]>('/api/admin/workflow-rules'),
        api.get<SettingItem[]>('/api/admin/settings'),
      ]);
      setRules(rulesRes.data);
      setSettings(setRes.data);
      const map: Record<string, string> = {};
      for (const s of setRes.data) map[s.key] = s.value;
      setSettingValues(map);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load workflow rules and settings.'));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useRealtimeRefresh(['admin'], () => {
    load();
  });

  const toggleRule = async (id: number) => {
    setError('');
    try {
      await api.patch(`/api/admin/workflow-rules/${id}/toggle`);
      await load();
    } catch (err) {
      setError(extractApiError(err, 'Failed to update rule status.'));
    }
  };

  const toggleStage = (stage: string) => {
    setSelectedStages((prev) => {
      const next = prev.includes(stage) ? prev.filter((s) => s !== stage) : [...prev, stage];
      return ALL_STAGES.filter((s) => next.includes(s));
    });
  };

  const handleCreateRule = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMsg('');
    if (selectedStages.length === 0) {
      setError('Select at least one workflow stage.');
      return;
    }
    setCreatingRule(true);
    try {
      await api.post('/api/admin/workflow-rules', {
        rule_name: ruleName,
        land_classification: landClass || null,
        species_category: speciesCat || null,
        min_trees: Number(minTrees),
        max_trees: maxTrees.trim() ? Number(maxTrees) : null,
        stage_sequence: selectedStages,
        competent_authority_role: authorityRole,
        requires_forest_inspection: selectedStages.includes('FOREST_REVIEW'),
        plantation_ratio: Number(ratio),
        priority: Number(priority),
      });
      setMsg(`Created workflow rule '${ruleName}' (Priority ${priority}).`);
      setRuleName('');
      await load();
    } catch (err) {
      setError(extractApiError(err, 'Failed to create workflow rule.'));
    } finally {
      setCreatingRule(false);
    }
  };

  const handleSaveSetting = async (key: string) => {
    setSavingKey(key);
    setError('');
    setMsg('');
    try {
      await api.patch(`/api/admin/settings/${encodeURIComponent(key)}`, {
        value: settingValues[key] ?? '',
      });
      setMsg(`Updated district parameter '${key}'.`);
      await load();
    } catch (err) {
      setError(extractApiError(err, `Failed to update setting ${key}.`));
    } finally {
      setSavingKey(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Statutory Routing Configuration
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
          Configurable Workflow Rules &amp; Parameters
        </h1>
        <p className="mt-1 text-sm text-[#465B4C]">
          Configure stage sequences, competent approving authorities, plantation ratios, and subdivision thresholds.
        </p>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>}
      {msg && <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-sm font-medium text-[#14532D]">{msg}</div>}

      <form onSubmit={handleCreateRule} className="tg-surface-card space-y-4 p-6 text-sm">
        <h2 className="text-base font-semibold text-[#112217]">Add Statutory Workflow Rule</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <input
            required
            placeholder="Rule Name *"
            value={ruleName}
            onChange={(e) => setRuleName(e.target.value)}
            className="tg-input sm:col-span-2"
          />
          <select value={landClass} onChange={(e) => setLandClass(e.target.value)} className="tg-input">
            <option value="">Any Land Classification</option>
            <option value="Patta Land">Patta Land</option>
            <option value="Government Poramboke">Government Poramboke</option>
            <option value="Institutional Land">Institutional Land</option>
          </select>
          <select value={speciesCat} onChange={(e) => setSpeciesCat(e.target.value)} className="tg-input">
            <option value="">Any Species Category</option>
            <option value="SCHEDULED">SCHEDULED</option>
            <option value="NON_SCHEDULED">NON_SCHEDULED</option>
          </select>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">Min Trees</label>
            <input type="number" min={1} required value={minTrees} onChange={(e) => setMinTrees(e.target.value)} className="tg-input font-mono" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">Max Trees (optional)</label>
            <input type="number" min={1} value={maxTrees} onChange={(e) => setMaxTrees(e.target.value)} className="tg-input font-mono" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">Plantation Ratio (1:N)</label>
            <input type="number" min={1} required value={ratio} onChange={(e) => setRatio(e.target.value)} className="tg-input font-mono" />
          </div>
          <div>
            <label className="mb-1 block text-xs text-[#465B4C]">Rule Priority</label>
            <input type="number" min={1} required value={priority} onChange={(e) => setPriority(e.target.value)} className="tg-input font-mono" />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <span className="font-semibold text-[#112217]">Stages:</span>
          {ALL_STAGES.map((st) => (
            <label key={st} className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={selectedStages.includes(st)} onChange={() => toggleStage(st)} />
              <span className="font-mono">{st}</span>
            </label>
          ))}
          <select
            value={authorityRole}
            onChange={(e) => setAuthorityRole(e.target.value as 'SUB_COLLECTOR' | 'TAHSILDAR')}
            className="tg-input w-auto py-1.5 text-xs"
          >
            <option value="SUB_COLLECTOR">Authority: SUB_COLLECTOR</option>
            <option value="TAHSILDAR">Authority: TAHSILDAR</option>
          </select>
        </div>
        <button type="submit" disabled={creatingRule} className="tg-btn-primary">
          {creatingRule ? 'Saving Rule...' : 'Create Workflow Rule'}
        </button>
      </form>

      <div className="tg-surface-card divide-y divide-[#D9E2D9]">
        {rules.length === 0 ? (
          <div className="p-6 text-center text-sm text-[#465B4C]">No workflow rules configured yet.</div>
        ) : (
          rules.map((r) => (
            <div key={r.id} className="flex flex-wrap items-center justify-between gap-4 p-5">
              <div className="space-y-1">
                <p className="font-semibold text-[#112217]">
                  <span className="font-mono text-[#14532D]">Priority {r.priority}</span> · {r.rule_name}
                </p>
                <p className="text-xs text-[#465B4C]">
                  Stages: <span className="font-mono">{r.stage_sequence.join(' → ')}</span> · Authority:{' '}
                  <strong className="font-mono text-[#112217]">{r.competent_authority_role}</strong> · Ratio:{' '}
                  <span className="font-mono tabular-nums">1:{r.plantation_ratio}</span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => toggleRule(r.id)}
                className={r.is_active ? 'tg-btn-primary px-3 py-1.5 text-xs' : 'tg-btn-secondary px-3 py-1.5 text-xs'}
              >
                {r.is_active ? 'Active' : 'Disabled'}
              </button>
            </div>
          ))
        )}
      </div>

      {settings.length > 0 && (
        <div className="tg-surface-card space-y-4 p-6">
          <h2 className="text-base font-semibold text-[#112217]">District System Parameters</h2>
          <div className="divide-y divide-[#D9E2D9]">
            {settings.map((s) => (
              <div key={s.key} className="flex flex-col justify-between gap-3 py-3 text-sm sm:flex-row sm:items-center">
                <div className="flex-1">
                  <p className="font-mono text-xs font-semibold text-[#14532D]">{s.key}</p>
                  <p className="text-xs text-[#465B4C]">{s.description}</p>
                </div>
                <div className="flex items-center gap-2 sm:w-80">
                  <input
                    type="text"
                    value={settingValues[s.key] ?? ''}
                    onChange={(e) => setSettingValues((prev) => ({...prev, [s.key]: e.target.value}))}
                    className="tg-input flex-1 py-1.5 font-mono text-xs"
                  />
                  <button
                    type="button"
                    disabled={savingKey === s.key}
                    onClick={() => handleSaveSetting(s.key)}
                    className="tg-btn-secondary py-1.5 text-xs text-[#14532D]"
                  >
                    {savingKey === s.key ? 'Saving...' : 'Save'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function AdminGisManagePage() {
  const [layerName, setLayerName] = useState('');
  const [layerType, setLayerType] = useState<'SURVEY_BOUNDARY' | 'LAND_CLASSIFICATION' | 'FOREST_FRINGE'>('SURVEY_BOUNDARY');
  const [sourceLabel, setSourceLabel] = useState('');
  const [geojsonText, setGeojsonText] = useState('');
  const [layers, setLayers] = useState<GisLayerRow[]>([]);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [importing, setImporting] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const loadLayers = useCallback(async () => {
    try {
      const res = await api.get<GisLayerRow[]>('/api/gis/layers?include_inactive=true');
      setLayers(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load GIS layers.'));
    }
  }, []);

  useEffect(() => {
    loadLayers();
  }, [loadLayers]);

  useRealtimeRefresh(['admin'], () => {
    loadLayers();
  });

  const handleFileLoad = (file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setGeojsonText(reader.result);
        if (!layerName.trim()) {
          setLayerName(file.name.replace(/\.(geo)?json$/i, ''));
        }
      }
    };
    reader.readAsText(file);
  };

  const handleImport = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMsg('');
    setImporting(true);
    try {
      const parsed = JSON.parse(geojsonText);
      await api.post('/api/gis/layers', {
        layer_name: layerName,
        layer_type: layerType,
        source_label: sourceLabel,
        is_sample: false,
        geojson_data: parsed,
      });
      setMsg('Authorized GeoJSON layer imported.');
      setLayerName('');
      setSourceLabel('');
      setGeojsonText('');
      await loadLayers();
    } catch (err) {
      setError(extractApiError(err, 'Invalid GeoJSON payload. Provide a valid GeoJSON FeatureCollection or Feature.'));
    } finally {
      setImporting(false);
    }
  };

  const handleToggleLayer = async (id: number) => {
    setBusyId(id);
    setError('');
    try {
      await api.patch(`/api/gis/layers/${id}/toggle`);
      await loadLayers();
    } catch (err) {
      setError(extractApiError(err, 'Failed to toggle GIS layer.'));
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteLayer = async (id: number) => {
    setBusyId(id);
    setError('');
    try {
      await api.delete(`/api/gis/layers/${id}`);
      setMsg('GIS layer deleted.');
      await loadLayers();
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete GIS layer.'));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Cadastral &amp; Boundary Overlays
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">GIS Boundary &amp; Layer Management</h1>
        <p className="mt-1 text-sm text-[#465B4C]">
          Import official FMB survey boundaries or land classification GeoJSON overlays for spatial verification.
        </p>
      </div>
      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>}
      {msg && <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-sm font-medium text-[#14532D]">{msg}</div>}
      <form onSubmit={handleImport} className="tg-surface-card space-y-4 p-6 text-sm">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <input required placeholder="Layer Name *" value={layerName} onChange={(e) => setLayerName(e.target.value)} className="tg-input" />
          <select value={layerType} onChange={(e) => setLayerType(e.target.value as typeof layerType)} className="tg-input">
            <option value="SURVEY_BOUNDARY">Survey Boundary Layer</option>
            <option value="LAND_CLASSIFICATION">Land Classification Layer</option>
            <option value="FOREST_FRINGE">Forest Fringe Buffer</option>
          </select>
          <input required placeholder="Official Source Reference *" value={sourceLabel} onChange={(e) => setSourceLabel(e.target.value)} className="tg-input" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-[#465B4C]">Upload .geojson / .json file (or paste JSON below)</label>
          <input type="file" accept=".geojson,.json,application/geo+json,application/json" onChange={(e) => handleFileLoad(e.target.files?.[0] || null)} className="text-xs" />
        </div>
        <textarea rows={6} required placeholder="Paste GeoJSON FeatureCollection JSON..." value={geojsonText} onChange={(e) => setGeojsonText(e.target.value)} className="tg-input font-mono text-xs" />
        <button type="submit" disabled={importing} className="tg-btn-primary">
          {importing ? 'Importing Layer...' : 'Import GeoJSON Layer'}
        </button>
      </form>

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Layer Name</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D9E2D9]">
            {layers.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-sm text-[#465B4C]">
                  No GIS boundary layers stored yet. Import an official GeoJSON layer above.
                </td>
              </tr>
            ) : (
              layers.map((l) => (
                <tr key={l.id} className="hover:bg-[#F5F7F4]/70">
                  <td className="px-4 py-3 font-medium text-[#112217]">
                    {l.layer_name} {l.is_sample ? '(REFERENCE)' : ''}
                  </td>
                  <td className="px-4 py-3 font-mono">{l.layer_type}</td>
                  <td className="px-4 py-3">{l.source_label}</td>
                  <td className="px-4 py-3">
                    <StatusText status={l.is_active ? 'ACTIVE_MONITORING' : 'DISABLED'} />
                  </td>
                  <td className="flex items-center gap-2 px-4 py-3">
                    <button
                      type="button"
                      disabled={busyId === l.id}
                      onClick={() => handleToggleLayer(l.id)}
                      className="tg-btn-secondary px-2.5 py-1 text-xs"
                    >
                      {l.is_active ? 'Disable' : 'Enable'}
                    </button>
                    <button
                      type="button"
                      disabled={busyId === l.id}
                      onClick={() => handleDeleteLayer(l.id)}
                      className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-100"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AdminAuditLogsPage() {
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [error, setError] = useState('');

  const loadLogs = useCallback(() => {
    api
      .get<AuditEntry[]>('/api/admin/audit-logs')
      .then((res) => setLogs(res.data))
      .catch((err) => setError(extractApiError(err, 'Unable to load audit logs.')));
  }, []);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  useRealtimeRefresh(['admin', 'application', 'inspection', 'removal', 'plantation'], () => {
    loadLogs();
  });

  const filteredLogs = useMemo(() => {
    if (!searchQuery.trim()) return logs;
    const q = searchQuery.toLowerCase();
    return logs.filter((l) =>
      `${l.action} ${l.user_role || ''} ${l.entity_type} ${l.entity_id || ''} ${l.ip_address || ''}`
        .toLowerCase()
        .includes(q)
    );
  }, [logs, searchQuery]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
            Immutable Record Trail
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
            Security &amp; Workflow Audit Logs
          </h1>
        </div>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter action, role, or entity..."
            className="tg-input w-64 pl-9"
          />
        </div>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>}
      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Timestamp</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Entity</th>
              <th className="px-4 py-3">Client IP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D9E2D9]">
            {filteredLogs.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-sm text-[#465B4C]">
                  No audit trail entries recorded yet.
                </td>
              </tr>
            ) : (
              filteredLogs.map((l) => (
                <tr key={l.id} className="hover:bg-[#F5F7F4]/70">
                  <td className="px-4 py-2.5 font-mono text-[#465B4C]">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-[#14532D]">{l.action}</td>
                  <td className="px-4 py-2.5 font-medium text-[#112217]">{l.user_role || 'SYSTEM'}</td>
                  <td className="px-4 py-2.5 font-mono">{l.entity_type} {l.entity_id || ''}</td>
                  <td className="px-4 py-2.5 font-mono text-[#465B4C]">{l.ip_address || '—'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AdminAllApplicationsPage() {
  const [apps, setApps] = useState<AdminApplicationRow[]>([]);
  const [officers, setOfficers] = useState<AdminUser[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [assignTarget, setAssignTarget] = useState<AdminApplicationRow | null>(null);
  const [assignRole, setAssignRole] = useState('VAO');
  const [assignOfficerId, setAssignOfficerId] = useState('');
  const [assigning, setAssigning] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const [appRes, userRes] = await Promise.all([
        api.get<AdminApplicationRow[]>('/api/applications?mode=LIVE'),
        api.get<AdminUser[]>('/api/admin/users'),
      ]);
      setApps(appRes.data);
      setOfficers(userRes.data.filter((u) => u.is_active && u.roles.some((r) => ['VAO', 'TAHSILDAR', 'FOREST_OFFICER', 'SUB_COLLECTOR'].includes(r))));
    } catch (err) {
      setError(extractApiError(err, 'Unable to load applications registry.'));
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useRealtimeRefresh(['application', 'inspection', 'admin'], () => {
    loadAll();
  });

  const filteredApps = useMemo(() => {
    return apps.filter((a) => {
      if (statusFilter !== 'ALL' && a.status !== statusFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const hay = `${a.application_code} ${a.land_detail?.village || ''} ${a.land_detail?.taluk || ''} ${a.applicant?.full_name || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [apps, statusFilter, searchQuery]);

  const roleCandidates = useMemo(
    () => officers.filter((o) => o.roles.includes(assignRole)),
    [officers, assignRole]
  );

  const openAssignModal = (app: AdminApplicationRow) => {
    const defaultRole = app.current_stage === 'TAHSILDAR_REVIEW'
      ? 'TAHSILDAR'
      : app.current_stage === 'FOREST_REVIEW'
        ? 'FOREST_OFFICER'
        : app.current_stage === 'SUB_COLLECTOR_DECISION'
          ? 'SUB_COLLECTOR'
          : 'VAO';
    setAssignTarget(app);
    setAssignRole(defaultRole);
    const firstCandidate = officers.find((o) => o.roles.includes(defaultRole));
    setAssignOfficerId(firstCandidate ? String(firstCandidate.id) : '');
  };

  const handleAssignSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!assignTarget || !assignOfficerId) return;
    setAssigning(true);
    setError('');
    setMsg('');
    try {
      await api.post(`/api/applications/${assignTarget.id}/assign`, {
        officer_id: Number(assignOfficerId),
        role_code: assignRole,
      });
      setMsg(`Assigned ${assignRole.replace(/_/g, ' ')} on ${assignTarget.application_code}.`);
      setAssignTarget(null);
      await loadAll();
    } catch (err) {
      setError(extractApiError(err, 'Failed to assign officer.'));
    } finally {
      setAssigning(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <p className="font-mono text-xs font-semibold uppercase tracking-wider text-[#047857]">
          Subdivision Permit Registry
        </p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#112217]">
          All Applications &amp; Officer Assignments
        </h1>
      </div>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>}
      {msg && <div className="rounded-lg border border-[#D9E2D9] bg-[#F5F7F4] px-4 py-3 text-sm font-medium text-[#14532D]">{msg}</div>}

      <div className="tg-surface-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#465B4C]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search code, village, taluk, applicant..."
              className="tg-input w-64 pl-9"
            />
          </div>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="tg-input w-48">
            <option value="ALL">All Statuses</option>
            <option value="UNDER_REVIEW">Under Review</option>
            <option value="CLARIFICATION_REQUIRED">Clarification Required</option>
            <option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option>
          </select>
        </div>
        <span className="font-mono text-xs text-[#465B4C] tabular-nums">{filteredApps.length} application(s)</span>
      </div>

      <div className="tg-surface-card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#D9E2D9] bg-[#F5F7F4] text-xs font-semibold text-[#465B4C]">
            <tr>
              <th className="px-4 py-3">Application ID</th>
              <th className="px-4 py-3">Applicant &amp; Location</th>
              <th className="px-4 py-3 text-right">Trees</th>
              <th className="px-4 py-3">Stage</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#D9E2D9]">
            {filteredApps.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-sm text-[#465B4C]">
                  No applications recorded yet.
                </td>
              </tr>
            ) : (
              filteredApps.map((a) => (
                <tr key={a.id} className="hover:bg-[#F5F7F4]/70">
                  <td className="px-4 py-3 font-mono font-semibold text-[#14532D]">{a.application_code}</td>
                  <td className="px-4 py-3">
                    <p className="font-medium text-[#112217]">
                      {a.land_detail?.village}, {a.land_detail?.taluk}
                    </p>
                    {a.applicant?.full_name && (
                      <p className="text-xs text-[#465B4C]">{a.applicant.full_name}</p>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right font-mono tabular-nums">{a.total_trees}</td>
                  <td className="px-4 py-3 text-xs text-[#465B4C]">{a.current_stage.replace(/_/g, ' ')}</td>
                  <td className="px-4 py-3"><StatusText status={a.status} /></td>
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => openAssignModal(a)}
                      className="tg-btn-secondary px-2.5 py-1 text-xs"
                    >
                      Assign Officer
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {assignTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#112217]/40 p-4">
          <form onSubmit={handleAssignSubmit} className="tg-surface-card w-full max-w-md space-y-4 p-6">
            <div className="flex items-center justify-between border-b border-[#D9E2D9] pb-3">
              <div>
                <h3 className="text-base font-bold text-[#112217]">Assign Reviewing Officer</h3>
                <p className="font-mono text-xs text-[#14532D]">{assignTarget.application_code}</p>
              </div>
              <button type="button" onClick={() => setAssignTarget(null)} className="rounded-md p-1 text-[#465B4C] hover:bg-[#F5F7F4]">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-3 text-sm">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Target Workflow Role</label>
                <select
                  value={assignRole}
                  onChange={(e) => {
                    const nextRole = e.target.value;
                    setAssignRole(nextRole);
                    const nextFirst = officers.find((o) => o.roles.includes(nextRole));
                    setAssignOfficerId(nextFirst ? String(nextFirst.id) : '');
                  }}
                  className="tg-input"
                >
                  <option value="VAO">VAO</option>
                  <option value="TAHSILDAR">Tahsildar</option>
                  <option value="FOREST_OFFICER">Forest Officer</option>
                  <option value="SUB_COLLECTOR">Sub-Collector</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#465B4C]">Authorized Officer</label>
                {roleCandidates.length === 0 ? (
                  <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                    No active officers with role {assignRole.replace(/_/g, ' ')} found. Provision one in Users &amp; Roles first.
                  </p>
                ) : (
                  <select
                    required
                    value={assignOfficerId}
                    onChange={(e) => setAssignOfficerId(e.target.value)}
                    className="tg-input"
                  >
                    {roleCandidates.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.full_name} ({o.email})
                      </option>
                    ))}
                  </select>
                )}
              </div>
            </div>
            <div className="flex justify-end gap-2 border-t border-[#D9E2D9] pt-3">
              <button type="button" onClick={() => setAssignTarget(null)} className="tg-btn-secondary">
                Cancel
              </button>
              <button type="submit" disabled={assigning || !assignOfficerId} className="tg-btn-primary">
                {assigning ? 'Assigning...' : 'Confirm Assignment'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
