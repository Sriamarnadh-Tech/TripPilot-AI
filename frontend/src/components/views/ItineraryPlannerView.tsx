import React, { useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Circle,
  Clock,
  MapPin,
  Plus,
  Share2,
  Trash2,
} from 'lucide-react';
import { formatMoney, getTripEstimatedCost } from '../../data/travelData';
import {
  ActivityItem,
  CurrencyCode,
  PlaceCategory,
  TabId,
  Trip,
} from '../../types/travel';
import { DestinationArt } from '../DestinationArt';

interface ItineraryPlannerViewProps {
  trip: Trip | null;
  currency: CurrencyCode;
  onToggleComplete: (dayNumber: number, activityId: string) => void;
  onMoveActivity: (
    dayNumber: number,
    index: number,
    direction: 'up' | 'down'
  ) => void;
  onRemoveActivity: (dayNumber: number, activityId: string) => void;
  onAddCustomActivity: (dayNumber: number, activity: ActivityItem) => void;
  onOpenShare: () => void;
  onNavigate: (tab: TabId) => void;
}

export const ItineraryPlannerView: React.FC<ItineraryPlannerViewProps> = ({
  trip,
  currency,
  onToggleComplete,
  onMoveActivity,
  onRemoveActivity,
  onAddCustomActivity,
  onOpenShare,
  onNavigate,
}) => {
  const [activeDay, setActiveDay] = useState<number>(1);
  const [showAddForm, setShowAddForm] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newLocation, setNewLocation] = useState('');
  const [newTime, setNewTime] = useState('15:00');
  const [newCost, setNewCost] = useState('450');
  const [newCategory, setNewCategory] = useState<PlaceCategory>('Heritage');

  if (!trip) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center dark:border-slate-800 dark:bg-slate-900">
        <p className="font-display text-lg font-bold text-slate-900 dark:text-white">
          No active itinerary selected
        </p>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Create a new trip or open one from your Dashboard to view its schedule.
        </p>
        <button
          type="button"
          onClick={() => onNavigate('create')}
          className="mt-5 inline-flex h-10 items-center gap-2 rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600"
        >
          <Plus className="h-4 w-4" />
          <span>Plan New Trip</span>
        </button>
      </div>
    );
  }

  const currentDay =
    trip.days.find((d) => d.dayNumber === activeDay) ?? trip.days[0];
  const estimatedCost = getTripEstimatedCost(trip);
  const pctUsed =
    trip.budgetInr > 0
      ? Math.min(100, Math.round((estimatedCost / trip.budgetInr) * 100))
      : 0;

  const handleAddSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim() || !currentDay) return;
    onAddCustomActivity(currentDay.dayNumber, {
      id: `act-${Date.now()}`,
      time: newTime,
      title: newTitle.trim(),
      location: newLocation.trim() || trip.destination,
      category: newCategory,
      durationMins: 75,
      costInr: Math.max(0, Number(newCost) || 0),
      notes: 'Added manually in Itinerary Planner.',
      completed: false,
      motif:
        newCategory === 'Culinary' || newCategory === 'Markets'
          ? 'bazaar'
          : newCategory === 'Nature'
          ? 'lake'
          : 'palace',
    });
    setNewTitle('');
    setNewLocation('');
    setShowAddForm(false);
  };

  return (
    <div className="space-y-6">
      {/* Header & Budget Bar */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <p className="text-xs font-medium text-teal-700 dark:text-teal-400">
              {trip.id} · Revision {trip.revision} · {trip.pace} Pace
            </p>
            <h1 className="mt-1 font-display text-2xl font-bold text-slate-900 dark:text-white">
              {trip.destination}, {trip.country}
            </h1>
            <p className="mt-0.5 font-mono-num text-xs text-slate-500 dark:text-slate-400">
              {trip.days.length} Days · {trip.travelers} Travelers · Starts{' '}
              {trip.startDate}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => setShowAddForm((prev) => !prev)}
              className="inline-flex h-10 items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Add Custom Stop</span>
            </button>
            <button
              type="button"
              onClick={onOpenShare}
              className="inline-flex h-10 items-center gap-1.5 whitespace-nowrap rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
            >
              <Share2 className="h-3.5 w-3.5" />
              <span>Share / Export</span>
            </button>
          </div>
        </div>

        <div className="mt-5 border-t border-slate-200 pt-4 dark:border-slate-800">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-slate-600 dark:text-slate-300">
              Estimated Activity Spend vs. Budget
            </span>
            <span className="font-mono-num font-semibold text-slate-900 dark:text-white">
              {formatMoney(estimatedCost, currency)} /{' '}
              {formatMoney(trip.budgetInr, currency)} ({pctUsed}%)
            </span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div
              className={`h-full transition-all duration-200 ${
                pctUsed > 90 ? 'bg-amber-600' : 'bg-teal-600'
              }`}
              style={{ width: `${pctUsed}%` }}
            />
          </div>
        </div>
      </section>

      {/* Day Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-200 bg-white p-1.5 dark:border-slate-800 dark:bg-slate-900">
          {trip.days.map((day) => {
            const selected = currentDay?.dayNumber === day.dayNumber;
            return (
              <button
                key={day.dayNumber}
                type="button"
                onClick={() => setActiveDay(day.dayNumber)}
                className={`whitespace-nowrap rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors ${
                  selected
                    ? 'bg-teal-700 text-white dark:bg-teal-600'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white'
                }`}
              >
                Day {day.dayNumber} · {day.dateLabel}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => onNavigate('places')}
          className="text-xs font-semibold text-teal-700 hover:underline dark:text-teal-400"
        >
          + Add from Discover Places
        </button>
      </div>

      {showAddForm && (
        <form
          onSubmit={handleAddSubmit}
          className="grid grid-cols-1 gap-3 rounded-2xl border border-slate-200 bg-white p-5 sm:grid-cols-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <input
            type="text"
            required
            placeholder="Stop title (e.g., Albert Hall)"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-900 sm:col-span-2 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
          />
          <input
            type="text"
            placeholder="Location / District"
            value={newLocation}
            onChange={(e) => setNewLocation(e.target.value)}
            className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
          />
          <div className="flex gap-2">
            <input
              type="time"
              value={newTime}
              onChange={(e) => setNewTime(e.target.value)}
              className="font-mono-num h-10 w-full rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
            <input
              type="number"
              min={0}
              value={newCost}
              onChange={(e) => setNewCost(e.target.value)}
              placeholder="INR"
              className="font-mono-num h-10 w-24 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
          </div>
          <div className="flex gap-2">
            <select
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value as PlaceCategory)}
              className="h-10 flex-1 rounded-lg border border-slate-200 bg-white px-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            >
              <option value="Heritage">Heritage</option>
              <option value="Culinary">Culinary</option>
              <option value="Nature">Nature</option>
              <option value="Markets">Markets</option>
            </select>
            <button
              type="submit"
              className="h-10 shrink-0 rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600"
            >
              Add
            </button>
          </div>
        </form>
      )}

      {/* Timeline */}
      {currentDay && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-5 flex items-center justify-between border-b border-slate-200 pb-4 dark:border-slate-800">
            <div>
              <h2 className="font-display text-lg font-bold text-slate-900 dark:text-white">
                Day {currentDay.dayNumber}: {currentDay.title}
              </h2>
              <p className="font-mono-num text-xs text-slate-500 dark:text-slate-400">
                {currentDay.activities.length} scheduled stops · {currentDay.dateLabel}
              </p>
            </div>
          </div>

          {currentDay.activities.length === 0 ? (
            <div className="py-10 text-center">
              <p className="text-sm font-semibold text-slate-900 dark:text-white">
                No stops scheduled for Day {currentDay.dayNumber}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Add a custom stop above or pick attractions from Discover Places.
              </p>
            </div>
          ) : (
            <ol className="divide-y divide-slate-200 dark:divide-slate-800">
              {currentDay.activities.map((activity, idx) => (
                <li
                  key={activity.id}
                  className="flex flex-col gap-4 py-4 first:pt-0 last:pb-0 md:flex-row md:items-center md:justify-between"
                >
                  <div className="flex items-start gap-4">
                    <button
                      type="button"
                      onClick={() =>
                        onToggleComplete(currentDay.dayNumber, activity.id)
                      }
                      aria-label={`Mark ${activity.title} as ${
                        activity.completed ? 'incomplete' : 'completed'
                      }`}
                      className="mt-1 shrink-0 text-slate-400 transition-colors hover:text-teal-600 dark:hover:text-teal-400"
                    >
                      {activity.completed ? (
                        <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                      ) : (
                        <Circle className="h-5 w-5" />
                      )}
                    </button>

                    <DestinationArt
                      motif={activity.motif}
                      className="hidden h-16 w-24 shrink-0 rounded-xl border border-slate-200 sm:block dark:border-slate-700"
                    />

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                        <span className="font-mono-num font-semibold text-teal-700 dark:text-teal-400">
                          {activity.time}
                        </span>
                        <span aria-hidden="true">·</span>
                        <span>{activity.category}</span>
                        <span aria-hidden="true">·</span>
                        <span className="inline-flex items-center gap-1 font-mono-num">
                          <Clock className="h-3 w-3" />
                          {activity.durationMins}m
                        </span>
                      </div>

                      <h3
                        className={`mt-1 font-display text-base font-bold ${
                          activity.completed
                            ? 'text-slate-400 line-through dark:text-slate-500'
                            : 'text-slate-900 dark:text-white'
                        }`}
                      >
                        {activity.title}
                      </h3>

                      <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                        <MapPin className="h-3 w-3 shrink-0" />
                        <span>{activity.location}</span>
                      </p>
                      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                        {activity.notes}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center justify-between gap-4 md:justify-end">
                    <span className="font-mono-num text-sm font-semibold text-slate-900 dark:text-white">
                      {activity.costInr === 0
                        ? 'Free'
                        : formatMoney(activity.costInr, currency)}
                    </span>

                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        disabled={idx === 0}
                        onClick={() =>
                          onMoveActivity(currentDay.dayNumber, idx, 'up')
                        }
                        aria-label="Move stop earlier"
                        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50 disabled:opacity-35 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                      >
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={idx === currentDay.activities.length - 1}
                        onClick={() =>
                          onMoveActivity(currentDay.dayNumber, idx, 'down')
                        }
                        aria-label="Move stop later"
                        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50 disabled:opacity-35 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                      >
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          onRemoveActivity(currentDay.dayNumber, activity.id)
                        }
                        aria-label={`Remove ${activity.title}`}
                        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:border-slate-700 dark:hover:bg-red-950/40 dark:hover:text-red-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}
    </div>
  );
};
