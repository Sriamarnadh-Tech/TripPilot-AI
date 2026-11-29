import React from 'react';
import {
  ChevronRight,
  KeyRound,
  Menu,
  Moon,
  Sun,
  User,
} from 'lucide-react';
import { TabId, UserProfile } from '../types/travel';

interface NavbarProps {
  activeTab: TabId;
  activeDestination: string;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  isUnlocked: boolean;
  user: UserProfile;
  onOpenAuth: () => void;
  onOpenProfile: () => void;
  onToggleMobileMenu: () => void;
}

const TAB_LABELS: Record<TabId, string> = {
  dashboard: 'Dashboard',
  create: 'Plan New Trip',
  places: 'Discover Places',
  planner: 'Itinerary Planner',
  alerts: 'Travel Alerts',
  decisions: 'Decision Guide',
  changes: 'Itinerary Changes',
  labs: 'AI Travel Labs',
};

export const Navbar: React.FC<NavbarProps> = ({
  activeTab,
  activeDestination,
  theme,
  onToggleTheme,
  isUnlocked,
  user,
  onOpenAuth,
  onOpenProfile,
  onToggleMobileMenu,
}) => {
  return (
    <header className="main-navbar sticky top-0 z-30 flex h-16 items-center justify-between gap-6 border-b border-stone-200/75 bg-white/75 px-5 shadow-[0_1px_12px_rgba(15,23,42,0.04)] backdrop-blur-md backdrop-saturate-150 transition-colors dark:border-slate-800/75 dark:bg-slate-900/75 dark:shadow-[0_1px_12px_rgba(0,0,0,0.28)] lg:px-8">
      <div className="flex min-w-0 items-center gap-3.5">
        <button
          type="button"
          onClick={onToggleMobileMenu}
          aria-label="Toggle navigation menu"
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-stone-200/80 bg-white/60 text-slate-700 transition-colors hover:bg-white/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 dark:border-slate-700/80 dark:bg-slate-800/60 dark:text-slate-200 dark:hover:bg-slate-800 lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>

        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 items-center gap-2 text-sm"
        >
          <span className="truncate font-display font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            {TAB_LABELS[activeTab]}
          </span>
          {activeDestination && (
            <>
              <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
              <span className="truncate text-slate-600 dark:text-slate-400">
                {activeDestination}
              </span>
            </>
          )}
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-4">
        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-stone-200/80 bg-white/60 text-slate-700 transition-colors hover:bg-white/95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 dark:border-slate-700/80 dark:bg-slate-800/60 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          {theme === 'dark' ? (
            <Sun className="h-4 w-4" />
          ) : (
            <Moon className="h-4 w-4" />
          )}
        </button>

        {isUnlocked ? (
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={onOpenProfile}
              className="inline-flex h-10 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg border border-stone-200/80 bg-white/65 px-3.5 text-xs font-medium text-slate-800 transition-colors hover:bg-white/95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 dark:border-slate-700/80 dark:bg-slate-800/65 dark:text-slate-100 dark:hover:bg-slate-800"
            >
              <User className="h-4 w-4 text-teal-700 dark:text-teal-400" />
              <span className="hidden max-w-[120px] truncate sm:inline">
                {user.role === 'Guest' ? 'Guest Mode' : user.name}
              </span>
            </button>
            {user.role === 'Guest' && (
              <button
                type="button"
                onClick={onOpenAuth}
                className="inline-flex h-10 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 dark:bg-teal-600 dark:hover:bg-teal-500"
              >
                <KeyRound className="h-3.5 w-3.5" />
                <span>Login</span>
              </button>
            )}
          </div>
        ) : (
          <button
            type="button"
            onClick={onOpenAuth}
            className="inline-flex h-10 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 dark:bg-teal-600 dark:hover:bg-teal-500"
          >
            <KeyRound className="h-3.5 w-3.5" />
            <span>Login</span>
          </button>
        )}
      </div>
    </header>
  );
};
