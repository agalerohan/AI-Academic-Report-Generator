import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  BookOpenCheck,
  FilePlus2,
  FileSearch,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const nav = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const links = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/create', label: 'Create New Report', icon: FilePlus2 },
    { to: '/improve', label: 'Improve Existing Report', icon: FileSearch },
    { to: '/settings', label: 'Account Settings', icon: Settings },
  ];
  if (user?.role === 'admin') {
    links.push({ to: '/admin', label: 'Administrator Panel', icon: ShieldCheck });
  }

  const handleLogout = () => {
    logout();
    nav('/auth');
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col w-64 bg-navy-800 text-slate-100 shrink-0">
        <div className="px-5 py-5 border-b border-navy-700 flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-blue-500/20 border border-blue-400/30 flex items-center justify-center">
            <BookOpenCheck className="w-5 h-5 text-blue-300" />
          </div>
          <div className="min-w-0">
            <div className="font-semibold text-sm leading-tight text-white truncate">AI Academic Report</div>
            <div className="text-[11px] text-slate-300 truncate">DBATU · CSMSS AI & DS</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {links.map((item) => {
            const Icon = item.icon;
            const active = item.to === '/' ? loc.pathname === '/' : loc.pathname.startsWith(item.to);
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                  active ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-300 hover:bg-navy-700 hover:text-white'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-4 border-t border-navy-700">
          <div className="text-xs text-slate-300 mb-3">
            <div className="font-semibold text-white truncate">{user?.full_name}</div>
            <div className="truncate text-slate-400">{user?.email}</div>
            <span className="inline-block mt-1 px-2 py-0.5 text-[10px] uppercase tracking-wider rounded bg-navy-700 text-blue-200 font-semibold">
              {user?.role}
            </span>
          </div>
          <button
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 text-xs font-medium rounded-lg bg-navy-900/70 hover:bg-navy-700 text-slate-200 transition"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/60" onClick={() => setMobileOpen(false)} />
          <div className="relative w-64 bg-navy-800 text-white flex flex-col z-10">
            <div className="p-4 flex items-center justify-between border-b border-navy-700">
              <span className="font-semibold text-sm">AI Academic Report</span>
              <button onClick={() => setMobileOpen(false)}>
                <X className="w-5 h-5" />
              </button>
            </div>
            <nav className="flex-1 p-3 space-y-1">
              {links.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    onClick={() => setMobileOpen(false)}
                    className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm text-slate-200 hover:bg-navy-700"
                  >
                    <Icon className="w-4 h-4" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
            <div className="p-4 border-t border-navy-700">
              <button onClick={handleLogout} className="w-full py-2 text-xs bg-navy-900 rounded-lg">
                Sign Out
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="lg:hidden bg-navy-800 text-white px-4 py-3 flex items-center justify-between">
          <button onClick={() => setMobileOpen(true)} className="p-1">
            <Menu className="w-5 h-5" />
          </button>
          <span className="font-semibold text-sm">AI Academic Report Generator</span>
          <span className="text-xs text-blue-200">{user?.role}</span>
        </header>
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
