import React from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { cn } from '../lib/utils';
import { Search } from 'lucide-react';

const SidebarItem = ({ to, icon: Icon, label }: { to: string; icon: any; label: string }) => (
  <NavLink
    to={to}
    className={({ isActive }) =>
      cn(
        "flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors mb-1",
        isActive
          ? "bg-primary/10 text-primary"
          : "text-text-muted hover:text-text hover:bg-surface"
      )
    }
  >
    <Icon className="w-4 h-4" />
    {label}
  </NavLink>
);

export const Layout = () => {
  return (
    <div className="flex h-screen bg-background overflow-hidden font-sans">
      {/* Sidebar */}
      <aside className="w-64 border-r border-border flex flex-col bg-[#0F1117]">
        <div className="p-4 flex items-center gap-2 border-b border-border/50">
          <div className="w-8 h-8 bg-white rounded-full flex items-center justify-center">
            <div className="w-4 h-4 bg-black rounded-sm" />
          </div>
          <span className="font-bold text-text tracking-tight">OpenCode</span>
        </div>

        <div className="flex-1 overflow-y-auto py-4 px-2">
          <div className="px-3 mb-2 text-xs font-semibold text-text-muted uppercase tracking-wider">
            Platform
          </div>
          <SidebarItem to="/" icon={Search} label="Skill List" />
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col min-w-0 overflow-hidden relative">
        <Outlet />
      </main>
    </div>
  );
};