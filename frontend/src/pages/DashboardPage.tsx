import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Download,
  FileCheck2,
  FileEdit,
  FilePlus2,
  FileSearch,
  FileText,
  History,
  Trash2,
} from 'lucide-react';
import { apiDownloadFile, apiFetch } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

type DashTab = 'all' | 'recent' | 'drafts' | 'completed' | 'processing' | 'downloads';

export default function DashboardPage() {
  const { user } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();
  const [data, setData] = useState<any>(null);
  const [tab, setTab] = useState<DashTab>('all');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiFetch('/reports/dashboard/overview');
      setData(res);
    } catch (e: any) {
      notify(e.message || 'Failed to load dashboard', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleDelete = async (id: string, title: string) => {
    if (!window.confirm(`Permanently delete report "${title}"?`)) return;
    try {
      await apiFetch(`/reports/${id}`, { method: 'DELETE' });
      notify('Report deleted', 'success');
      load();
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const handleRedownload = async (exportId: string, filename: string) => {
    try {
      await apiDownloadFile(`/exports/records/${exportId}/download`, filename, 'GET');
      notify(`Downloaded ${filename}`, 'success');
    } catch (e: any) {
      notify(e.message, 'error');
    }
  };

  const getReportList = () => {
    if (!data) return [];
    let list =
      tab === 'recent'
        ? data.recent_projects
        : tab === 'drafts'
        ? data.draft_reports
        : tab === 'completed'
        ? data.completed_reports
        : data.my_reports;
    if (query.trim()) {
      const q = query.toLowerCase();
      list = list.filter((r: any) => r.title.toLowerCase().includes(q) || (r.domain || '').toLowerCase().includes(q));
    }
    return list || [];
  };

  const statusBadge = (status: string, valStatus?: string) => {
    if (valStatus === 'PASS' || status === 'completed') {
      return <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">Completed</span>;
    }
    if (status === 'analyzed') {
      return <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-amber-50 text-amber-800 border border-amber-200">Analyzed</span>;
    }
    if (status === 'validated') {
      return <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-blue-50 text-blue-700 border border-blue-200">Validated</span>;
    }
    return <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-slate-100 text-slate-700 border border-slate-200">{status.replace('_', ' ')}</span>;
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Academic Report Workspace</h1>
          <p className="text-sm text-slate-600 mt-0.5">
            Welcome, <span className="font-semibold text-slate-800">{user?.full_name}</span> · Official DBATU / CSMSS AI &amp; DS Template Active
          </p>
        </div>
        {data && (
          <div className="flex flex-wrap gap-3 text-xs">
            <div className="px-3 py-2 bg-white rounded-lg border border-slate-200">
              <span className="text-slate-500">My Reports:</span>{' '}
              <span className="font-bold text-navy-800">{data.counts.total_reports}</span>
            </div>
            <div className="px-3 py-2 bg-white rounded-lg border border-slate-200">
              <span className="text-slate-500">Drafts:</span>{' '}
              <span className="font-bold text-amber-700">{data.counts.draft_reports}</span>
            </div>
            <div className="px-3 py-2 bg-white rounded-lg border border-slate-200">
              <span className="text-slate-500">Completed:</span>{' '}
              <span className="font-bold text-emerald-700">{data.counts.completed_reports}</span>
            </div>
            <div className="px-3 py-2 bg-white rounded-lg border border-slate-200">
              <span className="text-slate-500">Exports:</span>{' '}
              <span className="font-bold text-blue-700">{data.counts.total_downloads}</span>
            </div>
          </div>
        )}
      </div>

      {/* TWO PRIMARY SERVICE CARDS (Section 3) */}
      <div className="grid md:grid-cols-2 gap-6">
        {/* OPTION A */}
        <div className="bg-white rounded-2xl border-2 border-navy-100 hover:border-blue-500 shadow-sm p-7 flex flex-col justify-between transition">
          <div>
            <div className="flex items-center justify-between mb-4">
              <span className="text-xs font-bold tracking-wider uppercase text-blue-700 bg-blue-50 px-2.5 py-1 rounded-md">
                Option A · Mode A
              </span>
              <div className="w-11 h-11 rounded-xl bg-navy-800 text-white flex items-center justify-center">
                <FilePlus2 className="w-6 h-6" />
              </div>
            </div>
            <h2 className="text-xl font-bold text-navy-900 mb-2">CREATE NEW PROJECT REPORT</h2>
            <p className="text-sm text-slate-600 leading-relaxed">
              Generate a complete academic project report using AI. Provide your project details and let AI prepare the complete report in the college-prescribed format.
            </p>
            <ul className="mt-4 space-y-1.5 text-xs text-slate-500">
              <li>• Automatic cover page, certificates, acknowledgement, abstract &amp; borderless TOC</li>
              <li>• All 5 official chapters, verified academic references &amp; project-specific diagrams</li>
              <li>• Live A4 editor, 17-point compliance validation &amp; DOCX/PDF export</li>
            </ul>
          </div>
          <div className="mt-6 pt-4 border-t border-slate-100">
            <Link
              to="/create"
              className="inline-flex items-center justify-center gap-2 w-full py-3 px-4 rounded-xl bg-navy-800 hover:bg-navy-700 text-white font-semibold text-sm transition"
            >
              Create New Report
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>

        {/* OPTION B */}
        <div className="bg-white rounded-2xl border-2 border-emerald-100 hover:border-emerald-500 shadow-sm p-7 flex flex-col justify-between transition">
          <div>
            <div className="flex items-center justify-between mb-4">
              <span className="text-xs font-bold tracking-wider uppercase text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-md">
                Option B · Mode B
              </span>
              <div className="w-11 h-11 rounded-xl bg-emerald-700 text-white flex items-center justify-center">
                <FileSearch className="w-6 h-6" />
              </div>
            </div>
            <h2 className="text-xl font-bold text-navy-900 mb-2">IMPROVE EXISTING PROJECT REPORT</h2>
            <p className="text-sm text-slate-600 leading-relaxed">
              Already prepared your project report? Upload it and let AI analyze, identify mistakes, correct formatting and prepare a college-compliant document.
            </p>
            <ul className="mt-4 space-y-1.5 text-xs text-slate-500">
              <li>• Supports DOCX, PDF &amp; scanned PDFs (OCR) while preserving your original file</li>
              <li>• Real calculated compliance scores across structure, formatting, index &amp; visuals</li>
              <li>• 3 correction levels + side-by-side before/after diff with approve/reject controls</li>
            </ul>
          </div>
          <div className="mt-6 pt-4 border-t border-slate-100">
            <Link
              to="/improve"
              className="inline-flex items-center justify-center gap-2 w-full py-3 px-4 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white font-semibold text-sm transition"
            >
              Upload Existing Report
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </div>

      {/* REPORTS & HISTORY TABS */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 pt-4 border-b border-slate-200 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div className="flex flex-wrap gap-1">
            {[
              { id: 'all', label: 'My Reports', icon: FileText },
              { id: 'recent', label: 'Recent Projects', icon: Clock },
              { id: 'drafts', label: 'Draft Reports', icon: FileEdit },
              { id: 'completed', label: 'Completed Reports', icon: CheckCircle2 },
              { id: 'processing', label: 'Processing History', icon: History },
              { id: 'downloads', label: 'Download History', icon: Download },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  onClick={() => setTab(t.id as DashTab)}
                  className={`flex items-center gap-1.5 px-3 py-2.5 text-xs font-semibold border-b-2 transition ${
                    tab === t.id
                      ? 'border-navy-800 text-navy-900'
                      : 'border-transparent text-slate-500 hover:text-slate-800'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {t.label}
                </button>
              );
            })}
          </div>
          {['all', 'recent', 'drafts', 'completed'].includes(tab) && (
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter reports by title..."
              className="mb-2 md:mb-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs w-full md:w-64"
            />
          )}
        </div>

        <div className="p-5">
          {loading ? (
            <div className="py-12 text-center text-sm text-slate-500">Loading workspace...</div>
          ) : tab === 'processing' ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2.5 pr-4">Task</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 pr-4">Progress</th>
                    <th className="py-2.5 pr-4">Current Step</th>
                    <th className="py-2.5">Started</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(data?.processing_history || []).length === 0 ? (
                    <tr><td colSpan={5} className="py-8 text-center text-slate-400">No background jobs yet.</td></tr>
                  ) : (
                    data.processing_history.map((j: any) => (
                      <tr key={j.id}>
                        <td className="py-3 pr-4 font-medium text-slate-800">{j.job_type.replace(/_/g, ' ')}</td>
                        <td className="py-3 pr-4">{statusBadge(j.status)}</td>
                        <td className="py-3 pr-4 w-36">
                          <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                            <div className="h-full bg-blue-600" style={{ width: `${j.progress_pct}%` }} />
                          </div>
                          <span className="text-[11px] text-slate-500">{j.progress_pct}%</span>
                        </td>
                        <td className="py-3 pr-4 text-xs text-slate-600">{j.error_message || j.current_step}</td>
                        <td className="py-3 text-xs text-slate-500">{new Date(j.created_at).toLocaleString()}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          ) : tab === 'downloads' ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2.5 pr-4">File</th>
                    <th className="py-2.5 pr-4">Format</th>
                    <th className="py-2.5 pr-4">Pages</th>
                    <th className="py-2.5 pr-4">Validation</th>
                    <th className="py-2.5 pr-4">Exported</th>
                    <th className="py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(data?.download_history || []).length === 0 ? (
                    <tr><td colSpan={6} className="py-8 text-center text-slate-400">No downloads recorded yet.</td></tr>
                  ) : (
                    data.download_history.map((d: any) => (
                      <tr key={d.id}>
                        <td className="py-3 pr-4 font-medium text-slate-800">{d.filename}</td>
                        <td className="py-3 pr-4 uppercase text-xs font-semibold text-slate-600">{d.export_type}</td>
                        <td className="py-3 pr-4 text-xs text-slate-600">{d.page_count}</td>
                        <td className="py-3 pr-4">{statusBadge(d.validation_status, d.validation_status)}</td>
                        <td className="py-3 pr-4 text-xs text-slate-500">{new Date(d.created_at).toLocaleString()}</td>
                        <td className="py-3 text-right">
                          <button
                            onClick={() => handleRedownload(d.id, d.filename)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800"
                          >
                            <Download className="w-3.5 h-3.5" />
                            Download
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          ) : getReportList().length === 0 ? (
            <div className="py-12 text-center">
              <FileText className="w-10 h-10 text-slate-300 mx-auto mb-3" />
              <div className="text-sm font-semibold text-slate-700">No reports in this category yet</div>
              <p className="text-xs text-slate-500 mt-1">Start a new project report or upload an existing report above.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2.5 pr-4">Report Title</th>
                    <th className="py-2.5 pr-4">Mode</th>
                    <th className="py-2.5 pr-4">Status</th>
                    <th className="py-2.5 pr-4">Pages</th>
                    <th className="py-2.5 pr-4">Template</th>
                    <th className="py-2.5 pr-4">Updated</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {getReportList().map((r: any) => (
                    <tr key={r.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 pr-4">
                        <div className="font-semibold text-navy-900">{r.title}</div>
                        <div className="text-xs text-slate-500">{r.domain} · {r.academic_year}</div>
                      </td>
                      <td className="py-3.5 pr-4">
                        <span className={`px-2 py-0.5 text-xs font-semibold rounded ${r.mode === 'improve' ? 'bg-emerald-50 text-emerald-700' : 'bg-blue-50 text-blue-700'}`}>
                          {r.mode === 'improve' ? 'Mode B: Improve' : 'Mode A: Create'}
                        </span>
                      </td>
                      <td className="py-3.5 pr-4">{statusBadge(r.status, r.validation_status)}</td>
                      <td className="py-3.5 pr-4 text-xs text-slate-600">{r.page_count || '—'}</td>
                      <td className="py-3.5 pr-4 text-xs text-slate-500">v{r.template_version}</td>
                      <td className="py-3.5 pr-4 text-xs text-slate-500">{new Date(r.updated_at).toLocaleDateString()}</td>
                      <td className="py-3.5 text-right space-x-1.5 whitespace-nowrap">
                        {r.mode === 'improve' && (
                          <button
                            onClick={() => nav(`/improve/${r.id}`)}
                            className="px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                          >
                            Analysis
                          </button>
                        )}
                        <button
                          onClick={() => nav(`/editor/${r.id}`)}
                          className="px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-navy-50 text-navy-800 hover:bg-navy-100"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => nav(`/validate/${r.id}`)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 text-white hover:bg-blue-700"
                        >
                          <FileCheck2 className="w-3.5 h-3.5" />
                          Validate &amp; Export
                        </button>
                        <button
                          onClick={() => handleDelete(r.id, r.title)}
                          className="p-1.5 text-slate-400 hover:text-red-600 align-middle"
                          title="Delete Report"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
