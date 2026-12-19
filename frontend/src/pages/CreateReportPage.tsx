import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Cpu,
  FileUp,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react';
import { apiFetch, apiUploadWithProgress } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

interface StudentRow {
  salutation: string;
  full_name: string;
  prn_number: string;
  roll_number: string;
  department: string;
  academic_year: string;
}

const STEP_LABELS = [
  '1. Project Details',
  '2. Student Info',
  '3. Faculty & College',
  '4. Supporting Files',
  '5. AI Understanding',
  '6. Generate Report',
];

export default function CreateReportPage() {
  const { user } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();

  const [step, setStep] = useState(1);
  const [reportId, setReportId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Step 1: Project Info
  const [title, setTitle] = useState('');
  const [shortDescription, setShortDescription] = useState('');
  const [domain, setDomain] = useState('Artificial Intelligence and Data Science');
  const [problemStatement, setProblemStatement] = useState('');
  const [objectivesText, setObjectivesText] = useState('');
  const [proposedSolution, setProposedSolution] = useState('');
  const [reportType, setReportType] = useState('btech_mini_project');
  const [academicYear, setAcademicYear] = useState('2026 – 2027');
  const [referenceStyle, setReferenceStyle] = useState('IEEE');

  // Step 2: Students
  const [students, setStudents] = useState<StudentRow[]>([
    {
      salutation: 'Mr.',
      full_name: user?.full_name || '',
      prn_number: user?.prn_number || '',
      roll_number: user?.roll_number || '',
      department: user?.department || 'Department of Artificial Intelligence and Data Science',
      academic_year: user?.academic_year || '2026 – 2027',
    },
  ]);

  // Step 3: Faculty & College Defaults (from DB!)
  const [faculty, setFaculty] = useState({
    guide_name: '',
    coordinator_name: 'Dr. V. S. Karwande',
    hod_name: 'Dr. S. R. Zanwar',
    principal_name: 'Dr. G. B. Dongre',
    college_name: 'CSMSS Chh. Shahu College of Engineering, Kanchanwadi, Chhatrapati Sambhajinagar',
    college_short_name: "CSMSS's Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar",
    university_name: 'Dr. Babasaheb Ambedkar Technological University, Lonere',
    department_name: 'Department of Artificial Intelligence and Data Science',
    place: 'Chhatrapati Sambhajinagar',
  });
  const [availableYears, setAvailableYears] = useState<string[]>(['2025 – 2026', '2026 – 2027']);

  // Step 4: Supporting Files
  const [fileCategory, setFileCategory] = useState('source_code');
  const [uploadedFiles, setUploadedFiles] = useState<any[]>([]);
  const [uploadPct, setUploadPct] = useState(0);

  // Step 5: Structured Project Understanding
  const [understanding, setUnderstanding] = useState<any>(null);

  // Step 6: Report Quality, Length & Appendix Controls (Section 16)
  const [genOptions, setGenOptions] = useState({
    report_length: 'detailed',
    min_pages: 40,
    target_pages: 50,
    technical_detail: 'detailed',
    enable_diagrams: true,
    enable_research: true,
    verify_citations: true,
    include_source_code_appendix: true,
    selected_source_files: [] as string[],
    include_separate_title_page: true,
  });
  const [discoveredSourceFiles, setDiscoveredSourceFiles] = useState<any[]>([]);

  // Step 6: Background Generation Job
  const [jobState, setJobState] = useState<{ id?: string; status?: string; progress_pct: number; current_step: string; error?: string }>({
    progress_pct: 0,
    current_step: 'Ready to generate complete college-format report',
  });

  useEffect(() => {
    apiFetch('/templates/institution-defaults')
      .then((res) => {
        const inst = res.institution || {};
        setFaculty((prev) => ({
          ...prev,
          coordinator_name: inst.default_coordinator_name || prev.coordinator_name,
          hod_name: inst.default_hod_name || prev.hod_name,
          principal_name: inst.default_principal_name || prev.principal_name,
          college_name: inst.college_name || prev.college_name,
          college_short_name: inst.college_short_name || prev.college_short_name,
          university_name: inst.university_name || prev.university_name,
          department_name: inst.department_name || prev.department_name,
          place: inst.default_place || prev.place,
        }));
        if (res.academic_years?.available_years?.length) {
          setAvailableYears(res.academic_years.available_years);
          setAcademicYear(res.academic_years.active_year || '2026 – 2027');
        }
      })
      .catch(() => {});
  }, []);

  const persistDraftReport = async (): Promise<string> => {
    const objs = objectivesText
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    const validStudents = students.filter((s) => s.full_name.trim());

    if (!reportId) {
      const created = await apiFetch('/reports', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          short_description: shortDescription.trim(),
          domain,
          problem_statement: problemStatement,
          objectives_json: objs,
          proposed_solution: proposedSolution,
          report_type: reportType,
          academic_year: academicYear,
          reference_style: referenceStyle,
          students: validStudents.map((s, idx) => ({ ...s, order_index: idx })),
          faculty_info: faculty,
          generation_options: genOptions,
        }),
      });
      setReportId(created.id);
      return created.id;
    } else {
      await apiFetch(`/reports/${reportId}`, {
        method: 'PUT',
        body: JSON.stringify({
          title: title.trim(),
          short_description: shortDescription.trim(),
          domain,
          problem_statement: problemStatement,
          objectives_json: objs,
          proposed_solution: proposedSolution,
          report_type: reportType,
          academic_year: academicYear,
          reference_style: referenceStyle,
          students: validStudents.map((s, idx) => ({ ...s, order_index: idx })),
          faculty_info_json: faculty,
          generation_options_json: genOptions,
        }),
      });
      return reportId;
    }
  };

  const handleNext = async () => {
    if (step === 1 && title.trim().length < 3) {
      notify('Please enter your Project Title to continue.', 'error');
      return;
    }
    setBusy(true);
    try {
      if (step === 3) {
        await persistDraftReport();
        setStep(4);
      } else if (step === 4) {
        const rid = await persistDraftReport();
        const res = await apiFetch(`/reports/${rid}/understanding`, { method: 'POST' });
        setUnderstanding(res.understanding_json);
        setStep(5);
      } else if (step === 5) {
        const rid = await persistDraftReport();
        await apiFetch(`/reports/${rid}/understanding`, {
          method: 'PUT',
          body: JSON.stringify({ understanding_json: understanding, confirmed: true }),
        });
        try {
          const sf = await apiFetch(`/reports/${rid}/source-files`);
          setDiscoveredSourceFiles(sf.files || []);
        } catch {
          setDiscoveredSourceFiles([]);
        }
        notify('Project understanding confirmed!', 'success');
        setStep(6);
      } else {
        setStep((s) => Math.min(6, s + 1));
      }
    } catch (e: any) {
      notify(e.message || 'Action failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleUploadSupporting = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setUploadPct(0);
    try {
      const rid = await persistDraftReport();
      const fd = new FormData();
      fd.append('category', fileCategory);
      fd.append('file', file);
      const uploaded = await apiUploadWithProgress(`/reports/${rid}/files`, fd, setUploadPct);
      setUploadedFiles((prev) => [...prev, uploaded]);
      notify(`Inspected & attached ${uploaded.original_filename}`, 'success');
    } catch (err: any) {
      notify(err.message || 'Upload failed', 'error');
    } finally {
      setBusy(false);
      setUploadPct(0);
      e.target.value = '';
    }
  };

  const handleRemoveFile = async (fid: string) => {
    if (!reportId) return;
    await apiFetch(`/reports/${reportId}/files/${fid}`, { method: 'DELETE' });
    setUploadedFiles((p) => p.filter((x) => x.id !== fid));
  };

  const handleGenerateComplete = async () => {
    if (!reportId) return;
    setBusy(true);
    setJobState({ status: 'queued', progress_pct: 5, current_step: 'Saving report quality settings & launching 12-stage pipeline...' });
    try {
      await apiFetch(`/reports/${reportId}`, {
        method: 'PUT',
        body: JSON.stringify({
          reference_style: referenceStyle,
          generation_options_json: genOptions,
        }),
      });
      const res = await apiFetch(`/reports/${reportId}/generate`, { method: 'POST' });
      const jid = res.job_id;
      const poll = async () => {
        const st = await apiFetch(`/jobs/${jid}`);
        setJobState({
          id: jid,
          status: st.status,
          progress_pct: st.progress_pct,
          current_step: st.current_step,
          error: st.error_message,
        });
        if (st.status === 'completed') {
          setBusy(false);
          notify('Complete report generated! Opening Document Editor...', 'success');
          nav(`/editor/${reportId}`);
        } else if (st.status === 'failed') {
          setBusy(false);
          notify(st.error_message || 'Generation failed', 'error');
        } else {
          setTimeout(poll, 1100);
        }
      };
      setTimeout(poll, 800);
    } catch (e: any) {
      setBusy(false);
      notify(e.message || 'Generation failed', 'error');
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <span className="text-xs font-bold uppercase tracking-wider text-blue-700">Mode A · AI Report Creation</span>
        <h1 className="text-2xl font-bold text-navy-900 mt-1">Create Complete Academic Project Report</h1>
        <p className="text-sm text-slate-600 mt-0.5">
          Follow the guided workflow to generate a complete college-compliant report with front pages, 5 chapters, diagrams, tables, and genuine verified citations.
        </p>
      </div>

      {/* Step Indicator */}
      <div className="grid grid-cols-2 sm:grid-cols-6 gap-2">
        {STEP_LABELS.map((label, idx) => {
          const num = idx + 1;
          const active = num === step;
          const done = num < step;
          return (
            <button
              key={label}
              type="button"
              disabled={num > step && !reportId}
              onClick={() => num <= step && setStep(num)}
              className={`px-2.5 py-2 rounded-lg text-xs font-semibold text-left border transition ${
                active
                  ? 'bg-navy-800 text-white border-navy-800'
                  : done
                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                  : 'bg-white text-slate-400 border-slate-200'
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>

      {/* Step Card */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 space-y-5">
        {step === 1 && (
          <>
            <h2 className="text-lg font-bold text-navy-900">Step 1: Basic Project Information</h2>
            <p className="text-xs text-slate-500">
              Only the Project Title and Short Description are needed to begin — fill additional fields for richer technical accuracy.
            </p>
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Project Title *</label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., AI-Powered Smart Road Deterioration and Maintenance Risk Forecasting System"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Short Project Description *</label>
                <textarea
                  rows={3}
                  value={shortDescription}
                  onChange={(e) => setShortDescription(e.target.value)}
                  placeholder="Briefly describe what your project builds, how it works, and who benefits from it..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid sm:grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Project Domain</label>
                  <input value={domain} onChange={(e) => setDomain(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Project Type / Profile</label>
                  <select value={reportType} onChange={(e) => setReportType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white">
                    <option value="btech_mini_project">B.Tech Seminar &amp; Mini-Project (30–50 pp.)</option>
                    <option value="btech_major_project">B.Tech Final Year Project (50–70 pp.)</option>
                    <option value="mtech_project">M.Tech Project Report (65–95 pp.)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Academic Year</label>
                  <select value={academicYear} onChange={(e) => setAcademicYear(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white">
                    {availableYears.map((y) => (
                      <option key={y} value={y}>{y}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Problem Being Solved</label>
                <textarea rows={2} value={problemStatement} onChange={(e) => setProblemStatement(e.target.value)} placeholder="Describe limitations of current approaches..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Main Objectives (one per line)</label>
                <textarea rows={3} value={objectivesText} onChange={(e) => setObjectivesText(e.target.value)} placeholder={"Design an automated data ingestion pipeline\nTrain and benchmark predictive ML models\nEvaluate precision, recall, and F1 against baselines"} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div className="grid sm:grid-cols-3 gap-4">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Proposed Solution</label>
                  <input value={proposedSolution} onChange={(e) => setProposedSolution(e.target.value)} placeholder="Core architecture, algorithms, and workflow..." className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Reference Style</label>
                  <select value={referenceStyle} onChange={(e) => setReferenceStyle(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white">
                    <option value="IEEE">IEEE Numbered + DOI (Default)</option>
                    <option value="CSMSS_CUSTOM">Department Custom Numbered</option>
                    <option value="APA">APA 7th Edition</option>
                  </select>
                </div>
              </div>
            </div>
          </>
        )}

        {step === 2 && (
          <>
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-navy-900 flex items-center gap-2">
                  <Users className="w-5 h-5 text-blue-600" />
                  Step 2: Student &amp; Group Member Information
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Supports individual and group projects (college guideline recommends 2–3 members for Mini-Projects).
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  setStudents((prev) => [
                    ...prev,
                    { salutation: 'Mr.', full_name: '', prn_number: '', roll_number: '', department: faculty.department_name, academic_year: academicYear },
                  ])
                }
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100 text-xs font-semibold"
              >
                <Plus className="w-4 h-4" />
                Add Group Member
              </button>
            </div>

            <div className="space-y-4">
              {students.map((st, idx) => (
                <div key={idx} className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-navy-800">Member #{idx + 1}</span>
                    {students.length > 1 && (
                      <button
                        type="button"
                        onClick={() => setStudents((prev) => prev.filter((_, i) => i !== idx))}
                        className="text-xs text-red-600 hover:text-red-800 inline-flex items-center gap-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Remove
                      </button>
                    )}
                  </div>
                  <div className="grid sm:grid-cols-4 gap-3">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-600 mb-1">Salutation</label>
                      <select
                        value={st.salutation}
                        onChange={(e) => setStudents((p) => p.map((x, i) => (i === idx ? { ...x, salutation: e.target.value } : x)))}
                        className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm bg-white"
                      >
                        <option value="Mr.">Mr.</option>
                        <option value="Ms.">Ms.</option>
                      </select>
                    </div>
                    <div className="sm:col-span-3">
                      <label className="block text-[11px] font-semibold text-slate-600 mb-1">Student Full Name *</label>
                      <input
                        value={st.full_name}
                        onChange={(e) => setStudents((p) => p.map((x, i) => (i === idx ? { ...x, full_name: e.target.value } : x)))}
                        placeholder="Full Name as on University Record"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-[11px] font-semibold text-slate-600 mb-1">PRN Number *</label>
                      <input
                        value={st.prn_number}
                        onChange={(e) => setStudents((p) => p.map((x, i) => (i === idx ? { ...x, prn_number: e.target.value } : x)))}
                        placeholder="e.g., 2321331245011"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-[11px] font-semibold text-slate-600 mb-1">Roll Number</label>
                      <input
                        value={st.roll_number}
                        onChange={(e) => setStudents((p) => p.map((x, i) => (i === idx ? { ...x, roll_number: e.target.value } : x)))}
                        placeholder="e.g., AI3301"
                        className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {step === 3 && (
          <>
            <h2 className="text-lg font-bold text-navy-900">Step 3: Faculty &amp; Institutional Information</h2>
            <p className="text-xs text-slate-500">
              Approved institutional defaults are pre-populated automatically. Enter your Project Guide name below.
            </p>
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Project Guide Name *</label>
                <input
                  value={faculty.guide_name}
                  onChange={(e) => setFaculty({ ...faculty, guide_name: e.target.value })}
                  placeholder="e.g., Prof. A. B. Deshmukh"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Project Coordinator</label>
                <input value={faculty.coordinator_name} onChange={(e) => setFaculty({ ...faculty, coordinator_name: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Head of Department (HOD)</label>
                <input value={faculty.hod_name} onChange={(e) => setFaculty({ ...faculty, hod_name: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Principal</label>
                <input value={faculty.principal_name} onChange={(e) => setFaculty({ ...faculty, principal_name: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">Department Name</label>
                <input value={faculty.department_name} onChange={(e) => setFaculty({ ...faculty, department_name: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">College Name</label>
                <input value={faculty.college_name} onChange={(e) => setFaculty({ ...faculty, college_name: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">University Name</label>
                <input value={faculty.university_name} onChange={(e) => setFaculty({ ...faculty, university_name: e.target.value })} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              </div>
            </div>
          </>
        )}

        {step === 4 && (
          <>
            <h2 className="text-lg font-bold text-navy-900 flex items-center gap-2">
              <FileUp className="w-5 h-5 text-blue-600" />
              Step 4: Supporting Project Files (Optional, Recommended)
            </h2>
            <p className="text-xs text-slate-500">
              Upload source code ZIP, PPT, documentation, research papers, CSV datasets, screenshots, or diagrams. The system automatically extracts your languages, frameworks, modules, and dataset columns.
            </p>
            <div className="flex flex-col sm:flex-row gap-3 items-end">
              <div className="flex-1">
                <label className="block text-xs font-semibold text-slate-700 mb-1">File Category</label>
                <select value={fileCategory} onChange={(e) => setFileCategory(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white">
                  <option value="source_code">Source Code (ZIP / PY / JS / JAVA)</option>
                  <option value="ppt">Presentation (PPTX / PDF)</option>
                  <option value="dataset">Dataset Sample (CSV / JSON / XLSX)</option>
                  <option value="documentation">Project Documentation (DOCX / PDF / MD)</option>
                  <option value="research_paper">Reference Research Paper (PDF)</option>
                  <option value="screenshot">Application Screenshot (PNG / JPG)</option>
                  <option value="diagram">Existing Diagram (PNG / JPG / SVG)</option>
                </select>
              </div>
              <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-navy-800 hover:bg-navy-700 text-white text-sm font-semibold cursor-pointer">
                <FileUp className="w-4 h-4" />
                Choose &amp; Upload File
                <input type="file" onChange={handleUploadSupporting} className="hidden" />
              </label>
            </div>
            {uploadPct > 0 && (
              <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                <div className="bg-blue-600 h-full transition-all" style={{ width: `${uploadPct}%` }} />
              </div>
            )}

            <div className="space-y-2.5">
              {uploadedFiles.length === 0 ? (
                <div className="p-6 text-center rounded-xl border border-dashed border-slate-300 text-xs text-slate-500">
                  No supporting files attached yet. You may upload files above or continue directly to Step 5.
                </div>
              ) : (
                uploadedFiles.map((f) => (
                  <div key={f.id} className="p-3.5 rounded-xl border border-slate-200 flex items-start justify-between gap-3">
                    <div className="text-xs space-y-1">
                      <div className="font-semibold text-navy-900">{f.original_filename} <span className="text-slate-400">({f.category})</span></div>
                      {f.extracted_summary_json?.languages?.length > 0 && (
                        <div className="text-slate-600">Languages: {f.extracted_summary_json.languages.join(', ')}</div>
                      )}
                      {f.extracted_summary_json?.libraries?.length > 0 && (
                        <div className="text-slate-600">Libraries: {f.extracted_summary_json.libraries.slice(0, 10).join(', ')}</div>
                      )}
                      {f.extracted_summary_json?.dataset_info && (
                        <div className="text-emerald-700">
                          Dataset detected: {f.extracted_summary_json.dataset_info.approx_rows} rows × {f.extracted_summary_json.dataset_info.column_count} columns
                        </div>
                      )}
                    </div>
                    <button onClick={() => handleRemoveFile(f.id)} className="text-slate-400 hover:text-red-600">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </>
        )}

        {step === 5 && understanding && (
          <>
            <h2 className="text-lg font-bold text-navy-900 flex items-center gap-2">
              <Cpu className="w-5 h-5 text-blue-600" />
              Step 5: Confirm Structured Project Understanding
            </h2>
            <p className="text-xs text-slate-500">
              Review and refine how the AI understood your project before generating all five chapters.
            </p>

            {understanding.missing_details_questions?.length > 0 && (
              <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
                <div className="font-bold">Items flagged for your confirmation:</div>
                {understanding.missing_details_questions.map((q: string, i: number) => (
                  <div key={i}>• {q}</div>
                ))}
              </div>
            )}

            <div className="space-y-4 text-sm">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Project Overview</label>
                <textarea
                  rows={2}
                  value={understanding.project_overview || ''}
                  onChange={(e) => setUnderstanding({ ...understanding, project_overview: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Problem Statement</label>
                <textarea
                  rows={2}
                  value={understanding.problem_statement || ''}
                  onChange={(e) => setUnderstanding({ ...understanding, problem_statement: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Proposed System</label>
                <textarea
                  rows={2}
                  value={understanding.proposed_system || ''}
                  onChange={(e) => setUnderstanding({ ...understanding, proposed_system: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Technologies (comma separated)</label>
                  <input
                    value={(understanding.technologies || []).join(', ')}
                    onChange={(e) => setUnderstanding({ ...understanding, technologies: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Dataset Name &amp; Size</label>
                  <input
                    value={`${understanding.dataset_info?.name || ''} — ${understanding.dataset_info?.size || ''}`}
                    onChange={(e) => {
                      const [nm, sz] = e.target.value.split('—');
                      setUnderstanding({
                        ...understanding,
                        dataset_info: { ...(understanding.dataset_info || {}), name: (nm || '').trim(), size: (sz || '').trim() },
                      });
                    }}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Objectives (one per line)</label>
                <textarea
                  rows={4}
                  value={(understanding.objectives || []).join('\n')}
                  onChange={(e) => setUnderstanding({ ...understanding, objectives: e.target.value.split('\n').filter(Boolean) })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600">
                <span className="font-semibold text-slate-800">Implementation Status:</span> {understanding.actual_implementation_status}
              </div>
            </div>
          </>
        )}

        {step === 6 && (
          <div className="space-y-6">
            <div className="text-center space-y-2">
              <div className="w-14 h-14 rounded-2xl bg-navy-50 text-navy-800 flex items-center justify-center mx-auto">
                {busy ? <Loader2 className="w-7 h-7 animate-spin" /> : <Sparkles className="w-7 h-7" />}
              </div>
              <h2 className="text-xl font-bold text-navy-900">Configure Report Quality &amp; Launch 12-Stage Generation</h2>
              <p className="text-xs text-slate-600 max-w-2xl mx-auto">
                Customize target length, minimum page validation threshold, technical depth, diagrams, verified academic research, and Appendix I source code before generating your college-compliant report.
              </p>
            </div>

            {/* Section 16 Controls Grid */}
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Report Length Profile</label>
                <select
                  value={genOptions.report_length}
                  onChange={(e) => {
                    const v = e.target.value;
                    const presets: Record<string, { min_pages: number; target_pages: number }> = {
                      standard: { min_pages: 15, target_pages: 25 },
                      detailed: { min_pages: 40, target_pages: 50 },
                      extended: { min_pages: 55, target_pages: 65 },
                      custom: { min_pages: genOptions.min_pages, target_pages: genOptions.target_pages },
                    };
                    setGenOptions({ ...genOptions, report_length: v, ...presets[v] });
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  <option value="standard">Standard (15–25 pages)</option>
                  <option value="detailed">Detailed B.Tech Profile (40–55 pages)</option>
                  <option value="extended">Extended Research Profile (55–70 pages)</option>
                  <option value="custom">Custom Page Target</option>
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Minimum Page Count (Mandatory Validation)</label>
                <input
                  type="number"
                  min={10}
                  max={150}
                  value={genOptions.min_pages}
                  onChange={(e) => {
                    const mp = Math.max(10, Number(e.target.value) || 40);
                    setGenOptions({ ...genOptions, min_pages: mp, target_pages: Math.max(mp + 5, genOptions.target_pages) });
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Target Page Count</label>
                <input
                  type="number"
                  min={15}
                  max={180}
                  value={genOptions.target_pages}
                  onChange={(e) => setGenOptions({ ...genOptions, target_pages: Math.max(genOptions.min_pages, Number(e.target.value) || 50) })}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Technical Detail Level</label>
                <select
                  value={genOptions.technical_detail}
                  onChange={(e) => setGenOptions({ ...genOptions, technical_detail: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  <option value="basic">Basic Academic Overview</option>
                  <option value="intermediate">Intermediate Engineering Depth</option>
                  <option value="detailed">Detailed (Algorithms, Equations, Proofs &amp; Benchmarks)</option>
                </select>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Reference &amp; Citation Style</label>
                <select
                  value={referenceStyle}
                  onChange={(e) => setReferenceStyle(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium"
                >
                  <option value="IEEE">IEEE Numbered Style (Recommended)</option>
                  <option value="APA">APA 7th Edition</option>
                  <option value="CSMSS_CUSTOM">CSMSS Custom Format</option>
                </select>
              </div>

              <div className="flex flex-col justify-center gap-1.5 pt-1">
                <label className="inline-flex items-center gap-2 font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={genOptions.include_separate_title_page}
                    onChange={(e) => setGenOptions({ ...genOptions, include_separate_title_page: e.target.checked })}
                    className="rounded border-slate-300"
                  />
                  Include Separate Cover &amp; Title Page
                </label>
                <label className="inline-flex items-center gap-2 font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={genOptions.enable_diagrams}
                    onChange={(e) => setGenOptions({ ...genOptions, enable_diagrams: e.target.checked })}
                    className="rounded border-slate-300"
                  />
                  Generate Project Architecture &amp; Workflow Diagrams
                </label>
              </div>

              <div className="sm:col-span-2 lg:col-span-3 flex flex-wrap gap-5 pt-2 border-t border-slate-200">
                <label className="inline-flex items-center gap-2 font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={genOptions.enable_research}
                    onChange={(e) => setGenOptions({ ...genOptions, enable_research: e.target.checked })}
                    className="rounded border-slate-300"
                  />
                  Enable Academic Literature Research (OpenAlex &amp; Crossref)
                </label>
                <label className="inline-flex items-center gap-2 font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={genOptions.verify_citations}
                    onChange={(e) => setGenOptions({ ...genOptions, verify_citations: e.target.checked })}
                    className="rounded border-slate-300"
                  />
                  Verify DOIs &amp; In-Text Citations
                </label>
                <label className="inline-flex items-center gap-2 font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={genOptions.include_source_code_appendix}
                    onChange={(e) => setGenOptions({ ...genOptions, include_source_code_appendix: e.target.checked })}
                    className="rounded border-slate-300"
                  />
                  Include Appendix I – Important Source Code (Secrets Redacted)
                </label>
              </div>
            </div>

            {/* Source Code File Selector (when files were uploaded in Step 4) */}
            {genOptions.include_source_code_appendix && discoveredSourceFiles.length > 0 && (
              <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-navy-900">
                    Select Source Code Files for Appendix I ({genOptions.selected_source_files.length || 'All top'} of {discoveredSourceFiles.length} detected)
                  </span>
                  <button
                    type="button"
                    onClick={() => setGenOptions({ ...genOptions, selected_source_files: [] })}
                    className="text-[11px] font-semibold text-blue-700 hover:underline"
                  >
                    Auto-select Important Modules
                  </button>
                </div>
                <div className="grid sm:grid-cols-2 gap-1.5 max-h-40 overflow-y-auto text-xs">
                  {discoveredSourceFiles.map((sf) => {
                    const checked = genOptions.selected_source_files.includes(sf.path);
                    return (
                      <label key={sf.path} className="flex items-center gap-2 p-1.5 rounded border border-slate-100 hover:bg-slate-50 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            const next = e.target.checked
                              ? [...genOptions.selected_source_files, sf.path]
                              : genOptions.selected_source_files.filter((x) => x !== sf.path);
                            setGenOptions({ ...genOptions, selected_source_files: next });
                          }}
                        />
                        <span className="font-mono text-[11px] truncate">{sf.path}</span>
                        <span className="ml-auto text-[10px] text-slate-400 shrink-0">{sf.lines} L</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="max-w-lg mx-auto space-y-2 text-center">
              <div className="h-3 bg-slate-100 rounded-full overflow-hidden">
                <div className="h-full bg-blue-600 transition-all duration-300" style={{ width: `${jobState.progress_pct}%` }} />
              </div>
              <div className="text-xs font-medium text-slate-600">
                {jobState.current_step} ({jobState.progress_pct}%)
              </div>
              {jobState.error && <div className="text-xs text-red-600">{jobState.error}</div>}
              <button
                type="button"
                disabled={busy}
                onClick={handleGenerateComplete}
                className="mt-2 inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-navy-800 hover:bg-navy-700 text-white font-semibold text-sm disabled:opacity-50"
              >
                <CheckCircle2 className="w-4 h-4" />
                {busy ? 'Generating Complete Report...' : 'Generate Complete Report Now'}
              </button>
            </div>
          </div>
        )}

        {/* Footer Nav */}
        <div className="pt-5 border-t border-slate-100 flex items-center justify-between">
          <button
            type="button"
            disabled={step === 1 || busy}
            onClick={() => setStep((s) => Math.max(1, s - 1))}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
          >
            <ArrowLeft className="w-4 h-4" /> Back
          </button>
          {step < 6 && (
            <button
              type="button"
              disabled={busy}
              onClick={handleNext}
              className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-lg bg-navy-800 hover:bg-navy-700 text-white text-sm font-semibold disabled:opacity-50"
            >
              {busy ? 'Processing...' : step === 4 ? 'Analyze & Preview Understanding' : step === 5 ? 'Confirm Understanding' : 'Continue'}
              <ArrowRight className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
