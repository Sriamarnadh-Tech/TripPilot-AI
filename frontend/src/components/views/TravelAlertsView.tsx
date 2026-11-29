import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileText,
  Search,
  ShieldAlert,
  Wand2,
  Zap,
} from 'lucide-react';
import { DISRUPTION_PRESETS } from '../../data/travelData';
import {
  DisruptionAuditEntry,
  DisruptionSubmission,
  DisruptionType,
} from '../../types/travel';

interface TravelAlertsViewProps {
  activeDestination: string;
  maxDays: number;
  auditTrail: DisruptionAuditEntry[];
  onSubmitDisruption: (payload: DisruptionSubmission) => void;
  onApplyAdaptation: (auditId: string) => void;
}

const DISRUPTION_TYPES: DisruptionType[] = [
  'Weather (Storm / Heavy Rain)',
  'Transport / Road Closure',
  'Venue Closure / Crowd Control',
  'Safety / Police Advisory',
];

export const TravelAlertsView: React.FC<TravelAlertsViewProps> = ({
  activeDestination,
  maxDays,
  auditTrail,
  onSubmitDisruption,
  onApplyAdaptation,
}) => {
  const [form, setForm] = useState<DisruptionSubmission>(
    DISRUPTION_PRESETS.storm.payload
  );

  const loadPreset = (key: 'storm' | 'conflict' | 'rumor') => {
    setForm(DISRUPTION_PRESETS[key].payload);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSubmitDisruption(form);
  };

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
      {/* Left Panel: Disruption Ingest & Verification Simulator */}
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-stone-200 bg-white p-6 xl:col-span-7 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-stone-200 pb-4 dark:border-slate-800">
          <div>
            <h1 className="font-display text-xl font-bold text-slate-900 dark:text-white">
              Travel Alerts &amp; Disruptions
            </h1>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Simulate unforeseen weather, transport alerts, or venue closures for {activeDestination}
            </p>
          </div>
          <span className="text-xs font-semibold text-rose-700 dark:text-rose-400">
            Live Sensor Ingest
          </span>
        </div>

        {/* Presets */}
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => loadPreset('storm')}
            className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-teal-200 bg-teal-50/70 px-3 text-xs font-semibold text-teal-800 transition-colors hover:bg-teal-100 dark:border-teal-900 dark:bg-teal-950/50 dark:text-teal-300 dark:hover:bg-teal-950"
          >
            <Zap className="h-3.5 w-3.5" />
            <span>{DISRUPTION_PRESETS.storm.label}</span>
          </button>

          <button
            type="button"
            onClick={() => loadPreset('conflict')}
            className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-amber-200 bg-amber-50/70 px-3 text-xs font-semibold text-amber-800 transition-colors hover:bg-amber-100 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300 dark:hover:bg-amber-950"
          >
            <AlertTriangle className="h-3.5 w-3.5" />
            <span>{DISRUPTION_PRESETS.conflict.label}</span>
          </button>

          <button
            type="button"
            onClick={() => loadPreset('rumor')}
            className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-stone-200 bg-stone-50 px-3 text-xs font-semibold text-slate-700 transition-colors hover:bg-stone-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <Search className="h-3.5 w-3.5" />
            <span>{DISRUPTION_PRESETS.rumor.label}</span>
          </button>
        </div>

        <div className="mt-5 space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-12">
            <div className="sm:col-span-6">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Disruption Type
              </label>
              <select
                value={form.disruptionType}
                onChange={(e) =>
                  setForm({
                    ...form,
                    disruptionType: e.target.value as DisruptionType,
                  })
                }
                className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              >
                {DISRUPTION_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </div>

            <div className="sm:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Target Day
              </label>
              <input
                type="number"
                min={1}
                max={Math.max(1, maxDays)}
                value={form.targetDay}
                onChange={(e) =>
                  setForm({
                    ...form,
                    targetDay: Math.max(1, Number(e.target.value)),
                  })
                }
                className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div className="sm:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Activity Index
              </label>
              <input
                type="number"
                min={0}
                max={6}
                value={form.activityIndex}
                onChange={(e) =>
                  setForm({
                    ...form,
                    activityIndex: Math.max(0, Number(e.target.value)),
                  })
                }
                className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-12">
            <div className="sm:col-span-6">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Primary Source
              </label>
              <input
                type="text"
                required
                value={form.primarySource}
                onChange={(e) =>
                  setForm({ ...form, primarySource: e.target.value })
                }
                className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div className="sm:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Confidence [0-1]
              </label>
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={form.confidence}
                onChange={(e) =>
                  setForm({
                    ...form,
                    confidence: Math.min(1, Math.max(0, Number(e.target.value))),
                  })
                }
                className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div className="sm:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Reliability [0-1]
              </label>
              <input
                type="number"
                min={0}
                max={1}
                step={0.05}
                value={form.reliability}
                onChange={(e) =>
                  setForm({
                    ...form,
                    reliability: Math.min(1, Math.max(0, Number(e.target.value))),
                  })
                }
                className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Claim Statement
            </label>
            <textarea
              rows={2}
              required
              value={form.claimStatement}
              onChange={(e) =>
                setForm({ ...form, claimStatement: e.target.value })
              }
              className="w-full rounded-lg border border-stone-200 bg-white p-3 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Corroborating Sources (comma separated)
            </label>
            <input
              type="text"
              value={form.corroboratingSources}
              onChange={(e) =>
                setForm({ ...form, corroboratingSources: e.target.value })
              }
              placeholder="e.g., Emergency Relief Portal, City Police Advisory"
              className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
              Conflicting Claims (comma separated)
            </label>
            <input
              type="text"
              value={form.conflictingClaims}
              onChange={(e) =>
                setForm({ ...form, conflictingClaims: e.target.value })
              }
              placeholder="e.g., Police statement reporting normal operation"
              className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
          </div>

          <button
            type="submit"
            className="inline-flex h-11 w-full items-center justify-center gap-2 whitespace-nowrap rounded-xl bg-rose-700 px-5 text-sm font-semibold text-white transition-colors hover:bg-rose-800 dark:bg-rose-600 dark:hover:bg-rose-500"
          >
            <span>Process Advisory &amp; Recommend Action</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </form>

      {/* Right Panel: Disruption & Decision Audit Trail */}
      <aside className="flex flex-col rounded-2xl border border-stone-200 bg-white p-6 xl:col-span-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="border-b border-stone-200 pb-4 dark:border-slate-800">
          <h2 className="font-display text-lg font-bold text-slate-900 dark:text-white">
            Disruption &amp; Decision Audit Trail
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            <span className="font-mono-num">{auditTrail.length}</span> evaluated advisories for {activeDestination}
          </p>
        </div>

        {auditTrail.length === 0 ? (
          <div className="flex flex-1 flex-col items-center justify-center py-14 text-center">
            <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-stone-100 text-slate-400 dark:bg-slate-800 dark:text-slate-500">
              <FileText className="h-6 w-6" />
            </span>
            <p className="mt-3 text-sm font-semibold text-slate-800 dark:text-slate-200">
              No disruptions submitted yet for this trip.
            </p>
            <p className="mt-1 max-w-xs text-xs text-slate-500 dark:text-slate-400">
              Select a preset or submit a disruption signal on the left to evaluate reliability and recommended itinerary shifts.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-stone-200 dark:divide-slate-800">
            {auditTrail
              .slice()
              .reverse()
              .map((entry) => {
                const verdictTone =
                  entry.verdict === 'Verified Advisory'
                    ? 'text-emerald-700 dark:text-emerald-400'
                    : entry.verdict === 'Conflicting Evidence'
                    ? 'text-amber-700 dark:text-amber-400'
                    : 'text-rose-700 dark:text-rose-400';

                return (
                  <li key={entry.id} className="py-4 first:pt-4 last:pb-0">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className={`inline-flex items-center gap-1.5 font-semibold ${verdictTone}`}>
                        <ShieldAlert className="h-3.5 w-3.5" />
                        {entry.verdict}
                      </span>
                      <span className="font-mono-num text-slate-400">
                        Trust {Math.round(entry.trustScore * 100)}% · Day {entry.targetDay} #{entry.activityIndex}
                      </span>
                    </div>

                    <p className="mt-1.5 text-sm font-semibold text-slate-900 dark:text-white">
                      {entry.disruptionType}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">
                      {entry.claimStatement}
                    </p>

                    <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                      Source: {entry.primarySource} · {entry.timestamp}
                    </p>

                    <div className="mt-3 rounded-lg bg-stone-50 p-3 text-xs dark:bg-slate-800/70">
                      <p className="font-semibold text-slate-800 dark:text-slate-200">
                        Recommended Action
                      </p>
                      <p className="mt-0.5 text-slate-600 dark:text-slate-300">
                        {entry.recommendedAction}
                      </p>
                    </div>

                    {entry.verdict !== 'Unverified Rumor' && (
                      <div className="mt-3">
                        <button
                          type="button"
                          disabled={entry.applied}
                          onClick={() => onApplyAdaptation(entry.id)}
                          className={`inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold transition-colors ${
                            entry.applied
                              ? 'border border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-400'
                              : 'bg-teal-700 text-white hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500'
                          }`}
                        >
                          {entry.applied ? (
                            <>
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              <span>Applied to Itinerary</span>
                            </>
                          ) : (
                            <>
                              <Wand2 className="h-3.5 w-3.5" />
                              <span>Apply Adaptation to Trip</span>
                            </>
                          )}
                        </button>
                      </div>
                    )}
                  </li>
                );
              })}
          </ul>
        )}
      </aside>
    </div>
  );
};
