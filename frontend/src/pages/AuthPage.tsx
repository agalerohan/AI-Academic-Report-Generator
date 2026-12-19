import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BookOpenCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export default function AuthPage() {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [prn, setPrn] = useState('');
  const [roll, setRoll] = useState('');
  const [department, setDepartment] = useState('Department of Artificial Intelligence and Data Science');
  const [academicYear, setAcademicYear] = useState('2026 – 2027');
  const [busy, setBusy] = useState(false);

  const { login, register } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === 'login') {
        await login(email, password);
        notify('Signed in successfully', 'success');
      } else {
        await register({
          email,
          password,
          full_name: fullName,
          prn_number: prn,
          roll_number: roll,
          department,
          academic_year: academicYear,
        });
        notify('Student account created successfully', 'success');
      }
      nav('/');
    } catch (err: any) {
      notify(err.message || 'Authentication failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        {/* Project Name & College Name Header */}
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-xl bg-navy-800 text-white flex items-center justify-center mx-auto shadow-sm">
            <BookOpenCheck className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-bold text-navy-900 tracking-tight">
            AI Academic Report Generator
          </h1>
          <p className="text-sm font-medium text-slate-600">
            CSMSS Chh. Shahu College of Engineering, Chhatrapati Sambhajinagar
          </p>
        </div>

        {/* Simple Login / Register Card */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-7">
          <div className="flex rounded-lg bg-slate-100 p-1 mb-6">
            <button
              type="button"
              onClick={() => setMode('login')}
              className={`flex-1 py-2 text-sm font-semibold rounded-md transition ${
                mode === 'login' ? 'bg-white text-navy-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode('register')}
              className={`flex-1 py-2 text-sm font-semibold rounded-md transition ${
                mode === 'register' ? 'bg-white text-navy-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Student Register
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g., Rohan Kulkarni"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address *</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@csmss.edu.in"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Password *</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
              />
            </div>

            {mode === 'register' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">PRN Number</label>
                    <input
                      value={prn}
                      onChange={(e) => setPrn(e.target.value)}
                      placeholder="e.g., 2321331245011"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Roll Number</label>
                    <input
                      value={roll}
                      onChange={(e) => setRoll(e.target.value)}
                      placeholder="e.g., AI3301"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
                  <input
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Academic Year</label>
                  <input
                    value={academicYear}
                    onChange={(e) => setAcademicYear(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full py-2.5 rounded-lg bg-navy-800 hover:bg-navy-700 text-white font-semibold text-sm transition disabled:opacity-50"
            >
              {busy ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Student Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
