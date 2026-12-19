import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  CheckCircle2,
  Download,
  FileText,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import { apiDownloadFile, apiFetch } from '../api/client';
import { useToast } from '../context/ToastContext';

export default function ValidationExportPage() {
  const { reportId } = useParams();
  const { notify } = useToast();

  const [report, setReport] = useState<any>(null);
  const [validation, setValidation] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);

  const runValidation = async () => {
    if (!reportId) return;
    setBusy(true);
    try {
      const val = await apiFetch(`/exports/reports/${reportId}/validate`, { method: 'POST' });
      setValidation(val);
      const rep = await apiFetch(`/reports/${reportId}`);
      setReport(rep);
    } catch (e: any) {
      notify(e.message || 'Validation failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    runValidation();
  }, [reportId]);

  const handleDownload = async (kind: 'docx' | 'pdf' | 'analysis-pdf' | 'references' | 'archive' | 'source-code', fallback: string) => {
    if (!reportId) return;
    setExporting(kind);
    try {
      const res = await apiDownloadFile(`/exports/reports/${reportId}/download/${kind}`, fallback, 'POST');
      notify(`Exported ${res.filename} successfully!`, 'success');
    } catch (e: any) {
      notify(e.message || 'Export failed', 'error');
    } finally {
      setExporting(null);
    }
  };

  if (busy && !validation) {
    return <div className="py-16 text-center text-sm text-slate-500">Running 17-point compliance validation and two-pass pagination...</div>;
  }

  const overall = validation?.overall_status || 'WARNING';
  const summary = validation?.summary || {};
  const idxData = report?.index_data_json || {};

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to={`/editor/${reportId}`} className="inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline mb-1">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Document Editor
          </Link>
          <h1 className="text-2xl font-bold text-navy-900">Report Validation &amp; Final Export</h1>
          <p className="text-sm text-slate-600">{report?.title}</p>
        </div>
        <button
          onClick={runValidation}
          disabled={busy}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} /> Re-Run Validation
        </button>
      </div>

      {/* Overall Compliance Status Banner */}
      <div
        className={`rounded-2xl border-2 p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 ${
          overall === 'PASS'
            ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
            : overall === 'WARNING'
            ? 'bg-amber-50 border-amber-300 text-amber-900'
            : 'bg-red-50 border-red-300 text-red-900'
        }`}
      >
        <div className="flex items-start gap-3">
          {overall === 'PASS' && <CheckCircle2 className="w-8 h-8 text-emerald-600 shrink-0" />}
          {overall === 'WARNING' && <AlertTriangle className="w-8 h-8 text-amber-600 shrink-0" />}
          {overall === 'FAIL' && <XCircle className="w-8 h-8 text-red-600 shrink-0" />}
          <div>
            <div className="text-lg font-bold">
              Validation Status: {overall === 'PASS' ? 'FULLY COMPLIANT (PASS)' : overall === 'WARNING' ? 'PASSED WITH ADVISORIES (WARNING)' : 'MANDATORY CHECKS FAILED (FAIL)'}
            </div>
            <p className="text-xs mt-1 opacity-90">
              {summary.passed || 0} Passed · {summary.warnings || 0} Warnings · {summary.failed || 0} Failed ·{' '}
              <strong>{summary.page_count || 0} Rendered A4 Pages</strong>
              {summary.min_pages_required ? ` (Min Required: ${summary.min_pages_required})` : ''}
              {summary.diagrams_count !== undefined ? ` · ${summary.diagrams_count} Figures · ${summary.tables_count || 0} Tables · ${summary.references_count || 0} References` : ''}
            </p>
          </div>
        </div>
        {overall === 'FAIL' && (
          <Link to={`/editor/${reportId}`} className="px-4 py-2 rounded-lg bg-red-700 text-white text-xs font-semibold shrink-0 text-center">
            Fix Issues in Editor
          </Link>
        )}
      </div>

      {/* Download Cards */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4">
        <h2 className="text-base font-bold text-navy-900">Export Submission-Ready Files</h2>
        <p className="text-xs text-slate-500">
          Both DOCX (fully editable) and PDF (preserved final A4 layout) share identical two-pass rendered page numbers, TOC, List of Figures, and List of Tables.
        </p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <button
            onClick={() => handleDownload('docx', 'Academic_Report.docx')}
            disabled={!!exporting}
            className="flex items-center justify-center gap-2 py-3.5 px-4 rounded-xl bg-navy-800 hover:bg-navy-700 text-white font-semibold text-sm disabled:opacity-50"
          >
            <Download className="w-4 h-4" />
            {exporting === 'docx' ? 'Compiling DOCX...' : 'Download Editable DOCX'}
          </button>
          <button
            onClick={() => handleDownload('pdf', 'Academic_Report.pdf')}
            disabled={!!exporting}
            className="flex items-center justify-center gap-2 py-3.5 px-4 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white font-semibold text-sm disabled:opacity-50"
          >
            <Download className="w-4 h-4" />
            {exporting === 'pdf' ? 'Rendering PDF...' : 'Download Rendered PDF'}
          </button>
          <button
            onClick={() => handleDownload('archive', 'Project_Report_Archive.zip')}
            disabled={!!exporting}
            className="flex items-center justify-center gap-2 py-3.5 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold text-sm disabled:opacity-50"
          >
            <Archive className="w-4 h-4" />
            {exporting === 'archive' ? 'Packaging ZIP...' : 'Download Full Archive (ZIP)'}
          </button>
          <button
            onClick={() => handleDownload('references', 'References.txt')}
            disabled={!!exporting}
            className="flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-slate-300 hover:bg-slate-50 text-slate-800 font-semibold text-xs"
          >
            <FileText className="w-4 h-4" /> Export Reference List (.txt)
          </button>
          <button
            onClick={() => handleDownload('source-code', 'Source_Code_Package.zip')}
            disabled={!!exporting}
            className="flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-blue-300 bg-blue-50/50 hover:bg-blue-50 text-blue-900 font-semibold text-xs"
          >
            <Archive className="w-4 h-4" />
            {exporting === 'source-code' ? 'Packaging Source...' : 'Download Source-Code Package (ZIP)'}
          </button>
          {report?.latest_analysis && (
            <button
              onClick={() => handleDownload('analysis-pdf', 'Analysis_Summary.pdf')}
              disabled={!!exporting}
              className="flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-emerald-300 bg-emerald-50/50 hover:bg-emerald-50 text-emerald-900 font-semibold text-xs"
            >
              <FileText className="w-4 h-4" /> Download Analysis Summary PDF
            </button>
          )}
        </div>
      </div>

      {/* Itemized 17-Point Validation Checklist */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-3">
        <h2 className="text-base font-bold text-navy-900">Detailed Validation Checks ({validation?.checks?.length || 0})</h2>
        <div className="divide-y divide-slate-100">
          {(validation?.checks || []).map((c: any) => (
            <div key={c.id} className="py-3 flex items-start justify-between gap-4">
              <div className="flex items-start gap-2.5">
                {c.status === 'PASS' && <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />}
                {c.status === 'WARNING' && <AlertTriangle className="w-4 h-4 text-amber-600 mt-0.5 shrink-0" />}
                {c.status === 'FAIL' && <XCircle className="w-4 h-4 text-red-600 mt-0.5 shrink-0" />}
                <div>
                  <div className="text-sm font-semibold text-slate-900">
                    {c.title}{' '}
                    <span className="text-[11px] font-normal text-slate-400">({c.category}{c.mandatory ? ' · Mandatory' : ''})</span>
                  </div>
                  <div className="text-xs text-slate-600 mt-0.5">{c.detail}</div>
                </div>
              </div>
              <span
                className={`px-2 py-0.5 rounded text-[11px] font-bold shrink-0 ${
                  c.status === 'PASS' ? 'bg-emerald-50 text-emerald-700' : c.status === 'WARNING' ? 'bg-amber-50 text-amber-800' : 'bg-red-50 text-red-700'
                }`}
              >
                {c.status}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Verified Generated Index Preview */}
      {idxData.toc?.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-3">
          <h2 className="text-base font-bold text-navy-900">Verified Auto-Generated Table of Contents</h2>
          <div className="grid md:grid-cols-2 gap-6 text-xs">
            <div className="space-y-1">
              {idxData.toc.map((it: any, i: number) => (
                <div key={i} className={`flex justify-between py-0.5 border-b border-dotted border-slate-200 ${it.level <= 1 ? 'font-bold text-navy-900' : it.level >= 3 ? 'pl-6 italic text-slate-600' : 'pl-3 text-slate-700'}`}>
                  <span>{it.sr_no ? `${it.sr_no} ` : ''}{it.title}</span>
                  <span className="font-mono">{it.page_label}</span>
                </div>
              ))}
            </div>
            <div className="space-y-4">
              <div>
                <div className="font-bold text-navy-900 mb-1">List of Figures ({idxData.lof?.length || 0})</div>
                {(idxData.lof || []).map((f: any, i: number) => (
                  <div key={i} className="flex justify-between py-0.5 border-b border-dotted border-slate-200 text-slate-700">
                    <span>{f.number}: {f.title}</span>
                    <span className="font-mono">{f.page_label}</span>
                  </div>
                ))}
              </div>
              <div>
                <div className="font-bold text-navy-900 mb-1">List of Tables ({idxData.lot?.length || 0})</div>
                {(idxData.lot || []).map((t: any, i: number) => (
                  <div key={i} className="flex justify-between py-0.5 border-b border-dotted border-slate-200 text-slate-700">
                    <span>{t.number}: {t.title}</span>
                    <span className="font-mono">{t.page_label}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
