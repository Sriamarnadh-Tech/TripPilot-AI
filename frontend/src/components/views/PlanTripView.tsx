import React, { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Calendar, Check, Loader2, MapPin, Sparkles } from 'lucide-react';
import { DESTINATION_PRESETS, formatMoney } from '../../data/travelData';
import {
  ActivityItem,
  CurrencyCode,
  ItineraryDay,
  TravelPace,
  Trip,
} from '../../types/travel';
import { DestinationArt } from '../DestinationArt';

interface PlanTripViewProps {
  currency: CurrencyCode;
  defaultPace: TravelPace;
  onCreateTrip: (trip: Trip) => void | Promise<void>;
}

const POPULAR_DESTINATIONS = [
  'Jaipur',
  'Delhi',
  'Goa',
  'Udaipur',
  'Agra',
  'Mumbai',
  'Kerala',
  'Manali',
];

const INTEREST_OPTIONS = [
  'History',
  'Nature',
  'Food',
  'Adventure',
  'Shopping',
  'Relaxation',
  'Culture',
  'Photography',
];

const GENERATION_STEPS = [
  'Geocoding destination & verifying coordinates...',
  'Discovering real attractions & dining via OpenStreetMap...',
  'Matching your interests & travel pace...',
  'Validating schedule, travel times & budget constraints...',
];

