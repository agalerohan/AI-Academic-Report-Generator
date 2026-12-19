import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Download,
  FileCheck2,
  FileEdit,
  FileUp,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Wrench,
  XCircle,
} from 'lucide-react';
import { apiDownloadFile, apiFetch, apiUploadWithProgress } from '../api/client';
import { useToast } from '../context/ToastContext';

export default function ImproveReportPage() {
  const { reportId: routeId } = useParams();
  const nav = useNavigate();
  const { notify } = useToast();

  const [reportId, setReportId] = useState<string | null>(routeId || null);
  const [title, setTitle] = useState('');
  const [guideName, setGuideName] = useState('');
  const [reportType, setReportType] = useState('btech_mini_project');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadPct, setUploadPct] = useState(0);
  const [busy, setBusy] = useState(false);

  const [analysis, setAnalysis] = useState<any>(null);
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [correctionLevel, setCorrectionLevel] = useState<'formatting_only' | 'formatting_and_structure' | 'complete'>('formatting_and_structure');
  const [changes, setChanges] = useState<any[]>([]);
  const [decisions, setDecisions] = useState<Record<string, 'approved' | 'rejected'>>({});

  const loadAnalysis = async (rid: string) => {
    setBusy(true);
    try {
      const data = await apiFetch(`/analyzer/${rid}/analysis`);
      setAnalysis(data);
      setCorrectionLevel(data.correction_level || 'formatting_and_structure');
      setChanges(data.changes || []);
      const initDec: Record<string, 'approved' | 'rejected'> = {};
      (data.changes || []).forEach((c: any) => {
        initDec[c.id] = c.status === 'rejected' ? 'rejected' : 'approved';
      });
      setDecisions(initDec);
    } catch (e: any) {
      notify(e.message || 'Could not load document analysis', 'error');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (routeId) {
      setReportId(routeId);
      loadAnalysis(routeId);
    }
  }, [routeId]);

  const handleUploadAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      notify('Select a DOCX or PDF report to analyze', 'error');
      return;
    }
    setBusy(true);
    setUploadPct(5);
    try {
      const fd = new FormData();
      fd.append('file', selectedFile);
      fd.append('title', title);
      fd.append('guide_name', guideName);
      fd.append('report_type', reportType);
      fd.append('sync', 'true');
      const res = await apiUploadWithProgress('/analyzer/upload', fd, (p) => setUploadPct(Math.max(10, p)));
      setReportId(res.report_id);
      notify('Document extracted and analyzed against the official college template!', 'success');
      nav(`/improve/${res.report_id}`, { replace: true });
      await loadAnalysis(res.report_id);
    } catch (err: any) {
      notify(err.message || 'Upload and analysis failed', 'error');
    } finally {
      setBusy(false);
      setUploadPct(0);
    }
  };

  const handleApplyCorrection = async () => {
    if (!reportId) return;
    setBusy(true);
    try {
      const res = await apiFetch(`/analyzer/${reportId}/correct?sync=true`, {
        method: 'POST',
        body: JSON.stringify({ correction_level: correctionLevel, preserve_original_content: true }),
      });
      setChanges(res.changes || []);
      const initDec: Record<string, 'approved' | 'rejected'> = {};
      (res.changes || []).forEach((c: any) => {
        initDec[c.id] = 'approved';
      });
      setDecisions(initDec);
      await loadAnalysis(reportId);
      notify(`Applied automatic corrections (${correctionLevel.replace(/_/g, ' ')})! Review before/after diffs below.`, 'success');
    } catch (e: any) {
      notify(e.message || 'Correction failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveDecisions = async () => {
    if (!reportId) return;
    setBusy(true);
    try {
      const res = await apiFetch(`/analyzer/${reportId}/changes/decide`, {
        method: 'POST',
        body: JSON.stringify({ decisions }),
      });
      setChanges(res.changes || []);
      notify(`Saved diff review: ${res.approved} approved, ${res.reverted} reverted to original text.`, 'success');
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const scoreColor = (v: number) =>
    v >= 85 ? 'text-emerald-700 bg-emerald-50 border-emerald-200' : v >= 65 ? 'text-amber-800 bg-amber-50 border-amber-200' : 'text-red-700 bg-red-50 border-red-200';

  const filteredFindings = (analysis?.findings || []).filter(
    (f: any) => categoryFilter === 'all' || f.category === categoryFilter,
  );

  return (
    <div className="space-y-6">
      <div>
        <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Mode B · Report Analysis &amp; Correction Engine</span>
        <h1 className="text-2xl font-bold text-navy-900 mt-1">Analyze, Correct &amp; Format Existing Project Report</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Upload an existing DOCX or PDF (including scanned image-based PDFs via OCR). Your original file is preserved untouched.
        </p>
      </div>

      {/* Stage 1: Upload Form (shown when no reportId loaded yet) */}
      {!analysis && (
        <form onSubmit={handleUploadAnalyze} className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 space-y-5 max-w-3xl">
          <div className="flex items-center gap-2 text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3.5 py-2.5">
            <ShieldCheck className="w-4 h-4 shrink-0" />
            <span>Original document preservation guaranteed — we never overwrite or destroy your uploaded file.</span>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Project Title (optional — inferred from filename if blank)</label>
              <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g., Plant Disease Identification Using Machine Learning" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Project Guide Name</label>
              <input value={guideName} onChange={(e) => setGuideName(e.target.value)} placeholder="Prof. ..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Target College Profile</label>
              <select value={reportType} onChange={(e) => setReportType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white">
                <option value="btech_mini_project">B.Tech Seminar &amp; Mini-Project (30–50 pp.)</option>
                <option value="btech_major_project">B.Tech Final Year Project (50–70 pp.)</option>
                <option value="mtech_project">M.Tech Project Report (65–95 pp.)</option>
              </select>
            </div>
          </div>

          <label className="block border-2 border-dashed border-slate-300 hover:border-emerald-500 rounded-xl p-8 text-center cursor-pointer transition bg-slate-50/50">
            <FileUp className="w-10 h-10 text-emerald-600 mx-auto mb-2" />
            <div className="text-sm font-semibold text-slate-800">
              {selectedFile ? selectedFile.name : 'Click to select existing DOCX or PDF report'}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              Supports .docx, digital .pdf, and scanned image-based .pdf (automatic OCR) up to 50 MB
            </div>
            <input
              type="file"
              accept=".docx,.pdf"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="hidden"
            />
          </label>

          {uploadPct > 0 && (
            <div className="space-y-1">
              <div className="h-2.5 bg-slate-100 rounded-full overflow-hidden">
                <div className="h-full bg-emerald-600 transition-all" style={{ width: `${uploadPct}%` }} />
              </div>
              <div className="text-xs text-slate-600">Uploading &amp; running deep compliance inspection ({uploadPct}%)...</div>
            </div>
          )}

          <button
            type="submit"
            disabled={busy || !selectedFile}
            className="w-full py-3 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white font-semibold text-sm disabled:opacity-50"
          >
            {busy ? 'Extracting & Analyzing Document...' : 'Upload & Run Compliance Analysis'}
          </button>
        </form>
      )}

      {/* Stage 2: Detailed Compliance Analysis Dashboard */}
      {analysis && (
        <>
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-5">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-navy-900">Document Analysis Results</h2>
                <p className="text-xs text-slate-500">
                  Extraction: <span className="font-semibold">{analysis.extraction_method}</span>
                  {analysis.ocr_used ? ' (OCR applied)' : ''} · {analysis.stats?.estimated_pages} pages · {analysis.stats?.word_count} words · {analysis.stats?.image_count} images · {analysis.stats?.reference_count} references
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => reportId && apiDownloadFile(`/analyzer/${reportId}/original-file`, 'original_report', 'GET')}
                  className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50"
                >
                  <Download className="w-3.5 h-3.5" /> Preserved Original
                </button>
                <button
                  onClick={() => reportId && apiDownloadFile(`/exports/reports/${reportId}/download/analysis-pdf`, 'Analysis_Summary.pdf', 'POST')}
                  className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-navy-50 text-navy-800 hover:bg-navy-100"
                >
                  <Download className="w-3.5 h-3.5" /> Analysis Report PDF
                </button>
              </div>
            </div>

            {/* Real Calculated Compliance Score Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3">
              {[
                { key: 'overall', label: 'Overall' },
                { key: 'structure', label: 'Structure' },
                { key: 'formatting', label: 'Formatting' },
                { key: 'index_pagination', label: 'Index & Pages' },
                { key: 'references', label: 'References' },
                { key: 'figures_tables', label: 'Figures & Tables' },
                { key: 'content', label: 'Content & Style' },
              ].map((m) => {
                const val = analysis.scores?.[m.key] ?? 0;
                return (
                  <div key={m.key} className={`rounded-xl border p-3.5 text-center ${scoreColor(val)}`}>
                    <div className="text-2xl font-bold">{val}%</div>
                    <div className="text-[11px] font-semibold mt-0.5">{m.label}</div>
                  </div>
                );
              })}
            </div>

            {/* Findings Filter & Table */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-800">
                  Detected Compliance Issues ({filteredFindings.length})
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {['all', 'structure', 'formatting', 'index_pagination', 'references', 'figures_tables', 'content'].map((cat) => (
                    <button
                      key={cat}
                      onClick={() => setCategoryFilter(cat)}
                      className={`px-2.5 py-1 rounded-md text-xs font-semibold ${
                        categoryFilter === cat ? 'bg-navy-800 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {cat.replace('_', ' ')}
                    </button>
                  ))}
                </div>
              </div>

              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
                    <tr>
                      <th className="p-3">Severity</th>
                      <th className="p-3">Issue Description</th>
                      <th className="p-3">Affected Page / Section</th>
                      <th className="p-3">Required Correction</th>
                      <th className="p-3">Auto-Fix</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredFindings.length === 0 ? (
                      <tr><td colSpan={5} className="p-6 text-center text-emerald-700 font-medium">No issues detected in this category!</td></tr>
                    ) : (
                      filteredFindings.map((f: any) => (
                        <tr key={f.id} className="hover:bg-slate-50/70">
                          <td className="p-3">
                            {f.severity === 'fail' ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-red-50 text-red-700 font-semibold">
                                <XCircle className="w-3.5 h-3.5" /> Fail
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 text-amber-800 font-semibold">
                                <AlertTriangle className="w-3.5 h-3.5" /> Warning
                              </span>
                            )}
                          </td>
                          <td className="p-3 font-medium text-slate-900">{f.description}</td>
                          <td className="p-3 text-slate-600">{f.location}</td>
                          <td className="p-3 text-slate-700">{f.required_correction}</td>
                          <td className="p-3">
                            {f.auto_fixable ? (
                              <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 font-semibold">Automated</span>
                            ) : (
                              <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600">Manual</span>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Stage 3: Choose Correction Level */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4">
            <h2 className="text-lg font-bold text-navy-900 flex items-center gap-2">
              <Wrench className="w-5 h-5 text-blue-600" />
              Select Automatic Correction Level
            </h2>
            <p className="text-xs text-slate-500">
              Your original technical explanations, results, and diagrams are preserved. Never rewrites the complete report unnecessarily.
            </p>
            <div className="grid md:grid-cols-3 gap-4">
              {[
                {
                  id: 'formatting_only',
                  title: '1. Fix Formatting Only',
                  desc: 'Corrects A4 page setup, 1.5"/1" margins, Times New Roman, 1.5 spacing, 0.5 cm indent, justified alignment, image dimensions, captions, and TOC without touching your text.',
                },
                {
                  id: 'formatting_and_structure',
                  title: '2. Formatting + Document Structure',
                  desc: 'Fixes all formatting rules plus inserts missing official front pages (Cover, Certificates, Acknowledgement, Abstract, Lists) and missing mandatory chapter headings.',
                },
                {
                  id: 'complete',
                  title: '3. Complete Improvement',
                  desc: 'Fixes formatting, structure, formal academic language (removes first-person pronouns & duplicates), verifies references/DOIs via Crossref, and scaffolds missing mandatory sections.',
                },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setCorrectionLevel(opt.id as any)}
                  className={`p-4 rounded-xl border-2 text-left transition ${
                    correctionLevel === opt.id ? 'border-navy-800 bg-navy-50/40' : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="font-bold text-sm text-navy-900 mb-1">{opt.title}</div>
                  <p className="text-xs text-slate-600 leading-relaxed">{opt.desc}</p>
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="button"
                disabled={busy}
                onClick={handleApplyCorrection}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-navy-800 hover:bg-navy-700 text-white text-sm font-semibold disabled:opacity-50"
              >
                <Sparkles className="w-4 h-4" />
                {busy ? 'Applying Corrections...' : 'Run Automatic Correction Engine'}
              </button>
              {reportId && analysis.corrections_applied?.length > 0 && (
                <>
                  <button
                    onClick={() => nav(`/editor/${reportId}`)}
                    className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-blue-50 text-blue-800 hover:bg-blue-100 text-sm font-semibold"
                  >
                    <FileEdit className="w-4 h-4" /> Open in Document Editor
                  </button>
                  <button
                    onClick={() => nav(`/validate/${reportId}`)}
                    className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-700 text-white hover:bg-emerald-600 text-sm font-semibold"
                  >
                    <FileCheck2 className="w-4 h-4" /> Validate &amp; Export DOCX/PDF
                  </button>
                </>
              )}
            </div>

            {analysis.corrections_applied?.length > 0 && (
              <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 space-y-1">
                <div className="font-bold flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4" /> Corrections Applied:
                </div>
                {analysis.corrections_applied.map((item: string, i: number) => (
                  <div key={i}>• {item}</div>
                ))}
              </div>
            )}
          </div>

          {/* Stage 4: Before-and-After Comparison with Approve / Reject per change */}
          {changes.length > 0 && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <div>
                  <h2 className="text-lg font-bold text-navy-900">Before &amp; After Content Comparison ({changes.length})</h2>
                  <p className="text-xs text-slate-500">Approve AI modifications or click &ldquo;Keep Original&rdquo; to retain your exact text.</p>
                </div>
                <button
                  onClick={handleSaveDecisions}
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-navy-800 hover:bg-navy-700 text-white text-xs font-semibold"
                >
                  Save Review Decisions
                </button>
              </div>

              <div className="space-y-4">
                {changes.map((c: any) => {
                  const dec = decisions[c.id] || c.status || 'approved';
                  return (
                    <div key={c.id} className="rounded-xl border border-slate-200 overflow-hidden">
                      <div className="bg-slate-50 px-4 py-2.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                        <div className="text-xs">
                          <span className="font-bold text-navy-900">{c.section}</span>
                          <span className="ml-2 px-2 py-0.5 rounded bg-blue-100 text-blue-800 uppercase text-[10px] font-bold">{c.change_type}</span>
                          <span className="ml-2 text-slate-500">{c.reason}</span>
                        </div>
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => setDecisions((p) => ({ ...p, [c.id]: 'approved' }))}
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold ${
                              dec === 'approved' ? 'bg-emerald-600 text-white' : 'bg-white border border-slate-300 text-slate-600'
                            }`}
                          >
                            <Check className="w-3.5 h-3.5" /> Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => setDecisions((p) => ({ ...p, [c.id]: 'rejected' }))}
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold ${
                              dec === 'rejected' ? 'bg-amber-600 text-white' : 'bg-white border border-slate-300 text-slate-600'
                            }`}
                          >
                            <RotateCcw className="w-3.5 h-3.5" /> Keep Original
                          </button>
                        </div>
                      </div>
                      <div className="grid md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-slate-200 text-xs">
                        <div className="p-4 bg-red-50/30">
                          <div className="font-semibold text-red-800 mb-1.5">Original Document</div>
                          <div className="whitespace-pre-wrap text-slate-700 leading-relaxed max-h-48 overflow-y-auto">
                            {c.original_text || <em className="text-slate-400">(Section was missing in original document)</em>}
                          </div>
                        </div>
                        <div className="p-4 bg-emerald-50/30">
                          <div className="font-semibold text-emerald-800 mb-1.5">Corrected Document</div>
                          <div className="whitespace-pre-wrap text-slate-800 leading-relaxed max-h-48 overflow-y-auto">
                            {c.proposed_text}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
