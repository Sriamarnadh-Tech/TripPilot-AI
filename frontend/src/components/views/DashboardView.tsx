import React, { useMemo, useState } from 'react';
import {
  ArrowRight,
  Copy,
  KeyRound,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { formatMoney, getTripEstimatedCost } from '../../data/travelData';
import { CurrencyCode, TabId, Trip, TripStatus } from '../../types/travel';
import { DestinationArt } from '../DestinationArt';

interface DashboardViewProps {
  trips: Trip[];
  activeTrip: Trip | null;
  currency: CurrencyCode;
  wishlistCount: number;
  isUnlocked: boolean;
  onUnlockGuest: () => void;
  onOpenAuth: () => void;
  onNavigate: (tab: TabId) => void;
  onSelectTrip: (tripId: string) => void;
  onDuplicateTrip: (tripId: string) => void;
  onDeleteTrip: (tripId: string) => void;
  onOpenWishlist: () => void;
  onRefreshTrips: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  trips,
  activeTrip,
  currency,
  wishlistCount,
  isUnlocked,
  onUnlockGuest,
  onOpenAuth,
  onNavigate,
  onSelectTrip,
  onDuplicateTrip,
  onDeleteTrip,
  onOpenWishlist,
  onRefreshTrips,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'All' | TripStatus>('All');
  const [isRefreshing, setIsRefreshing] = useState(false);

  const filteredTrips = useMemo(() => {
    return trips.filter((trip) => {
      const matchesStatus =
        statusFilter === 'All' || trip.status === statusFilter;
      const q = searchQuery.trim().toLowerCase();
      const matchesQuery =
        !q ||
        trip.destination.toLowerCase().includes(q) ||
        trip.country.toLowerCase().includes(q) ||
        trip.id.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [trips, statusFilter, searchQuery]);

  const handleRefresh = () => {
    setIsRefreshing(true);
    onRefreshTrips();
    setTimeout(() => setIsRefreshing(false), 380);
  };

  const activeEstimatedCost = activeTrip ? getTripEstimatedCost(activeTrip) : 0;
  const budgetUtilization =
    activeTrip && activeTrip.budgetInr > 0
      ? Math.min(100, Math.round((activeEstimatedCost / activeTrip.budgetInr) * 100))
      : 0;

  return (
    <div className="space-y-6">
      {!isUnlocked && (
        <section
          aria-label="Workspace access"
          className="flex flex-col justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-3.5 sm:flex-row sm:items-center dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex items-center gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400">
              <KeyRound className="h-4 w-4" />
            </span>
            <p className="text-sm text-slate-700 dark:text-slate-300">
              <span className="font-semibold text-slate-900 dark:text-white">
                Guest preview active.
              </span>{' '}
              Unlock the workspace to create trips, edit itineraries, and save places.
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={onOpenAuth}
              className="h-9 whitespace-nowrap rounded-lg border border-slate-200 px-3 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={onUnlockGuest}
              className="h-9 whitespace-nowrap rounded-lg bg-teal-700 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
            >
              Continue as Guest
            </button>
          </div>
        </section>
      )}

      {/* Dominant Editorial Hero Anchor */}
      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="grid grid-cols-1 items-stretch lg:grid-cols-12">
          <div className="flex flex-col justify-between p-6 sm:p-8 lg:col-span-8">
            <div>
              <p className="text-xs font-medium text-teal-700 dark:text-teal-400">
                Smart Travel Workspace
              </p>
              <h1 className="mt-2 max-w-2xl font-display text-2xl font-bold tracking-tight text-slate-900 text-balance sm:text-3xl dark:text-white">
                Plan your next journey with verified pacing and live adaptation
              </h1>
              <p className="mt-2.5 max-w-xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                Build day-by-day schedules, compare transit and stay trade-offs, and adapt stops automatically when local conditions shift.
              </p>
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => onNavigate('create')}
                className="inline-flex h-10 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg bg-teal-700 px-4 text-sm font-semibold text-white transition-colors hover:bg-teal-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600 dark:bg-teal-600 dark:hover:bg-teal-500"
              >
                <Plus className="h-4 w-4" />
                <span>Plan New Trip</span>
              </button>
              <button
                type="button"
                onClick={() => onNavigate('places')}
                className="inline-flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <span>Discover Places</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="flex flex-col justify-between border-t border-slate-200 bg-slate-50/70 p-6 lg:col-span-4 lg:border-t-0 lg:border-l dark:border-slate-800 dark:bg-slate-800/40">
            <DestinationArt
              motif={activeTrip?.days[0]?.activities[0]?.motif ?? 'palace'}
              className="h-32 w-full rounded-xl border border-slate-200/80 dark:border-slate-700/80"
            />
            <div className="mt-4 flex items-end justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Active Itinerary
                </p>
                <p className="truncate font-display text-base font-bold text-slate-900 dark:text-white">
                  {activeTrip
                    ? `${activeTrip.destination}, ${activeTrip.country}`
                    : 'No trip selected'}
                </p>
                <p className="mt-0.5 font-mono-num text-xs text-slate-500 dark:text-slate-400">
                  {activeTrip
                    ? `${activeTrip.days.length} Days · Revision ${activeTrip.revision}`
                    : 'Create a trip to begin'}
                </p>
              </div>
              {activeTrip && (
                <button
                  type="button"
                  onClick={() => onNavigate('planner')}
                  className="shrink-0 whitespace-nowrap text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
                >
                  Open Planner
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* 4-Column Structured KPI Strip */}
      <section
        aria-label="Current journey summary"
        className="grid grid-cols-1 overflow-hidden rounded-2xl border border-slate-200 bg-white sm:grid-cols-2 lg:grid-cols-4 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="border-b border-slate-200 p-5 sm:border-r lg:border-b-0 dark:border-slate-800">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Current Journey
          </p>
          <p className="mt-1.5 font-display text-2xl font-bold text-slate-900 dark:text-white">
            {activeTrip ? activeTrip.destination : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {activeTrip ? (
              <span className="font-mono-num">
                {activeTrip.days.length} Days Planned · Revision {activeTrip.revision}
              </span>
            ) : (
              'Select a stored trip below'
            )}
          </p>
        </div>

        <div className="border-b border-slate-200 p-5 lg:border-r lg:border-b-0 dark:border-slate-800">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Allocated Budget
          </p>
          <p className="mt-1.5 font-mono-num text-2xl font-bold text-emerald-700 dark:text-emerald-400">
            {activeTrip ? formatMoney(activeTrip.budgetInr, currency) : '—'}
          </p>
          <p className="mt-1 font-mono-num text-xs text-slate-500 dark:text-slate-400">
            Estimated Cost: {formatMoney(activeEstimatedCost, currency)} ({budgetUtilization}%)
          </p>
        </div>

        <button
          type="button"
          onClick={onOpenWishlist}
          className="border-b border-slate-200 p-5 text-left transition-colors hover:bg-slate-50 sm:border-r sm:border-b-0 dark:border-slate-800 dark:hover:bg-slate-800/50"
        >
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Saved Wishlist
          </p>
          <p className="mt-1.5 font-mono-num text-2xl font-bold text-slate-900 dark:text-white">
            {wishlistCount} {wishlistCount === 1 ? 'Place' : 'Places'}
          </p>
          <p className="mt-1 text-xs text-teal-700 dark:text-teal-400">
            View or schedule saved stops
          </p>
        </button>

        <div className="p-5">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Travel Style
          </p>
          <p className="mt-1.5 font-display text-2xl font-bold text-slate-900 dark:text-white">
            {activeTrip ? activeTrip.pace : 'Balanced'}
          </p>
          <p className="mt-1 font-mono-num text-xs text-slate-500 dark:text-slate-400">
            For {activeTrip ? activeTrip.travelers : 2} Traveler(s)
          </p>
        </div>
      </section>

      {/* Recent Stored Trips Table */}
      <section className="rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col justify-between gap-4 border-b border-slate-200 p-5 lg:flex-row lg:items-center dark:border-slate-800">
          <div>
            <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
              Recent Stored Trips
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Showing <span className="font-mono-num">{filteredTrips.length}</span> of{' '}
              <span className="font-mono-num">{trips.length}</span> saved itineraries
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-1 rounded-lg bg-slate-100 p-1 dark:bg-slate-800">
              {(['All', 'Active', 'Draft', 'Archived'] as const).map((status) => (
                <button
                  key={status}
                  type="button"
                  onClick={() => setStatusFilter(status)}
                  className={`whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                    statusFilter === status
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-900 dark:text-white'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                  }`}
                >
                  {status}
                </button>
              ))}
            </div>

            <div className="relative flex-1 sm:w-56 sm:flex-initial">
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search destination or ID..."
                className="h-9 w-full rounded-lg border border-slate-200 bg-white pr-3 pl-9 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <button
              type="button"
              onClick={handleRefresh}
              className="inline-flex h-9 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`}
              />
              <span>Refresh</span>
            </button>
          </div>
        </div>

        {isRefreshing ? (
          <div className="divide-y divide-slate-200 p-5 dark:divide-slate-800">
            {[1, 2, 3].map((row) => (
              <div key={row} className="flex items-center justify-between py-3">
                <div className="h-4 w-44 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
                <div className="h-4 w-24 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
                <div className="h-4 w-20 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
              </div>
            ))}
          </div>
        ) : filteredTrips.length === 0 ? (
          <div className="px-6 py-12 text-center">
            <p className="text-sm font-semibold text-slate-900 dark:text-white">
              No matching trips found
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Try clearing your search filter or create a new itinerary to get started.
            </p>
            <button
              type="button"
              onClick={() => onNavigate('create')}
              className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Plan New Trip</span>
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/70 text-xs font-medium text-slate-500 dark:border-slate-800 dark:bg-slate-800/40 dark:text-slate-400">
                  <th className="px-5 py-3">Trip ID</th>
                  <th className="px-5 py-3">Destination</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Budget</th>
                  <th className="px-5 py-3 text-right">Travelers</th>
                  <th className="px-5 py-3 text-right">Revision</th>
                  <th className="px-5 py-3">Created</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {filteredTrips.map((trip) => {
                  const isCurrent = activeTrip?.id === trip.id;
                  return (
                    <tr
                      key={trip.id}
                      className={`transition-colors hover:bg-slate-50/80 dark:hover:bg-slate-800/40 ${
                        isCurrent ? 'bg-teal-50/40 dark:bg-teal-950/20' : ''
                      }`}
                    >
                      <td className="px-5 py-3.5 font-mono-num text-xs font-medium text-slate-600 dark:text-slate-300">
                        {trip.id}
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="font-semibold text-slate-900 dark:text-white">
                          {trip.destination}
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400">
                          {trip.country} · {trip.days.length}d · {trip.pace}
                        </div>
                      </td>
                      <td className="px-5 py-3.5 text-xs font-medium">
                        <span
                          className={
                            trip.status === 'Active'
                              ? 'text-emerald-700 dark:text-emerald-400'
                              : trip.status === 'Draft'
                              ? 'text-amber-700 dark:text-amber-400'
                              : 'text-slate-500 dark:text-slate-400'
                          }
                        >
                          {trip.status}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono-num font-medium text-slate-900 dark:text-slate-100">
                        {formatMoney(trip.budgetInr, currency)}
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono-num text-slate-600 dark:text-slate-300">
                        {trip.travelers}
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono-num text-slate-600 dark:text-slate-300">
                        v{trip.revision}
                      </td>
                      <td className="px-5 py-3.5 font-mono-num text-xs text-slate-500 dark:text-slate-400">
                        {trip.createdAt}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              onSelectTrip(trip.id);
                              onNavigate('planner');
                            }}
                            className="h-8 whitespace-nowrap rounded-md border border-slate-200 bg-white px-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                          >
                            {isCurrent ? 'Open' : 'Load'}
                          </button>
                          <button
                            type="button"
                            onClick={() => onDuplicateTrip(trip.id)}
                            aria-label={`Duplicate ${trip.destination} trip`}
                            title="Duplicate trip"
                            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-500 hover:bg-slate-100 hover:text-slate-900 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-white"
                          >
                            <Copy className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => onDeleteTrip(trip.id)}
                            aria-label={`Delete ${trip.destination} trip`}
                            title="Delete trip"
                            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-slate-200 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:border-slate-700 dark:hover:bg-red-950/40 dark:hover:text-red-400"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