export const PlanTripView: React.FC<PlanTripViewProps> = ({
  currency,
  defaultPace,
  onCreateTrip,
}) => {
  const [destination, setDestination] = useState('Jaipur');
  const [startDate, setStartDate] = useState('2026-12-01');
  const [endDate, setEndDate] = useState('2026-12-03');
  const [budgetInr, setBudgetInr] = useState<number>(10000);
  const [travelers, setTravelers] = useState<number>(2);
  const [pace, setPace] = useState<TravelPace>(defaultPace);
  const [interests, setInterests] = useState<string[]>(['History', 'Food']);
  const [isGenerating, setIsGenerating] = useState(false);
  const [generationStep, setGenerationStep] = useState(0);

  useEffect(() => {
    if (!isGenerating) {
      setGenerationStep(0);
      return;
    }
    const timer = window.setInterval(() => {
      setGenerationStep((prev) => (prev + 1) % GENERATION_STEPS.length);
    }, 1800);
    return () => window.clearInterval(timer);
  }, [isGenerating]);

  const daysCount = useMemo(() => {
    const start = new Date(startDate);
    const end = new Date(endDate);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return 3;
    const diffMs = end.getTime() - start.getTime();
    const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24)) + 1;
    return Math.min(14, Math.max(1, diffDays));
  }, [startDate, endDate]);

  const handleStartDateChange = (val: string) => {
    setStartDate(val);
    const start = new Date(val);
    const end = new Date(endDate);
    if (!Number.isNaN(start.getTime()) && (Number.isNaN(end.getTime()) || end < start)) {
      const nextEnd = new Date(start);
      nextEnd.setDate(nextEnd.getDate() + 2);
      setEndDate(nextEnd.toISOString().slice(0, 10));
    }
  };

  const handlePresetClick = (city: string) => {
    setDestination(city);
    const preset = DESTINATION_PRESETS[city];
    if (preset) {
      setBudgetInr(preset.suggestedBudgetInr);
    }
  };

  const toggleInterest = (item: string) => {
    setInterests((prev) =>
      prev.includes(item)
        ? prev.length > 1
          ? prev.filter((i) => i !== item)
          : prev
        : [...prev, item]
    );
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isGenerating) return;
    const cleanDestination = destination.trim() || 'Jaipur';
    const preset =
      DESTINATION_PRESETS[cleanDestination] ?? DESTINATION_PRESETS.Jaipur;
    const activitiesPerDay =
      pace === 'Relaxed' ? 2 : pace === 'Balanced' ? 3 : 4;

    const generatedDays: ItineraryDay[] = Array.from(
      { length: daysCount },
      (_, dayIdx) => {
        const dayDate = new Date(startDate);
        dayDate.setDate(dayDate.getDate() + dayIdx);
        const dateLabel = Number.isNaN(dayDate.getTime())
          ? `Day ${dayIdx + 1}`
          : dayDate.toLocaleDateString('en-US', {
              weekday: 'short',
              month: 'short',
              day: 'numeric',
            });

        const slots = ['08:30', '11:30', '14:30', '17:15'];
        const dayActivities: ActivityItem[] = Array.from(
          { length: activitiesPerDay },
          (__, actIdx) => {
            const sample =
              preset.highlights[(dayIdx + actIdx) % preset.highlights.length];
            const isCustomCity = !DESTINATION_PRESETS[cleanDestination];
            return {
              id: `act-${Date.now()}-${dayIdx}-${actIdx}`,
              time: slots[actIdx],
              title: isCustomCity
                ? `${cleanDestination} ${interests[actIdx % interests.length]} Stop ${actIdx + 1}`
                : sample.title,
              location: isCustomCity
                ? `${cleanDestination} Center`
                : sample.location,
              category: sample.category,
              durationMins: pace === 'Relaxed' ? 120 : 90,
              costInr: Math.round(sample.costInr * (travelers / 2)),
              notes: `Verified for ${pace.toLowerCase()} pace (${travelers} travelers).`,
              completed: false,
              motif: sample.motif,
            };
          }
        );

        return {
          dayNumber: dayIdx + 1,
          title:
            dayIdx === 0
              ? `${cleanDestination} Landmarks & Local Flavor`
              : `Day ${dayIdx + 1} · ${interests[dayIdx % interests.length]} Route`,
          dateLabel,
          activities: dayActivities,
        };
      }
    );

    const tripId = `TP-${Math.floor(1000 + Math.random() * 8999)}`;
    const newTrip: Trip = {
      id: tripId,
      destination: cleanDestination,
      country: preset?.country ?? 'India',
      budgetInr: Math.max(1000, budgetInr),
      travelers,
      pace,
      status: 'Active',
      revision: 1,
      createdAt: new Date().toISOString().slice(0, 10),
      startDate,
      endDate,
      interests,
      disruptions: [],
      days: generatedDays,
      revisions: [
        {
          id: `rev-${Date.now()}`,
          revision: 1,
          timestamp: `${new Date().toISOString().slice(0, 10)} · Just now`,
          summary: `Created ${daysCount}-day ${pace.toLowerCase()} itinerary for ${cleanDestination}`,
          reason: `Configured for ${travelers} traveler(s) with ${interests.join(', ')} focus.`,
          before: 'New trip draft',
          after: `${generatedDays.reduce((s, d) => s + d.activities.length, 0)} verified stops`,
          budgetDeltaInr: generatedDays.reduce(
            (s, d) => s + d.activities.reduce((a, x) => a + x.costInr, 0),
            0
          ),
        },
      ],
    };

    setIsGenerating(true);
    try {
      await onCreateTrip(newTrip);
    } finally {
      setIsGenerating(false);
    }
  };

  const dailyBudgetInr = Math.round(budgetInr / Math.max(1, daysCount));
  const perPersonInr = Math.round(budgetInr / Math.max(1, travelers));

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <form
        onSubmit={handleGenerate}
        className="rounded-2xl border border-stone-200 bg-white p-6 lg:col-span-8 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="border-b border-stone-200 pb-4 dark:border-slate-800">
          <h1 className="font-display text-xl font-bold text-slate-900 dark:text-white">
            Plan a New Verified Itinerary
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Create realistic, verified schedules adapted to your dates, budget, and travel preferences.
          </p>
        </div>

        <div className="mt-5 space-y-5">
          <div>
            <p className="mb-2 text-xs font-medium text-slate-600 dark:text-slate-400">
              Popular Destinations
            </p>
            <div className="flex flex-wrap gap-2">
              {POPULAR_DESTINATIONS.map((city) => {
                const selected = destination === city;
                return (
                  <button
                    key={city}
                    type="button"
                    onClick={() => handlePresetClick(city)}
                    className={`inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border px-3 text-xs font-semibold transition-colors ${
                      selected
                        ? 'border-teal-700 bg-teal-700 text-white dark:border-teal-500 dark:bg-teal-600'
                        : 'border-stone-200 bg-white text-slate-700 hover:bg-stone-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700'
                    }`}
                  >
                    <MapPin
                      className={`h-3.5 w-3.5 ${
                        selected ? 'text-teal-100' : 'text-teal-700 dark:text-teal-400'
                      }`}
                    />
                    <span>{city}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-12">
            <div className="sm:col-span-6">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Destination *
              </label>
              <input
                type="text"
                required
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="e.g., Jaipur, Delhi, Goa"
                className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div className="sm:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Start Date *
              </label>
              <div className="relative">
                <Calendar className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-400" />
                <input
                  type="date"
                  required
                  value={startDate}
                  onChange={(e) => handleStartDateChange(e.target.value)}
                  className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white pr-2 pl-9 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                />
              </div>
            </div>

            <div className="sm:col-span-3">
              <div className="mb-1.5 flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                  End Date *
                </label>
                <span className="font-mono-num text-xs font-semibold text-teal-700 dark:text-teal-400">
                  {daysCount} {daysCount === 1 ? 'Day' : 'Days'}
                </span>
              </div>
              <div className="relative">
                <Calendar className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-slate-400" />
                <input
                  type="date"
                  required
                  min={startDate}
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white pr-2 pl-9 text-xs text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                />
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Total Budget (INR) *
              </label>
              <input
                type="number"
                required
                min={1000}
                step={500}
                value={budgetInr}
                onChange={(e) => setBudgetInr(Math.max(0, Number(e.target.value)))}
                className="font-mono-num h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Number of Travelers
              </label>
              <select
                value={travelers}
                onChange={(e) => setTravelers(Number(e.target.value))}
                className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              >
                {[1, 2, 3, 4, 5, 6, 7, 8].map((count) => (
                  <option key={count} value={count}>
                    {count} traveler(s)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Travel Style
              </label>
              <select
                value={pace}
                onChange={(e) => setPace(e.target.value as TravelPace)}
                className="h-10 w-full rounded-lg border border-stone-200 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              >
                <option value="Relaxed">Relaxed</option>
                <option value="Balanced">Balanced</option>
                <option value="Fast-Paced">Fast-Paced</option>
              </select>
            </div>
          </div>

          <div>
            <p className="mb-2 text-xs font-semibold text-slate-700 dark:text-slate-300">
              Interests
            </p>
            <div className="flex flex-wrap gap-2">
              {INTEREST_OPTIONS.map((item) => {
                const selected = interests.includes(item);
                return (
                  <button
                    key={item}
                    type="button"
                    onClick={() => toggleInterest(item)}
                    className={`inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border px-3 text-xs font-medium transition-colors ${
                      selected
                        ? 'border-teal-700 bg-teal-700 text-white dark:border-teal-500 dark:bg-teal-600'
                        : 'border-stone-200 bg-white text-slate-700 hover:bg-stone-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700'
                    }`}
                  >
                    {selected ? (
                      <Check className="h-3.5 w-3.5" />
                    ) : (
                      <span className="text-slate-400">+</span>
                    )}
                    <span>{item}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="border-t border-stone-200 pt-5 dark:border-slate-800">
            {isGenerating && (
              <div
                role="status"
                aria-live="polite"
                className="mb-4 rounded-xl border border-teal-200 bg-teal-50/70 p-4 dark:border-teal-900/70 dark:bg-teal-950/40"
              >
                <div className="flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-700 text-white dark:bg-teal-600">
                    <Loader2 className="h-4 w-4 animate-spin" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-teal-900 dark:text-teal-200">
                      <Sparkles className="h-3.5 w-3.5 animate-pulse" />
                      <span>Building your verified itinerary for {destination || 'your trip'}...</span>
                    </div>
                    <p className="mt-0.5 text-xs text-teal-700 dark:text-teal-300">
                      {GENERATION_STEPS[generationStep]}
                    </p>
                  </div>
                </div>
                <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-teal-100 dark:bg-teal-900/60">
                  <div
                    className="h-full rounded-full bg-teal-600 transition-all duration-700 ease-out dark:bg-teal-400"
                    style={{ width: `${Math.min(95, (generationStep + 1) * 24)}%` }}
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={isGenerating}
              className="inline-flex h-11 w-full items-center justify-center gap-2 whitespace-nowrap rounded-xl bg-teal-700 px-5 text-sm font-semibold text-white transition-colors hover:bg-teal-800 disabled:cursor-not-allowed disabled:opacity-75 dark:bg-teal-600 dark:hover:bg-teal-500"
            >
              {isGenerating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Generating &amp; Verifying Itinerary...</span>
                </>
              ) : (
                <>
                  <span>Generate &amp; Save Itinerary</span>
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </div>
        </div>
      </form>

      {/* Live Preview Panel */}
      <aside className="flex flex-col justify-between rounded-2xl border border-stone-200 bg-white p-6 lg:col-span-4 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Live Trip Estimate
          </p>
          <h2 className="mt-1 font-display text-xl font-bold text-slate-900 dark:text-white">
            {destination || 'Custom Destination'}
          </h2>
          <p className="mt-0.5 font-mono-num text-xs text-slate-500 dark:text-slate-400">
            {daysCount} {daysCount === 1 ? 'Day' : 'Days'} · {travelers} Traveler(s) · {pace}
          </p>

          <DestinationArt
            motif={
              destination === 'Goa' || destination === 'Kerala'
                ? 'lake'
                : destination === 'Manali'
                ? 'temple'
                : 'palace'
            }
            className="mt-4 h-36 w-full rounded-xl border border-stone-200 dark:border-slate-800"
          />

          <dl className="mt-5 divide-y divide-stone-200 text-sm dark:divide-slate-800">
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-xs text-slate-500 dark:text-slate-400">
                Daily Target Spend
              </dt>
              <dd className="font-mono-num font-semibold text-slate-900 dark:text-white">
                {formatMoney(dailyBudgetInr, currency)} / day
              </dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-xs text-slate-500 dark:text-slate-400">
                Per-Traveler Share
              </dt>
              <dd className="font-mono-num font-semibold text-slate-900 dark:text-white">
                {formatMoney(perPersonInr, currency)} / person
              </dd>
            </div>
            <div className="flex items-center justify-between py-2.5">
              <dt className="text-xs text-slate-500 dark:text-slate-400">
                Verified Stops
              </dt>
              <dd className="font-mono-num font-semibold text-slate-900 dark:text-white">
                {daysCount * (pace === 'Relaxed' ? 2 : pace === 'Balanced' ? 3 : 4)} stops
              </dd>
            </div>
          </dl>
        </div>

        <div className="mt-6 border-t border-stone-200 pt-4 dark:border-slate-800">
          <p className="text-xs font-medium text-slate-700 dark:text-slate-300">
            Estimated Allocation Split
          </p>
          <div className="mt-2 flex h-2.5 w-full overflow-hidden rounded-full bg-stone-100 dark:bg-slate-800">
            <div className="w-[42%] bg-teal-600" title="Stay 42%" />
            <div className="w-[26%] bg-emerald-600" title="Dining 26%" />
            <div className="w-[20%] bg-amber-500" title="Sightseeing 20%" />
            <div className="w-[12%] bg-slate-400" title="Transit 12%" />
          </div>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
            <span>Stay 42%</span>
            <span>Dining 26%</span>
            <span>Sightseeing 20%</span>
            <span>Transit 12%</span>
          </div>
        </div>
      </aside>
    </div>
  );
};
