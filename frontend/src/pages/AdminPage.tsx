import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  Building2,
  CheckCircle2,
  Cpu,
  FileCode2,
  Plus,
  Save,
  ShieldCheck,
  Upload,
  Users,
} from 'lucide-react';
import { apiFetch, apiUploadWithProgress } from '../api/client';
import { useToast } from '../context/ToastContext';

type AdminTab = 'overview' | 'templates' | 'institution' | 'users' | 'ai_storage' | 'errors';

export default function AdminPage() {
  const { notify } = useToast();
  const [tab, setTab] = useState<AdminTab>('overview');
  const [stats, setStats] = useState<any>(null);
  const [templates, setTemplates] = useState<any[]>([]);
  const [selectedTpl, setSelectedTpl] = useState<any>(null);
  const [tplJsonText, setTplJsonText] = useState('');
  const [configs, setConfigs] = useState<any>({});
  const [users, setUsers] = useState<any[]>([]);
  const [errors, setErrors] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    try {
      const [st, tpls, cfgs, us, errs] = await Promise.all([
        apiFetch('/admin/stats'),
        apiFetch('/templates'),
        apiFetch('/admin/configs'),
        apiFetch('/admin/users'),
        apiFetch('/admin/errors'),
      ]);
      setStats(st);
      setTemplates(tpls);
      if (tpls.length && !selectedTpl) {
        setSelectedTpl(tpls[0]);
        setTplJsonText(JSON.stringify(tpls[0].config_json, null, 2));
      }
      setConfigs(cfgs);
      setUsers(us);
      setErrors(errs);
    } catch (e: any) {
      notify(e.message || 'Failed to load admin console', 'error');
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSaveTemplateConfig = async () => {
    if (!selectedTpl) return;
    setBusy(true);
    try {
      const parsed = JSON.parse(tplJsonText);
      const updated = await apiFetch(`/templates/${selectedTpl.id}`, {
        method: 'PUT',
        body: JSON.stringify({ config_json: parsed }),
      });
      setSelectedTpl(updated);
      notify('Template configuration updated!', 'success');
      await loadAll();
    } catch (e: any) {
      notify(e.message || 'Invalid JSON or save error', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleCloneNewVersion = async () => {
    if (!selectedTpl) return;
    const nextVer = window.prompt('Enter new template version (e.g., 1.1.0):', '1.1.0');
    if (!nextVer) return;
    setBusy(true);
    try {
      const created = await apiFetch('/templates', {
        method: 'POST',
        body: JSON.stringify({
          template_code: selectedTpl.template_code,
          name: `${selectedTpl.name} (v${nextVer})`,
          version: nextVer,
          status: 'draft',
          config_json: JSON.parse(tplJsonText),
        }),
      });
      setSelectedTpl(created);
      setTplJsonText(JSON.stringify(created.config_json, null, 2));
      notify(`Created draft template version v${nextVer}. Publish when ready!`, 'success');
      await loadAll();
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handlePublishTemplate = async (id: string) => {
    setBusy(true);
    try {
      await apiFetch(`/templates/${id}/publish?set_as_default=true`, { method: 'POST' });
      notify('Published as approved default college template! Existing reports preserve their original version.', 'success');
      await loadAll();
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleUploadTemplateSource = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedTpl) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      await apiUploadWithProgress(`/templates/${selectedTpl.id}/upload-source`, fd);
      notify(`Uploaded official template document: ${file.name}`, 'success');
      await loadAll();
    } catch (err: any) {
      notify(err.message, 'error');
    }
    e.target.value = '';
  };

  const handleSaveConfig = async (key: string, val: any) => {
    setBusy(true);
    try {
      await apiFetch(`/admin/configs/${key}`, {
        method: 'PUT',
        body: JSON.stringify({ value_json: val }),
      });
      notify(`Saved ${key.replace(/_/g, ' ')}`, 'success');
      await loadAll();
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const inst = configs.institution_defaults || {};
  const acad = configs.academic_years || { active_year: '2026 – 2027', available_years: [] };
  const aiCfg = configs.ai_config || {};
  const stCfg = configs.storage_config || {};

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-navy-800 text-white flex items-center justify-center">
          <ShieldCheck className="w-5 h-5" />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Administrator Panel</h1>
          <p className="text-xs text-slate-600">
            Manage approved college templates, formatting rules, institutional defaults, users, AI/storage settings, and system logs.
          </p>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {[
          { id: 'overview', label: 'Overview', icon: ShieldCheck },
          { id: 'templates', label: 'Templates & Formatting', icon: FileCode2 },
          { id: 'institution', label: 'Institution & Years', icon: Building2 },
          { id: 'users', label: 'Users & Roles', icon: Users },
          { id: 'ai_storage', label: 'AI & Storage Config', icon: Cpu },
          { id: 'errors', label: `System Errors (${errors.length})`, icon: AlertOctagon },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id as AdminTab)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold transition ${
                tab === t.id ? 'bg-navy-800 text-white' : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {tab === 'overview' && stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {[
            { label: 'Total Users', val: stats.users_total, sub: `${stats.students_total} students · ${stats.admins_total} admins` },
            { label: 'Total Reports', val: stats.reports_total, sub: `Mode A: ${stats.reports_mode_a} · Mode B: ${stats.reports_mode_b}` },
            { label: 'Exports Generated', val: stats.exports_total, sub: `${stats.templates_total} template version(s)` },
            { label: 'Active AI Engine', val: stats.active_llm_provider, sub: `${stats.errors_total} logged system error(s)` },
          ].map((c, i) => (
            <div key={i} className="bg-white rounded-xl border border-slate-200 p-5">
              <div className="text-xs font-semibold text-slate-500">{c.label}</div>
              <div className="text-2xl font-bold text-navy-900 mt-1">{c.val}</div>
              <div className="text-[11px] text-slate-500 mt-1">{c.sub}</div>
            </div>
          ))}
        </div>
      )}

      {tab === 'templates' && (
        <div className="grid lg:grid-cols-12 gap-5">
          <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-navy-900">Template Versions</h2>
              <button onClick={handleCloneNewVersion} className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline">
                <Plus className="w-3.5 h-3.5" /> New Version
              </button>
            </div>
            {templates.map((t) => (
              <div
                key={t.id}
                onClick={() => {
                  setSelectedTpl(t);
                  setTplJsonText(JSON.stringify(t.config_json, null, 2));
                }}
                className={`p-3 rounded-xl border cursor-pointer transition space-y-1 ${
                  selectedTpl?.id === t.id ? 'border-navy-800 bg-navy-50/40' : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-xs text-navy-900">v{t.version}</span>
                  <div className="flex gap-1">
                    {t.is_default && <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-bold">DEFAULT</span>}
                    <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px] uppercase font-bold">{t.status}</span>
                  </div>
                </div>
                <div className="text-xs text-slate-700">{t.name}</div>
                {!t.is_default && (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handlePublishTemplate(t.id);
                    }}
                    className="mt-1 inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:underline"
                  >
                    <CheckCircle2 className="w-3 h-3" /> Publish &amp; Set Default
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-navy-900">
                  Template Configuration JSON — {selectedTpl?.template_code} (v{selectedTpl?.version})
                </h2>
                <p className="text-[11px] text-slate-500">
                  Edit margins, fonts, heading styles, chapter structures, front-page toggle, report profiles, and validation rules dynamically.
                </p>
              </div>
              <div className="flex gap-2">
                <label className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold cursor-pointer hover:bg-slate-50">
                  <Upload className="w-3.5 h-3.5" /> Upload Template Doc
                  <input type="file" accept=".docx,.pdf,.pptx,.png,.jpg" onChange={handleUploadTemplateSource} className="hidden" />
                </label>
                <button onClick={handleSaveTemplateConfig} disabled={busy} className="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-lg bg-navy-800 text-white text-xs font-semibold">
                  <Save className="w-3.5 h-3.5" /> Save JSON
                </button>
              </div>
            </div>
            <textarea
              rows={22}
              value={tplJsonText}
              onChange={(e) => setTplJsonText(e.target.value)}
              className="w-full rounded-lg border border-slate-300 p-3 font-mono text-xs leading-relaxed"
            />
          </div>
        </div>
      )}

      {tab === 'institution' && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-5 max-w-3xl">
          <h2 className="text-base font-bold text-navy-900">Approved Institution &amp; Academic Year Defaults</h2>
          <div className="grid sm:grid-cols-2 gap-4 text-sm">
            {[
              ['university_name', 'University Name'],
              ['college_name', 'Full College Name'],
              ['department_name', 'Department Name'],
              ['degree_name', 'Default Degree'],
              ['default_hod_name', 'Head of Department (HOD)'],
              ['default_principal_name', 'Principal Name'],
              ['default_coordinator_name', 'Project Coordinator'],
              ['default_place', 'Default Place'],
            ].map(([k, lbl]) => (
              <div key={k}>
                <label className="block text-xs font-semibold text-slate-700 mb-1">{lbl}</label>
                <input
                  value={inst[k] || ''}
                  onChange={(e) => setConfigs({ ...configs, institution_defaults: { ...inst, [k]: e.target.value } })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            ))}
          </div>
          <button onClick={() => handleSaveConfig('institution_defaults', inst)} disabled={busy} className="px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
            Save Institution Defaults
          </button>

          <div className="pt-4 border-t border-slate-100 space-y-3">
            <h3 className="text-sm font-bold text-navy-900">Academic Years</h3>
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Active Academic Year</label>
                <input
                  value={acad.active_year || ''}
                  onChange={(e) => setConfigs({ ...configs, academic_years: { ...acad, active_year: e.target.value } })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Available Years (comma separated)</label>
                <input
                  value={(acad.available_years || []).join(', ')}
                  onChange={(e) =>
                    setConfigs({
                      ...configs,
                      academic_years: { ...acad, available_years: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) },
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
            <button onClick={() => handleSaveConfig('academic_years', acad)} disabled={busy} className="px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
              Update Academic Years
            </button>
          </div>
        </div>
      )}

      {tab === 'users' && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 uppercase text-slate-500">
              <tr>
                <th className="py-2.5 pr-4">Name &amp; Email</th>
                <th className="py-2.5 pr-4">PRN / Roll</th>
                <th className="py-2.5 pr-4">Role</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="py-3 pr-4">
                    <div className="font-semibold text-slate-900">{u.full_name}</div>
                    <div className="text-slate-500">{u.email}</div>
                  </td>
                  <td className="py-3 pr-4 text-slate-600">{u.prn_number || '—'} / {u.roll_number || '—'}</td>
                  <td className="py-3 pr-4 uppercase font-bold text-navy-800">{u.role}</td>
                  <td className="py-3 pr-4">{u.is_active ? <span className="text-emerald-700 font-semibold">Active</span> : <span className="text-red-600 font-semibold">Disabled</span>}</td>
                  <td className="py-3 text-right space-x-2">
                    <button
                      onClick={async () => {
                        await apiFetch(`/admin/users/${u.id}`, {
                          method: 'PUT',
                          body: JSON.stringify({ role: u.role === 'admin' ? 'student' : 'admin' }),
                        });
                        notify('Updated user role', 'success');
                        loadAll();
                      }}
                      className="px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 font-semibold"
                    >
                      Toggle Role
                    </button>
                    <button
                      onClick={async () => {
                        await apiFetch(`/admin/users/${u.id}`, {
                          method: 'PUT',
                          body: JSON.stringify({ is_active: !u.is_active }),
                        });
                        notify('Updated account status', 'success');
                        loadAll();
                      }}
                      className="px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 font-semibold"
                    >
                      {u.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'ai_storage' && (
        <div className="grid md:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4 text-sm">
            <h2 className="text-base font-bold text-navy-900">AI / LLM Provider Configuration</h2>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Provider Mode</label>
              <select
                value={aiCfg.provider || 'auto'}
                onChange={(e) => setConfigs({ ...configs, ai_config: { ...aiCfg, provider: e.target.value } })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                <option value="auto">Auto (Use configured API key or built-in structured engine)</option>
                <option value="gemini">Google Gemini API</option>
                <option value="openai">OpenAI API</option>
                <option value="openai_compatible">Custom OpenAI-Compatible / Ollama</option>
                <option value="deterministic">Offline Deterministic Academic Engine</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Gemini API Key (Stored securely on backend)</label>
              <input
                type="password"
                value={aiCfg.gemini_api_key || ''}
                onChange={(e) => setConfigs({ ...configs, ai_config: { ...aiCfg, gemini_api_key: e.target.value } })}
                placeholder="Paste GEMINI_API_KEY (never exposed to students)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">OpenAI API Key</label>
              <input
                type="password"
                value={aiCfg.openai_api_key || ''}
                onChange={(e) => setConfigs({ ...configs, ai_config: { ...aiCfg, openai_api_key: e.target.value } })}
                placeholder="Paste OPENAI_API_KEY"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={Boolean(aiCfg.use_uploads_for_training)}
                onChange={(e) => setConfigs({ ...configs, ai_config: { ...aiCfg, use_uploads_for_training: e.target.checked } })}
              />
              Allow uploaded reports for model training (Default: OFF for student data privacy)
            </label>
            <button onClick={() => handleSaveConfig('ai_config', aiCfg)} disabled={busy} className="px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
              Save AI Configuration
            </button>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4 text-sm">
            <h2 className="text-base font-bold text-navy-900">Storage &amp; Upload Security</h2>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Storage Backend</label>
              <select
                value={stCfg.backend || 'local'}
                onChange={(e) => setConfigs({ ...configs, storage_config: { ...stCfg, backend: e.target.value } })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                <option value="local">Local Disk Storage (Development)</option>
                <option value="s3">Cloud S3-Compatible Object Storage (Production)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Max File Upload Size (MB)</label>
              <input
                type="number"
                value={stCfg.max_upload_size_mb || 50}
                onChange={(e) => setConfigs({ ...configs, storage_config: { ...stCfg, max_upload_size_mb: Number(e.target.value) } })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button onClick={() => handleSaveConfig('storage_config', stCfg)} disabled={busy} className="px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
              Save Storage Settings
            </button>
          </div>
        </div>
      )}

      {tab === 'errors' && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-navy-900">System Error Logs</h2>
            <button
              onClick={async () => {
                await apiFetch('/admin/errors', { method: 'DELETE' });
                notify('Error logs cleared', 'success');
                loadAll();
              }}
              className="px-3 py-1.5 rounded bg-red-50 text-red-700 text-xs font-semibold"
            >
              Clear Logs
            </button>
          </div>
          {errors.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">Zero system errors recorded.</div>
          ) : (
            <div className="space-y-2">
              {errors.map((er) => (
                <div key={er.id} className="p-3 rounded-lg border border-red-200 bg-red-50/40 text-xs space-y-1">
                  <div className="font-bold text-red-800">
                    [{er.level}] {er.module} · {er.endpoint} — {new Date(er.created_at).toLocaleString()}
                  </div>
                  <div className="text-slate-800">{er.message}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
