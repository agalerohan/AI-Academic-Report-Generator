import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  BookMarked,
  BookOpen,
  Eye,
  FileCheck2,
  GitBranch,
  History,
  ImagePlus,
  Plus,
  Redo2,
  RefreshCw,
  Save,
  Search,
  Sparkles,
  Table2,
  Trash2,
  Undo2,
} from 'lucide-react';
import { apiFetch, apiFetchBlobUrl, apiUploadWithProgress } from '../api/client';
import MermaidDiagram from '../components/MermaidDiagram';
import { useToast } from '../context/ToastContext';

type EditorPane = 'front_matter' | 'section' | 'diagrams' | 'references' | 'appendices' | 'revisions';

export default function EditorPage() {
  const { reportId } = useParams();
  const nav = useNavigate();
  const { notify } = useToast();

  const [report, setReport] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [pane, setPane] = useState<EditorPane>('section');
  const [activeSectionId, setActiveSectionId] = useState<string | null>(null);
  const [showPreview, setShowPreview] = useState(true);
  const [previewMode, setPreviewMode] = useState<'sheet' | 'pdf'>('sheet');
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string>('');

  // Editable section state + Undo/Redo stack
  const [secTitle, setSecTitle] = useState('');
  const [secContent, setSecContent] = useState('');
  const [secTables, setSecTables] = useState<any[]>([]);
  const [secEquations, setSecEquations] = useState<any[]>([]);
  const [secPageBreak, setSecPageBreak] = useState(false);
  const [undoStack, setUndoStack] = useState<string[]>([]);
  const [redoStack, setRedoStack] = useState<string[]>([]);
  const [regenInstructions, setRegenInstructions] = useState('');

  // Front matter local edit state
  const [fmAbstract, setFmAbstract] = useState('');
  const [fmKeywords, setFmKeywords] = useState('');
  const [fmAck, setFmAck] = useState('');
  const [fmAbbrs, setFmAbbrs] = useState<any[]>([]);
  const [fmSymbols, setFmSymbols] = useState<any[]>([]);
  const [appendices, setAppendices] = useState<any[]>([]);

  // Add Subsection modal state
  const [newSubOpen, setNewSubOpen] = useState(false);
  const [newSub, setNewSub] = useState({ chapter_number: 3, section_number: '3.2.5', section_title: '' });

  // Diagrams state
  const [diagForm, setDiagForm] = useState({ chapter_number: 3, section_number: '3.2', diagram_type: 'architecture', title: '', prompt_notes: '' });
  const [uploadFigTitle, setUploadFigTitle] = useState('');
  const [uploadFigChapter, setUploadFigChapter] = useState(3);
  const [uploadFigSec, setUploadFigSec] = useState('3.2');

  // Research & References state
  const [searchQ, setSearchQ] = useState('');
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [searching, setSearching] = useState(false);
  const [manualRef, setManualRef] = useState({ authors: '', title: '', venue: '', year: '', volume: '', pages: '', doi: '' });

  // Revisions state
  const [revisions, setRevisions] = useState<any[]>([]);

  const loadReport = async (keepSelection = true) => {
    if (!reportId) return;
    try {
      const data = await apiFetch(`/reports/${reportId}`);
      setReport(data);
      const fm = data.front_matter_json || {};
      setFmAbstract(fm.abstract || '');
      setFmKeywords(Array.isArray(fm.keywords) ? fm.keywords.join(', ') : fm.keywords || '');
      setFmAck((fm.acknowledgement_paragraphs || []).join('\n\n'));
      setFmAbbrs(fm.abbreviations || []);
      setFmSymbols(fm.symbols || []);
      setAppendices(data.appendices_json || []);

      const secs = data.sections || [];
      if (secs.length > 0) {
        const chosen = (keepSelection && activeSectionId && secs.find((s: any) => s.id === activeSectionId)) || secs[0];
        selectSection(chosen);
      }
      const revs = await apiFetch(`/reports/${reportId}/revisions`);
      setRevisions(revs || []);
    } catch (e: any) {
      notify(e.message || 'Failed to load report', 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReport(false);
    return () => {
      if (pdfBlobUrl) URL.revokeObjectURL(pdfBlobUrl);
    };
  }, [reportId]);

  const selectSection = (sec: any) => {
    setActiveSectionId(sec.id);
    setSecTitle(sec.section_title || '');
    setSecContent(sec.content_markdown || '');
    setSecTables(sec.tables_json || []);
    setSecEquations(sec.equations_json || []);
    setSecPageBreak(Boolean(sec.page_break_before));
    setUndoStack([]);
    setRedoStack([]);
    setPane('section');
  };

  const handleContentChange = (val: string) => {
    setUndoStack((prev) => [...prev.slice(-25), secContent]);
    setRedoStack([]);
    setSecContent(val);
  };

  const handleUndo = () => {
    if (!undoStack.length) return;
    const prev = undoStack[undoStack.length - 1];
    setRedoStack((r) => [...r, secContent]);
    setUndoStack((u) => u.slice(0, -1));
    setSecContent(prev);
  };

  const handleRedo = () => {
    if (!redoStack.length) return;
    const next = redoStack[redoStack.length - 1];
    setUndoStack((u) => [...u, secContent]);
    setRedoStack((r) => r.slice(0, -1));
    setSecContent(next);
  };

  const activeSection = useMemo(
    () => (report?.sections || []).find((s: any) => s.id === activeSectionId),
    [report, activeSectionId],
  );

  const groupedChapters = useMemo(() => {
    const map = new Map<number, { chapter_number: number; chapter_roman: string; chapter_title: string; sections: any[] }>();
    for (const s of report?.sections || []) {
      if (!map.has(s.chapter_number)) {
        map.set(s.chapter_number, {
          chapter_number: s.chapter_number,
          chapter_roman: s.chapter_roman,
          chapter_title: s.chapter_title,
          sections: [],
        });
      }
      map.get(s.chapter_number)!.sections.push(s);
    }
    return Array.from(map.values()).sort((a, b) => a.chapter_number - b.chapter_number);
  }, [report]);

  const handleSaveSection = async () => {
    if (!reportId || !activeSectionId) return;
    setSaving(true);
    try {
      await apiFetch(`/reports/${reportId}/sections/${activeSectionId}`, {
        method: 'PUT',
        body: JSON.stringify({
          section_title: secTitle,
          content_markdown: secContent,
          tables_json: secTables,
          equations_json: secEquations,
          page_break_before: secPageBreak,
        }),
      });
      notify('Section saved and version snapshot recorded', 'success');
      await loadReport(true);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerateSection = async () => {
    if (!reportId || !activeSectionId) return;
    setSaving(true);
    try {
      const updated = await apiFetch(`/reports/${reportId}/sections/${activeSectionId}/regenerate`, {
        method: 'POST',
        body: JSON.stringify({ instructions: regenInstructions, preserve_tables: true }),
      });
      setSecContent(updated.content_markdown);
      setRegenInstructions('');
      notify('Section regenerated without affecting remaining chapters!', 'success');
      await loadReport(true);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerateChapter = async (chNum: number) => {
    if (!reportId || !window.confirm(`Regenerate all sections of Chapter ${chNum}? Other chapters remain untouched.`)) return;
    setSaving(true);
    try {
      await apiFetch(`/reports/${reportId}/chapters/${chNum}/regenerate`, {
        method: 'POST',
        body: JSON.stringify({ instructions: '', preserve_tables: true }),
      });
      notify(`Chapter ${chNum} regenerated`, 'success');
      await loadReport(true);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleAddSubsection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reportId || !newSub.section_title.trim()) return;
    setSaving(true);
    try {
      await apiFetch(`/reports/${reportId}/sections`, {
        method: 'POST',
        body: JSON.stringify({ ...newSub, level: 3, content_markdown: '' }),
      });
      setNewSubOpen(false);
      setNewSub({ chapter_number: 3, section_number: '3.2.5', section_title: '' });
      notify('Subsection added', 'success');
      await loadReport(true);
    } catch (err: any) {
      notify(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveFrontMatter = async () => {
    if (!reportId) return;
    setSaving(true);
    try {
      await apiFetch(`/reports/${reportId}`, {
        method: 'PUT',
        body: JSON.stringify({
          front_matter_json: {
            ...(report.front_matter_json || {}),
            abstract: fmAbstract,
            keywords: fmKeywords.split(',').map((s) => s.trim()).filter(Boolean),
            acknowledgement_paragraphs: fmAck.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean),
            abbreviations: fmAbbrs,
            symbols: fmSymbols,
          },
          appendices_json: appendices,
        }),
      });
      notify('Front matter & appendices saved', 'success');
      await loadReport(true);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleGenerateDiagram = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reportId || !diagForm.title.trim()) return;
    setSaving(true);
    try {
      await apiFetch(`/diagrams/reports/${reportId}`, {
        method: 'POST',
        body: JSON.stringify(diagForm),
      });
      setDiagForm({ ...diagForm, title: '', prompt_notes: '' });
      notify('Diagram generated and numbered chapter-wise!', 'success');
      await loadReport(true);
    } catch (err: any) {
      notify(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleUploadFigure = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !reportId) return;
    setSaving(true);
    try {
      const fd = new FormData();
      fd.append('title', uploadFigTitle || file.name.replace(/\.[^.]+$/, ''));
      fd.append('chapter_number', String(uploadFigChapter));
      fd.append('section_number', uploadFigSec);
      fd.append('width_in', '5.0');
      fd.append('file', file);
      await apiUploadWithProgress(`/diagrams/reports/${reportId}/upload`, fd);
      setUploadFigTitle('');
      notify('Figure uploaded and added to List of Figures!', 'success');
      await loadReport(true);
    } catch (err: any) {
      notify(err.message, 'error');
    } finally {
      setSaving(false);
      e.target.value = '';
    }
  };

  const handleSearchLiterature = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQ.trim()) return;
    setSearching(true);
    try {
      const res = await apiFetch('/research/search', {
        method: 'POST',
        body: JSON.stringify({ query: searchQ, limit: 10, year_from: 2020 }),
      });
      setSearchResults(res.results || []);
    } catch (err: any) {
      notify(err.message, 'error');
    } finally {
      setSearching(false);
    }
  };

  const handleAddReference = async (paper: any) => {
    if (!reportId) return;
    setSaving(true);
    try {
      await apiFetch(`/research/reports/${reportId}/references?verify_online=true`, {
        method: 'POST',
        body: JSON.stringify({
          authors: paper.authors || '',
          title: paper.title || '',
          venue: paper.venue || '',
          publisher: paper.publisher || '',
          year: String(paper.year || ''),
          volume: String(paper.volume || ''),
          issue: String(paper.issue || ''),
          pages: String(paper.pages || ''),
          doi: paper.doi || '',
          url: paper.url || '',
          source_db: paper.source_db || 'manual',
          abstract_snippet: paper.abstract_snippet || '',
        }),
      });
      notify('Reference added & formatted!', 'success');
      await loadReport(true);
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleRefreshPdfPreview = async () => {
    if (!reportId) return;
    setSaving(true);
    try {
      await apiFetch(`/exports/reports/${reportId}/reindex`, { method: 'POST' });
      const url = await apiFetchBlobUrl(`/exports/reports/${reportId}/preview-pdf`);
      if (pdfBlobUrl) URL.revokeObjectURL(pdfBlobUrl);
      setPdfBlobUrl(url);
      setPreviewMode('pdf');
      await loadReport(true);
      notify('Index recalculated and live A4 PDF preview refreshed!', 'success');
    } catch (e: any) {
      notify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  if (loading || !report) {
    return <div className="py-16 text-center text-sm text-slate-500">Loading document workspace...</div>;
  }

  return (
    <div className="space-y-4">
      {/* Top Toolbar */}
      <div className="bg-white rounded-xl border border-slate-200 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="font-bold text-navy-900 truncate max-w-xl">{report.title}</div>
          <div className="text-xs text-slate-500">
            Template v{report.template_version?.version} · {report.page_count || '—'} pages · Version v{report.current_version_num}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowPreview((p) => !p)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Eye className="w-3.5 h-3.5" /> {showPreview ? 'Hide Preview' : 'Show A4 Preview'}
          </button>
          <button
            onClick={handleRefreshPdfPreview}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-navy-50 text-navy-800 hover:bg-navy-100 text-xs font-semibold"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${saving ? 'animate-spin' : ''}`} /> Recalculate Index &amp; PDF
          </button>
          <button
            onClick={() => nav(`/validate/${reportId}`)}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-600 text-white text-xs font-semibold"
          >
            <FileCheck2 className="w-3.5 h-3.5" /> Validate &amp; Download
          </button>
        </div>
      </div>

      {/* Main 3-Column Editor Workspace */}
      <div className={`grid gap-4 ${showPreview ? 'lg:grid-cols-12' : 'lg:grid-cols-9'}`}>
        {/* Left Navigation Tree */}
        <div className="lg:col-span-3 bg-white rounded-xl border border-slate-200 p-3 space-y-3 max-h-[78vh] overflow-y-auto">
          <div className="grid grid-cols-2 gap-1.5">
            <button onClick={() => setPane('front_matter')} className={`px-2 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1 ${pane === 'front_matter' ? 'bg-navy-800 text-white' : 'bg-slate-100 text-slate-700'}`}>
              <BookOpen className="w-3.5 h-3.5" /> Front Matter
            </button>
            <button onClick={() => setPane('diagrams')} className={`px-2 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1 ${pane === 'diagrams' ? 'bg-navy-800 text-white' : 'bg-slate-100 text-slate-700'}`}>
              <GitBranch className="w-3.5 h-3.5" /> Diagrams ({report.diagrams?.length || 0})
            </button>
            <button onClick={() => setPane('references')} className={`px-2 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1 ${pane === 'references' ? 'bg-navy-800 text-white' : 'bg-slate-100 text-slate-700'}`}>
              <BookMarked className="w-3.5 h-3.5" /> Refs ({report.references?.length || 0})
            </button>
            <button onClick={() => setPane('revisions')} className={`px-2 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1 ${pane === 'revisions' ? 'bg-navy-800 text-white' : 'bg-slate-100 text-slate-700'}`}>
              <History className="w-3.5 h-3.5" /> History ({revisions.length})
            </button>
          </div>

          <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Chapters &amp; Sections</span>
            <button onClick={() => setNewSubOpen((v) => !v)} className="text-[11px] font-semibold text-blue-700 hover:underline inline-flex items-center gap-0.5">
              <Plus className="w-3 h-3" /> Subsection
            </button>
          </div>

          {newSubOpen && (
            <form onSubmit={handleAddSubsection} className="p-2.5 bg-slate-50 rounded-lg border border-slate-200 space-y-2 text-xs">
              <div className="grid grid-cols-2 gap-1.5">
                <input type="number" min={1} max={5} value={newSub.chapter_number} onChange={(e) => setNewSub({ ...newSub, chapter_number: Number(e.target.value) })} placeholder="Ch#" className="rounded border px-2 py-1" />
                <input value={newSub.section_number} onChange={(e) => setNewSub({ ...newSub, section_number: e.target.value })} placeholder="3.2.5" className="rounded border px-2 py-1" />
              </div>
              <input value={newSub.section_title} onChange={(e) => setNewSub({ ...newSub, section_title: e.target.value })} placeholder="Subsection Title" className="w-full rounded border px-2 py-1" />
              <button type="submit" className="w-full py-1 rounded bg-navy-800 text-white font-semibold">Add Subsection</button>
            </form>
          )}

          <div className="space-y-3">
            {groupedChapters.map((ch) => (
              <div key={ch.chapter_number} className="space-y-1">
                <div className="flex items-center justify-between px-1">
                  <span className="text-xs font-bold text-navy-900">
                    Ch {ch.chapter_roman}: {ch.chapter_title}
                  </span>
                  <button
                    onClick={() => handleRegenerateChapter(ch.chapter_number)}
                    title="Regenerate this chapter only"
                    className="text-slate-400 hover:text-blue-600"
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                  </button>
                </div>
                {ch.sections.map((s: any) => (
                  <button
                    key={s.id}
                    onClick={() => selectSection(s)}
                    className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs flex items-center justify-between transition ${
                      pane === 'section' && activeSectionId === s.id
                        ? 'bg-blue-600 text-white font-semibold'
                        : 'text-slate-700 hover:bg-slate-100'
                    } ${s.level >= 3 ? 'pl-5 italic' : ''}`}
                  >
                    <span className="truncate">{s.section_number} {s.section_title}</span>
                    {s.rendered_page && <span className="text-[10px] opacity-75 ml-1 shrink-0">p.{s.rendered_page}</span>}
                  </button>
                ))}
              </div>
            ))}
          </div>

          <button onClick={() => setPane('appendices')} className={`w-full px-2.5 py-2 rounded-lg text-xs font-semibold text-left border ${pane === 'appendices' ? 'bg-navy-800 text-white border-navy-800' : 'border-slate-200 text-slate-700 hover:bg-slate-50'}`}>
            Appendices (I – IV)
          </button>
        </div>

        {/* Center Editor Surface */}
        <div className={`${showPreview ? 'lg:col-span-5' : 'lg:col-span-6'} bg-white rounded-xl border border-slate-200 p-5 space-y-4 max-h-[78vh] overflow-y-auto`}>
          {pane === 'section' && activeSection && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
                <div>
                  <div className="text-xs font-bold text-blue-700">
                    CHAPTER {activeSection.chapter_roman} – {activeSection.chapter_title}
                  </div>
                  <div className="text-sm font-bold text-navy-900">
                    Section {activeSection.section_number}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button onClick={handleUndo} disabled={!undoStack.length} className="p-1.5 rounded border border-slate-200 hover:bg-slate-50 disabled:opacity-40" title="Undo">
                    <Undo2 className="w-4 h-4" />
                  </button>
                  <button onClick={handleRedo} disabled={!redoStack.length} className="p-1.5 rounded border border-slate-200 hover:bg-slate-50 disabled:opacity-40" title="Redo">
                    <Redo2 className="w-4 h-4" />
                  </button>
                  <button
                    onClick={handleSaveSection}
                    disabled={saving}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-navy-800 hover:bg-navy-700 text-white text-xs font-semibold disabled:opacity-50"
                  >
                    <Save className="w-3.5 h-3.5" /> {saving ? 'Saving...' : 'Save Changes'}
                  </button>
                </div>
              </div>

              <div className="grid sm:grid-cols-3 gap-3 items-end">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Heading Title</label>
                  <input value={secTitle} onChange={(e) => setSecTitle(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
                </div>
                <label className="flex items-center gap-2 text-xs font-medium text-slate-700 pb-2 cursor-pointer">
                  <input type="checkbox" checked={secPageBreak} onChange={(e) => setSecPageBreak(e.target.checked)} className="rounded" />
                  Insert Page Break Before
                </label>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Section Content (Formal third-person academic paragraphs; separate paragraphs with blank lines; use [1], [2] for citations)
                </label>
                <textarea
                  rows={12}
                  value={secContent}
                  onChange={(e) => handleContentChange(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 p-3 text-sm font-serif leading-relaxed focus:border-blue-600 focus:outline-none"
                />
              </div>

              {/* Single-Section AI Regenerate */}
              <div className="p-3 rounded-xl bg-blue-50/60 border border-blue-200 flex flex-col sm:flex-row gap-2">
                <input
                  value={regenInstructions}
                  onChange={(e) => setRegenInstructions(e.target.value)}
                  placeholder="Optional refinement instructions (e.g., focus more on Random Forest complexity)..."
                  className="flex-1 rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs"
                />
                <button
                  onClick={handleRegenerateSection}
                  disabled={saving}
                  className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-700 hover:bg-blue-600 text-white text-xs font-semibold shrink-0"
                >
                  <Sparkles className="w-3.5 h-3.5" /> Regenerate Section
                </button>
              </div>

              {/* Section Tables Editor */}
              <div className="space-y-3 pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                    <Table2 className="w-4 h-4 text-blue-600" /> Section Tables ({secTables.length})
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setSecTables((p) => [
                        ...p,
                        {
                          number: `${activeSection.chapter_number}.${p.length + 1}`,
                          caption: `Table ${activeSection.chapter_number}.${p.length + 1}: Custom Data Table`,
                          headers: ['Parameter', 'Value', 'Remarks'],
                          rows: [['Metric 1', '—', 'Enter verified value']],
                        },
                      ])
                    }
                    className="text-xs font-semibold text-blue-700 hover:underline inline-flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Table
                  </button>
                </div>
                {secTables.map((tbl, ti) => (
                  <div key={ti} className="p-3 rounded-lg border border-slate-200 space-y-2 bg-slate-50/40">
                    <div className="flex items-center gap-2">
                      <input
                        value={tbl.caption || ''}
                        onChange={(e) => setSecTables((p) => p.map((x, i) => (i === ti ? { ...x, caption: e.target.value } : x)))}
                        className="flex-1 rounded border border-slate-300 px-2 py-1 text-xs font-semibold bg-white"
                      />
                      <button onClick={() => setSecTables((p) => p.filter((_, i) => i !== ti))} className="text-red-500 hover:text-red-700">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs border-collapse">
                        <thead>
                          <tr>
                            {(tbl.headers || []).map((h: string, hi: number) => (
                              <th key={hi} className="border border-slate-300 bg-slate-100 p-1">
                                <input
                                  value={h}
                                  onChange={(e) =>
                                    setSecTables((p) =>
                                      p.map((x, i) =>
                                        i === ti
                                          ? { ...x, headers: x.headers.map((hh: string, j: number) => (j === hi ? e.target.value : hh)) }
                                          : x,
                                      ),
                                    )
                                  }
                                  className="w-full bg-transparent font-bold outline-none"
                                />
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {(tbl.rows || []).map((r: string[], ri: number) => (
                            <tr key={ri}>
                              {r.map((cell: string, ci: number) => (
                                <td key={ci} className="border border-slate-300 p-1 bg-white">
                                  <input
                                    value={cell}
                                    onChange={(e) =>
                                      setSecTables((p) =>
                                        p.map((x, i) =>
                                          i === ti
                                            ? {
                                                ...x,
                                                rows: x.rows.map((rr: string[], rj: number) =>
                                                  rj === ri ? rr.map((cc: string, cj: number) => (cj === ci ? e.target.value : cc)) : rr,
                                                ),
                                              }
                                            : x,
                                        ),
                                      )
                                    }
                                    className="w-full bg-transparent outline-none"
                                  />
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setSecTables((p) =>
                          p.map((x, i) => (i === ti ? { ...x, rows: [...(x.rows || []), (x.headers || []).map(() => '')] } : x)),
                        )
                      }
                      className="text-[11px] font-semibold text-blue-700 hover:underline"
                    >
                      + Add Row
                    </button>
                  </div>
                ))}
              </div>

              {/* Section Equations Editor */}
              <div className="space-y-2 pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800">Mathematical Equations ({secEquations.length})</span>
                  <button
                    type="button"
                    onClick={() =>
                      setSecEquations((p) => [
                        ...p,
                        { number: `(${activeSection.chapter_number}.${p.length + 1})`, expression: 'y = f(x)', explanation: 'where x denotes input vector and y denotes predicted output.' },
                      ])
                    }
                    className="text-xs font-semibold text-blue-700 hover:underline inline-flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Equation
                  </button>
                </div>
                {secEquations.map((eq, ei) => (
                  <div key={ei} className="p-2.5 rounded-lg border border-slate-200 space-y-1.5 text-xs">
                    <div className="flex gap-2">
                      <input value={eq.expression} onChange={(e) => setSecEquations((p) => p.map((x, i) => (i === ei ? { ...x, expression: e.target.value } : x)))} className="flex-1 rounded border px-2 py-1 font-mono" />
                      <input value={eq.number} onChange={(e) => setSecEquations((p) => p.map((x, i) => (i === ei ? { ...x, number: e.target.value } : x)))} className="w-20 rounded border px-2 py-1 text-center" />
                      <button onClick={() => setSecEquations((p) => p.filter((_, i) => i !== ei))} className="text-red-500"><Trash2 className="w-3.5 h-3.5" /></button>
                    </div>
                    <input value={eq.explanation || ''} onChange={(e) => setSecEquations((p) => p.map((x, i) => (i === ei ? { ...x, explanation: e.target.value } : x)))} placeholder="Symbol definitions..." className="w-full rounded border px-2 py-1" />
                  </div>
                ))}
              </div>
            </>
          )}

          {pane === 'front_matter' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-navy-900">Front Matter (Abstract, Keywords, Acknowledgement, Lists)</h2>
                <button onClick={handleSaveFrontMatter} disabled={saving} className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-navy-800 text-white text-xs font-semibold">
                  <Save className="w-3.5 h-3.5" /> Save Front Matter
                </button>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Abstract</label>
                <textarea rows={5} value={fmAbstract} onChange={(e) => setFmAbstract(e.target.value)} className="w-full rounded-lg border border-slate-300 p-2.5 text-sm font-serif" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Keywords (comma-separated)</label>
                <input value={fmKeywords} onChange={(e) => setFmKeywords(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Acknowledgement Paragraphs (blank line between paragraphs)</label>
                <textarea rows={6} value={fmAck} onChange={(e) => setFmAck(e.target.value)} className="w-full rounded-lg border border-slate-300 p-2.5 text-sm font-serif" />
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800">List of Abbreviations ({fmAbbrs.length})</span>
                  <button type="button" onClick={() => setFmAbbrs((p) => [...p, { symbol: '', illustration: '' }])} className="text-xs text-blue-700 font-semibold">+ Add</button>
                </div>
                {fmAbbrs.map((ab, idx) => (
                  <div key={idx} className="flex gap-2">
                    <input value={ab.symbol} onChange={(e) => setFmAbbrs((p) => p.map((x, i) => (i === idx ? { ...x, symbol: e.target.value } : x)))} placeholder="CNN" className="w-28 rounded border px-2 py-1 text-xs" />
                    <input value={ab.illustration} onChange={(e) => setFmAbbrs((p) => p.map((x, i) => (i === idx ? { ...x, illustration: e.target.value } : x)))} placeholder="Convolutional Neural Network" className="flex-1 rounded border px-2 py-1 text-xs" />
                    <button onClick={() => setFmAbbrs((p) => p.filter((_, i) => i !== idx))} className="text-red-500"><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {pane === 'diagrams' && (
            <div className="space-y-5">
              <h2 className="text-base font-bold text-navy-900">Automatic Technical Diagram &amp; Figure Studio</h2>
              <form onSubmit={handleGenerateDiagram} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                <div className="text-xs font-bold text-navy-800">Generate Project-Specific Diagram</div>
                <div className="grid sm:grid-cols-3 gap-2">
                  <select value={diagForm.diagram_type} onChange={(e) => setDiagForm({ ...diagForm, diagram_type: e.target.value })} className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white">
                    <option value="architecture">System Architecture</option>
                    <option value="flowchart">Process Flowchart</option>
                    <option value="dfd">Data Flow Diagram (DFD)</option>
                    <option value="use_case">UML Use Case Diagram</option>
                    <option value="sequence">UML Sequence Diagram</option>
                    <option value="activity">UML Activity Diagram</option>
                    <option value="class">UML Class Diagram</option>
                    <option value="er">ER Diagram</option>
                    <option value="ml_workflow">ML Workflow Pipeline</option>
                  </select>
                  <input type="number" min={1} max={5} value={diagForm.chapter_number} onChange={(e) => setDiagForm({ ...diagForm, chapter_number: Number(e.target.value) })} placeholder="Chapter #" className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white" />
                  <input value={diagForm.section_number} onChange={(e) => setDiagForm({ ...diagForm, section_number: e.target.value })} placeholder="Section e.g. 3.2" className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white" />
                </div>
                <input required value={diagForm.title} onChange={(e) => setDiagForm({ ...diagForm, title: e.target.value })} placeholder="Figure Title (e.g., Proposed System Architecture)" className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white" />
                <button type="submit" disabled={saving} className="px-4 py-1.5 rounded-lg bg-navy-800 text-white text-xs font-semibold">
                  Generate High-Res Diagram
                </button>
              </form>

              <div className="p-4 rounded-xl border border-slate-200 space-y-2.5">
                <div className="text-xs font-bold text-navy-800 flex items-center gap-1.5">
                  <ImagePlus className="w-4 h-4 text-emerald-600" /> Upload Custom Diagram / Screenshot
                </div>
                <div className="grid sm:grid-cols-3 gap-2">
                  <input value={uploadFigTitle} onChange={(e) => setUploadFigTitle(e.target.value)} placeholder="Caption title" className="sm:col-span-2 rounded border px-2.5 py-1.5 text-xs" />
                  <input value={uploadFigSec} onChange={(e) => setUploadFigSec(e.target.value)} placeholder="Section (e.g. 4.3)" className="rounded border px-2.5 py-1.5 text-xs" />
                </div>
                <div className="flex items-center gap-3">
                  <input type="number" min={1} max={5} value={uploadFigChapter} onChange={(e) => setUploadFigChapter(Number(e.target.value))} className="w-24 rounded border px-2 py-1 text-xs" />
                  <label className="px-3 py-1.5 rounded-lg bg-emerald-700 text-white text-xs font-semibold cursor-pointer">
                    Upload PNG / JPG
                    <input type="file" accept=".png,.jpg,.jpeg,.webp" onChange={handleUploadFigure} className="hidden" />
                  </label>
                </div>
              </div>

              <div className="space-y-4">
                {(report.diagrams || []).map((d: any) => (
                  <div key={d.id} className="p-4 rounded-xl border border-slate-200 space-y-2">
                    <div className="flex items-center justify-between">
                      <div className="text-xs font-bold text-navy-900">{d.caption} <span className="text-slate-400">(Sec {d.section_number})</span></div>
                      <button
                        onClick={async () => {
                          await apiFetch(`/diagrams/${d.id}`, { method: 'DELETE' });
                          notify('Figure removed and renumbered', 'success');
                          loadReport(true);
                        }}
                        className="text-red-500 hover:text-red-700"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                    <MermaidDiagram code={d.mermaid_code} fallbackSvg={d.svg_content} />
                  </div>
                ))}
              </div>
            </div>
          )}

          {pane === 'references' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-bold text-navy-900">Verified Academic Research &amp; References ({report.references?.length || 0})</h2>
                <button
                  onClick={async () => {
                    setSaving(true);
                    try {
                      const r = await apiFetch(`/research/reports/${reportId}/references/verify-all`, { method: 'POST' });
                      notify(`Verified ${r.verified}/${r.total} references via Crossref/OpenAlex`, 'success');
                      await loadReport(true);
                    } finally {
                      setSaving(false);
                    }
                  }}
                  className="px-3 py-1.5 rounded-lg bg-emerald-700 text-white text-xs font-semibold"
                >
                  Verify All DOIs Online
                </button>
              </div>

              <form onSubmit={handleSearchLiterature} className="flex gap-2">
                <input
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search genuine IEEE / Springer / ACM / arXiv papers..."
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
                <button type="submit" disabled={searching} className="inline-flex items-center gap-1 px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
                  <Search className="w-3.5 h-3.5" /> {searching ? 'Searching...' : 'Search'}
                </button>
              </form>

              {searchResults.length > 0 && (
                <div className="space-y-2 p-3 rounded-xl bg-blue-50/50 border border-blue-200 max-h-60 overflow-y-auto">
                  <div className="text-xs font-bold text-blue-900">Verified Scholarly Matches (Click to Add)</div>
                  {searchResults.map((p, i) => (
                    <div key={i} className="p-2.5 bg-white rounded-lg border border-slate-200 flex items-start justify-between gap-2 text-xs">
                      <div>
                        <div className="font-semibold text-slate-900">{p.title}</div>
                        <div className="text-slate-500">{p.authors} · {p.venue} ({p.year}) {p.doi ? `· DOI: ${p.doi}` : ''}</div>
                      </div>
                      <button onClick={() => handleAddReference(p)} className="px-2.5 py-1 rounded bg-blue-600 text-white font-semibold shrink-0">
                        + Cite
                      </button>
                    </div>
                  ))}
                </div>
              )}

              <div className="p-3 rounded-xl border border-slate-200 space-y-2 text-xs">
                <div className="font-bold text-slate-800">Add Manual Reference (Auto-checked against Crossref)</div>
                <div className="grid sm:grid-cols-2 gap-2">
                  <input value={manualRef.authors} onChange={(e) => setManualRef({ ...manualRef, authors: e.target.value })} placeholder="Authors (e.g., A. Gavali, S. Kakarwal)" className="rounded border px-2 py-1.5" />
                  <input value={manualRef.title} onChange={(e) => setManualRef({ ...manualRef, title: e.target.value })} placeholder="Publication Title *" className="rounded border px-2 py-1.5" />
                  <input value={manualRef.venue} onChange={(e) => setManualRef({ ...manualRef, venue: e.target.value })} placeholder="Journal / Conference" className="rounded border px-2 py-1.5" />
                  <div className="grid grid-cols-2 gap-1.5">
                    <input value={manualRef.year} onChange={(e) => setManualRef({ ...manualRef, year: e.target.value })} placeholder="Year" className="rounded border px-2 py-1.5" />
                    <input value={manualRef.doi} onChange={(e) => setManualRef({ ...manualRef, doi: e.target.value })} placeholder="DOI (optional)" className="rounded border px-2 py-1.5" />
                  </div>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    if (!manualRef.title.trim()) return;
                    await handleAddReference(manualRef);
                    setManualRef({ authors: '', title: '', venue: '', year: '', volume: '', pages: '', doi: '' });
                  }}
                  className="px-3 py-1.5 rounded bg-navy-800 text-white font-semibold"
                >
                  Add Reference
                </button>
              </div>

              <div className="space-y-2">
                {(report.references || []).map((r: any) => (
                  <div key={r.id} className="p-3 rounded-lg border border-slate-200 flex items-start justify-between gap-2 text-xs">
                    <div className="space-y-1">
                      <div className="text-slate-900 font-serif">{r.formatted_ieee}</div>
                      <span className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold uppercase ${r.verification_status === 'verified' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>
                        {r.verification_status.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <button
                      onClick={async () => {
                        await apiFetch(`/research/reports/${reportId}/references/${r.id}`, { method: 'DELETE' });
                        loadReport(true);
                      }}
                      className="text-slate-400 hover:text-red-600"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {pane === 'appendices' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-navy-900">Optional Report Appendices</h2>
                <button onClick={handleSaveFrontMatter} disabled={saving} className="px-3.5 py-1.5 rounded-lg bg-navy-800 text-white text-xs font-semibold">
                  Save Appendices
                </button>
              </div>
              {appendices.map((ap, idx) => (
                <div key={idx} className="p-3.5 rounded-xl border border-slate-200 space-y-2">
                  <label className="flex items-center gap-2 text-xs font-bold text-navy-900">
                    <input
                      type="checkbox"
                      checked={Boolean(ap.enabled)}
                      onChange={(e) => setAppendices((p) => p.map((x, i) => (i === idx ? { ...x, enabled: e.target.checked } : x)))}
                    />
                    Appendix {ap.code}: {ap.title}
                  </label>
                  {ap.enabled && (
                    <textarea
                      rows={4}
                      value={ap.content || ''}
                      onChange={(e) => setAppendices((p) => p.map((x, i) => (i === idx ? { ...x, content: e.target.value } : x)))}
                      placeholder={`Enter content for Appendix ${ap.code} (${ap.title})...`}
                      className="w-full rounded border border-slate-300 p-2 text-xs font-mono"
                    />
                  )}
                </div>
              ))}
            </div>
          )}

          {pane === 'revisions' && (
            <div className="space-y-3">
              <h2 className="text-base font-bold text-navy-900">Version History &amp; Rollback</h2>
              {revisions.map((rv) => (
                <div key={rv.id} className="p-3 rounded-lg border border-slate-200 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-bold text-navy-900">Version v{rv.version_num} — {rv.summary}</div>
                    <div className="text-slate-500">{new Date(rv.created_at).toLocaleString()}</div>
                  </div>
                  <button
                    onClick={async () => {
                      await apiFetch(`/reports/${reportId}/revisions/${rv.id}/restore`, { method: 'POST' });
                      notify(`Restored version v${rv.version_num}`, 'success');
                      loadReport(false);
                    }}
                    className="px-2.5 py-1.5 rounded bg-slate-100 hover:bg-slate-200 font-semibold text-slate-800"
                  >
                    Restore
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Right Live A4 Page-Oriented Preview */}
        {showPreview && (
          <div className="lg:col-span-4 bg-slate-200/70 rounded-xl border border-slate-300 p-3 flex flex-col max-h-[78vh]">
            <div className="flex items-center justify-between mb-2">
              <div className="flex gap-1 bg-white rounded-lg p-0.5 border border-slate-200 text-xs">
                <button onClick={() => setPreviewMode('sheet')} className={`px-2.5 py-1 rounded font-semibold ${previewMode === 'sheet' ? 'bg-navy-800 text-white' : 'text-slate-600'}`}>
                  Live A4 Sheet
                </button>
                <button onClick={handleRefreshPdfPreview} className={`px-2.5 py-1 rounded font-semibold ${previewMode === 'pdf' ? 'bg-navy-800 text-white' : 'text-slate-600'}`}>
                  Rendered PDF
                </button>
              </div>
              <span className="text-[11px] font-semibold text-slate-600">A4 · Times New Roman</span>
            </div>

            {previewMode === 'pdf' && pdfBlobUrl ? (
              <iframe src={pdfBlobUrl} title="Live PDF Preview" className="w-full flex-1 rounded-lg border border-slate-300 bg-white min-h-[62vh]" />
            ) : (
              <div className="flex-1 overflow-y-auto pr-1">
                <div className="a4-preview-sheet rounded p-8 min-h-[66vh] text-black">
                  {activeSection ? (
                    <>
                      <h1>CHAPTER {activeSection.chapter_roman} – {activeSection.chapter_title}</h1>
                      {activeSection.level >= 3 ? (
                        <h3>{activeSection.section_number} {secTitle}</h3>
                      ) : (
                        <h2>{activeSection.section_number} {secTitle}</h2>
                      )}
                      {secContent.split(/\n\s*\n/).filter(Boolean).map((para, i) => (
                        <p key={i}>{para}</p>
                      ))}
                      {secEquations.map((eq, i) => (
                        <div key={i} className="my-3 flex items-center justify-between text-sm">
                          <span className="flex-1 text-center italic">{eq.expression}</span>
                          <span>{eq.number}</span>
                        </div>
                      ))}
                      {secTables.map((t, i) => (
                        <div key={i} className="my-4">
                          <div className="text-center font-bold text-xs mb-1">{t.caption}</div>
                          <table className="w-full border-collapse text-[10px]">
                            <thead>
                              <tr>
                                {(t.headers || []).map((h: string, hi: number) => (
                                  <th key={hi} className="border border-black bg-slate-100 p-1 text-left">{h}</th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {(t.rows || []).map((r: string[], ri: number) => (
                                <tr key={ri}>
                                  {r.map((c: string, ci: number) => (
                                    <td key={ci} className="border border-black p-1">{c}</td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ))}
                      {(report.diagrams || [])
                        .filter((d: any) => d.section_number === activeSection.section_number)
                        .map((d: any) => (
                          <div key={d.id} className="my-4 text-center">
                            {d.svg_content && (
                              <div className="border border-slate-200 p-2 [&>svg]:max-w-full [&>svg]:h-auto" dangerouslySetInnerHTML={{ __html: d.svg_content }} />
                            )}
                            <div className="text-xs mt-1">{d.caption}</div>
                          </div>
                        ))}
                    </>
                  ) : (
                    <p className="no-indent text-slate-500">Select a chapter section on the left to inspect its live A4 formatting.</p>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
