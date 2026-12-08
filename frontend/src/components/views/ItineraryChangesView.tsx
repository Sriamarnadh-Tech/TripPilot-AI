import React from 'react';
import { ArrowRight, CalendarRange, History } from 'lucide-react';
import { formatMoney } from '../../data/travelData';
import { CurrencyCode, TabId, Trip } from '../../types/travel';

interface ItineraryChangesViewProps {
  trip: Trip | null;
  currency: CurrencyCode;
  onNavigate: (tab: TabId) => void;
}

export const ItineraryChangesView: React.FC<ItineraryChangesViewProps> = ({
  trip,
  currency,
  onNavigate,
}) => {
  if (!trip) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center dark:border-slate-800 dark:bg-slate-900">
        <p className="font-display text-lg font-bold text-slate-900 dark:text-white">
          No active trip selected
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <section className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 sm:flex-row sm:items-center dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400">
            <History className="h-5 w-5" />
          </span>
          <div>
            <h1 className="font-display text-xl font-bold text-slate-900 dark:text-white">
              Itinerary Revision History · {trip.destination}
            </h1>
            <p className="mt-0.5 font-mono-num text-xs text-slate-500 dark:text-slate-400">
              Current Revision v{trip.revision} · {trip.revisions.length} recorded log entries
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => onNavigate('planner')}
          className="inline-flex h-10 items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-4 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          <CalendarRange className="h-4 w-4" />
          <span>View Current Schedule</span>
        </button>
      </section>

      <div className="divide-y divide-slate-200 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
        {trip.revisions
          .slice()
          .reverse()
          .map((entry) => (
            <article key={entry.id} className="p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-mono-num font-bold text-teal-700 dark:text-teal-400">
                    Revision v{entry.revision}
                  </span>
                  <span className="text-slate-400" aria-hidden="true">
                    ·
                  </span>
                  <span className="font-mono-num text-slate-500 dark:text-slate-400">
                    {entry.timestamp}
                  </span>
                </div>

                <span
                  className={`font-mono-num text-xs font-semibold ${
                    entry.budgetDeltaInr > 0
                      ? 'text-amber-700 dark:text-amber-400'
                      : 'text-emerald-700 dark:text-emerald-400'
                  }`}
                >
                  {entry.budgetDeltaInr === 0
                    ? 'No cost impact'
                    : `${entry.budgetDeltaInr > 0 ? '+' : ''}${formatMoney(
                        entry.budgetDeltaInr,
                        currency
                      )} delta`}
                </span>
              </div>

              <h2 className="mt-1.5 font-display text-base font-bold text-slate-900 dark:text-white">
                {entry.summary}
              </h2>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                {entry.reason}
              </p>

              <div className="mt-4 grid grid-cols-1 items-center gap-3 rounded-xl bg-slate-50 p-3.5 text-xs sm:grid-cols-11 dark:bg-slate-800/60">
                <div className="sm:col-span-5">
                  <span className="block text-[11px] font-medium text-slate-400">
                    Previous State
                  </span>
                  <span className="font-medium text-slate-700 dark:text-slate-300">
                    {entry.before}
                  </span>
                </div>
                <div className="hidden justify-center sm:col-span-1 sm:flex">
                  <ArrowRight className="h-4 w-4 text-slate-400" />
                </div>
                <div className="sm:col-span-5">
                  <span className="block text-[11px] font-medium text-slate-400">
                    Updated State
                  </span>
                  <span className="font-semibold text-slate-900 dark:text-white">
                    {entry.after}
                  </span>
                </div>
              </div>
            </article>
          ))}
      </div>
    </div>
  );
};
