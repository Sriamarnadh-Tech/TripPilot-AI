import React from 'react';
import {
  BellRing,
  CalendarRange,
  CheckCircle2,
  Compass,
  FlaskConical,
  GitCompareArrows,
  History,
  KeyRound,
  LayoutDashboard,
  MapPinned,
  PanelLeftClose,
  PanelLeftOpen,
  PlusCircle,
  X,
} from 'lucide-react';
import { TabId, UserProfile } from '../types/travel';

interface SidebarProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  unresolvedAlertsCount: number;
  isUnlocked: boolean;
  user: UserProfile;
  onOpenAuth: () => void;
}

interface NavItem {
  id: TabId;
  label: string;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: number;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  unresolvedAlertsCount,
  isUnlocked,
  user,
  onOpenAuth,
}) => {
  const navItems: NavItem[] = [
    {
      id: 'dashboard',
      label: 'Dashboard',
      subtitle: 'Overview & trips',
      icon: LayoutDashboard,
    },
    {
      id: 'create',
      label: 'Plan New Trip',
      subtitle: 'Generate itinerary',
      icon: PlusCircle,
    },
    {
      id: 'places',
      label: 'Discover Places',
      subtitle: 'Venues & map',
      icon: MapPinned,
    },
    {
      id: 'planner',
      label: 'Itinerary Planner',
      subtitle: 'Daily schedule',
      icon: CalendarRange,
    },
    {
      id: 'alerts',
      label: 'Travel Alerts',
      subtitle: 'Live disruptions',
      icon: BellRing,
      badge: unresolvedAlertsCount,
    },
    {
      id: 'decisions',
      label: 'Decision Guide',
      subtitle: 'Smart reasoning',
      icon: GitCompareArrows,
    },
    {
      id: 'changes',
      label: 'Itinerary Changes',
      subtitle: 'Preview & approve',
      icon: History,
    },
    {
      id: 'labs',
      label: 'AI Travel Labs',
      subtitle: 'Research benchmarks',
      icon: FlaskConical,
    },
  ];

  const handleSelect = (tab: TabId) => {
    onSelectTab(tab);
    onCloseMobile();
  };

  const renderSidebarBody = (isMobile: boolean) => (
    <div className="flex h-full flex-col justify-between bg-white text-slate-800 dark:bg-slate-900 dark:text-slate-100">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div
          className={`flex h-16 items-center border-b border-stone-200 px-4 dark:border-slate-800 ${
            collapsed && !isMobile ? 'justify-center' : 'justify-between'
          }`}
        >
          <button
            type="button"
            onClick={() => handleSelect('dashboard')}
            className="flex min-w-0 items-center gap-2.5 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-teal-700 text-white dark:bg-teal-600">
              <Compass className="h-4 w-4" />
            </span>
            {(!collapsed || isMobile) && (
              <span className="min-w-0">
                <span className="block truncate font-display text-sm font-bold tracking-tight text-slate-900 dark:text-white">
                  TripPilot AI
                </span>
                <span className="block truncate text-[11px] text-slate-500 dark:text-slate-400">
                  Smart Travel Companion
                </span>
              </span>
            )}
          </button>

          {isMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            >
              <X className="h-5 w-5" />
            </button>
          ) : (
            !collapsed && (
              <button
                type="button"
                onClick={onToggleCollapse}
                aria-label="Collapse sidebar"
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              >
                <PanelLeftClose className="h-4 w-4" />
              </button>
            )
          )}
        </div>

        {!isMobile && collapsed && (
          <div className="flex justify-center border-b border-stone-200 py-2.5 dark:border-slate-800">
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        <nav aria-label="Main navigation" className="p-3">
          {(!collapsed || isMobile) && (
            <p className="mb-2 px-3 text-[11px] font-semibold tracking-wide text-slate-400 dark:text-slate-500">
              Main Navigation
            </p>
          )}
          <ul className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => handleSelect(item.id)}
                    title={collapsed && !isMobile ? item.label : undefined}
                    aria-current={isActive ? 'page' : undefined}
                    className={`flex min-h-[44px] w-full items-center gap-3 rounded-xl px-3 py-2 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600 ${
                      collapsed && !isMobile ? 'justify-center px-0' : ''
                    } ${
                      isActive
                        ? 'bg-teal-700 text-white dark:bg-teal-600'
                        : 'text-slate-700 hover:bg-stone-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/80 dark:hover:text-white'
                    }`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive
                          ? 'text-white'
                          : 'text-slate-400 dark:text-slate-500'
                      }`}
                    />
                    {(!collapsed || isMobile) && (
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-xs font-semibold leading-tight">
                          {item.label}
                        </span>
                        <span
                          className={`mt-0.5 block truncate text-[11px] leading-tight ${
                            isActive
                              ? 'text-teal-100'
                              : 'text-slate-500 dark:text-slate-400'
                          }`}
                        >
                          {item.subtitle}
                        </span>
                      </span>
                    )}
                    {(!collapsed || isMobile) &&
                      typeof item.badge === 'number' &&
                      item.badge > 0 && (
                        <span
                          className={`font-mono-num text-xs font-semibold ${
                            isActive
                              ? 'text-white'
                              : 'text-amber-700 dark:text-amber-400'
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>

      <div className="border-t border-stone-200 p-3 dark:border-slate-800">
        {!isUnlocked ? (
          <button
            type="button"
            onClick={onOpenAuth}
            title={collapsed && !isMobile ? 'Unlock Workspace' : undefined}
            className={`flex min-h-[40px] w-full items-center gap-2.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600 dark:bg-teal-600 dark:hover:bg-teal-500 ${
              collapsed && !isMobile ? 'justify-center px-0' : ''
            }`}
          >
            <KeyRound className="h-4 w-4 shrink-0" />
            {(!collapsed || isMobile) && (
              <span className="whitespace-nowrap">Unlock Workspace</span>
            )}
          </button>
        ) : (
          <div
            className={`flex items-center justify-between gap-2 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-xs dark:border-slate-800 dark:bg-slate-800/70 ${
              collapsed && !isMobile ? 'justify-center px-0' : ''
            }`}
          >
            <div className="flex min-w-0 items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              {(!collapsed || isMobile) && (
                <div className="min-w-0">
                  <p className="truncate font-semibold text-emerald-700 dark:text-emerald-400">
                    Features Unlocked
                  </p>
                  <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                    {user.role === 'Guest' ? 'Guest Mode' : user.name}
                  </p>
                </div>
              )}
            </div>
            {(!collapsed || isMobile) && user.role === 'Guest' && (
              <button
                type="button"
                onClick={onOpenAuth}
                className="shrink-0 whitespace-nowrap rounded-md border border-stone-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-teal-700 transition-colors hover:bg-stone-100 dark:border-slate-700 dark:bg-slate-900 dark:text-teal-400 dark:hover:bg-slate-800"
              >
                Login
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-stone-200 transition-[width] duration-200 dark:border-slate-800 lg:block ${
          collapsed ? 'w-[72px]' : 'w-[256px]'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderSidebarBody(false)}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <aside className="relative z-10 h-full w-[268px] border-r border-stone-200 bg-white shadow-xl dark:border-slate-800 dark:bg-slate-900">
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}
    </>
  );
};
