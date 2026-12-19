import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import AdminPage from './pages/AdminPage';
import AuthPage from './pages/AuthPage';
import CreateReportPage from './pages/CreateReportPage';
import DashboardPage from './pages/DashboardPage';
import EditorPage from './pages/EditorPage';
import ImproveReportPage from './pages/ImproveReportPage';
import SettingsPage from './pages/SettingsPage';
import ValidationExportPage from './pages/ValidationExportPage';

function Protected({ children, adminOnly = false }: { children: React.ReactNode; adminOnly?: boolean }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">Loading workspace...</div>;
  }
  if (!user) return <Navigate to="/auth" replace />;
  if (adminOnly && user.role !== 'admin') return <Navigate to="/" replace />;
  return <Layout>{children}</Layout>;
}

export default function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/auth" element={<AuthPage />} />
            <Route path="/" element={<Protected><DashboardPage /></Protected>} />
            <Route path="/create" element={<Protected><CreateReportPage /></Protected>} />
            <Route path="/improve" element={<Protected><ImproveReportPage /></Protected>} />
            <Route path="/improve/:reportId" element={<Protected><ImproveReportPage /></Protected>} />
            <Route path="/editor/:reportId" element={<Protected><EditorPage /></Protected>} />
            <Route path="/validate/:reportId" element={<Protected><ValidationExportPage /></Protected>} />
            <Route path="/settings" element={<Protected><SettingsPage /></Protected>} />
            <Route path="/admin" element={<Protected adminOnly><AdminPage /></Protected>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  );
}
