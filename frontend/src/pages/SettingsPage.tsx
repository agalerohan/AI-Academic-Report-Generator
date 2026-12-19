import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { KeyRound, Save, Trash2, UserCog } from 'lucide-react';
import { apiFetch } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';

export default function SettingsPage() {
  const { user, refreshUser, logout } = useAuth();
  const { notify } = useToast();
  const nav = useNavigate();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [prn, setPrn] = useState(user?.prn_number || '');
  const [roll, setRoll] = useState(user?.roll_number || '');
  const [department, setDepartment] = useState(user?.department || '');
  const [academicYear, setAcademicYear] = useState(user?.academic_year || '');

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch('/auth/me', {
        method: 'PUT',
        body: JSON.stringify({
          full_name: fullName,
          prn_number: prn,
          roll_number: roll,
          department,
          academic_year: academicYear,
        }),
      });
      await refreshUser();
      notify('Account profile updated', 'success');
    } catch (err: any) {
      notify(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentPassword('');
      setNewPassword('');
      notify('Password updated successfully', 'success');
    } catch (err: any) {
      notify(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (!window.confirm('Permanently delete your account and ALL uploaded reports and exports? This cannot be undone.')) return;
    try {
      await apiFetch('/auth/me', { method: 'DELETE' });
      logout();
      notify('Account and all data permanently deleted', 'success');
      nav('/auth');
    } catch (err: any) {
      notify(err.message, 'error');
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Account Settings &amp; Data Privacy</h1>
        <p className="text-sm text-slate-600 mt-0.5">Manage your academic identity, password, and personal document data.</p>
      </div>

      <form onSubmit={handleSaveProfile} className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
        <h2 className="text-base font-bold text-navy-900 flex items-center gap-2">
          <UserCog className="w-4 h-4 text-blue-600" /> Academic Profile
        </h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
            <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">PRN Number</label>
            <input value={prn} onChange={(e) => setPrn(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Roll Number</label>
            <input value={roll} onChange={(e) => setRoll(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
            <input value={department} onChange={(e) => setDepartment(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Academic Year</label>
            <input value={academicYear} onChange={(e) => setAcademicYear(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
        </div>
        <button type="submit" disabled={busy} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
          <Save className="w-3.5 h-3.5" /> Save Profile
        </button>
      </form>

      <form onSubmit={handleChangePassword} className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
        <h2 className="text-base font-bold text-navy-900 flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-blue-600" /> Security &amp; Password
        </h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Current Password</label>
            <input type="password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">New Password (min 8 chars)</label>
            <input type="password" required minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          </div>
        </div>
        <button type="submit" disabled={busy} className="px-4 py-2 rounded-lg bg-navy-800 text-white text-xs font-semibold">
          Update Password
        </button>
      </form>

      <div className="bg-white rounded-2xl border border-red-200 p-6 space-y-2">
        <h2 className="text-base font-bold text-red-800 flex items-center gap-2">
          <Trash2 className="w-4 h-4" /> Data Deletion Control
        </h2>
        <p className="text-xs text-slate-600">
          Your uploaded reports are strictly private and never shared with other students or used for model training. You may permanently erase your account and all stored documents at any time.
        </p>
        <button onClick={handleDeleteAccount} className="mt-2 px-4 py-2 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold">
          Permanently Delete Account &amp; Reports
        </button>
      </div>
    </div>
  );
}
