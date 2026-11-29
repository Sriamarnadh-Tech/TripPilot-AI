import React, { useState } from 'react';
import {
  Briefcase,
  Calculator,
  CheckSquare,
  Clock,
  Plus,
  Square,
  Trash2,
} from 'lucide-react';
import { formatMoney, getTripEstimatedCost } from '../../data/travelData';
import { CurrencyCode, Trip } from '../../types/travel';

interface AiTravelLabsViewProps {
  trip: Trip | null;
  currency: CurrencyCode;
}

interface PackingItem {
  id: string;
  label: string;
  packed: boolean;
}

export const AiTravelLabsView: React.FC<AiTravelLabsViewProps> = ({
  trip,
  currency,
}) => {
  const [packingList, setPackingList] = useState<PackingItem[]>([
    { id: 'pk-1', label: 'Breathable cotton walking shoes', packed: true },
    { id: 'pk-2', label: 'UV sunglasses & mineral sunscreen', packed: true },
    { id: 'pk-3', label: 'Refillable insulated water flask', packed: false },
    { id: 'pk-4', label: 'Light evening layer for fort ridge', packed: false },
    { id: 'pk-5', label: 'Digital ID & monument QR tickets', packed: false },
  ]);
  const [newItemText, setNewItemText] = useState('');

  const defaultTotal = trip ? getTripEstimatedCost(trip) : 6100;
  const [splitTotalInr, setSplitTotalInr] = useState<number>(defaultTotal);
  const [splitCount, setSplitCount] = useState<number>(trip?.travelers ?? 2);
  const [bufferMins, setBufferMins] = useState<number>(20);

  const togglePacking = (id: string) => {
    setPackingList((prev) =>
      prev.map((item) =>
        item.id === id ? { ...item, packed: !item.packed } : item
      )
    );
  };

  const addPackingItem = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newItemText.trim()) return;
    setPackingList((prev) => [
      ...prev,
      { id: `pk-${Date.now()}`, label: newItemText.trim(), packed: false },
    ]);
    setNewItemText('');
  };

  const packedCount = packingList.filter((i) => i.packed).length;
  const perPersonInr = Math.round(splitTotalInr / Math.max(1, splitCount));
  const dailyStopCount = trip?.days[0]?.activities.length ?? 4;
  const transitOverheadMins = Math.max(0, dailyStopCount - 1) * bufferMins;

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h1 className="font-display text-xl font-bold text-slate-900 dark:text-white">
          AI Travel Labs
        </h1>
        <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
          Practical planning calculators for packing readiness, group expense splitting, and daily transit buffers.
        </p>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Tool 1: Packing Checklist */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Briefcase className="h-4 w-4 text-teal-600 dark:text-teal-400" />
                <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
                  Packing Checklist
                </h2>
              </div>
              <span className="font-mono-num text-xs font-semibold text-slate-500 dark:text-slate-400">
                {packedCount}/{packingList.length}
              </span>
            </div>

            <ul className="mt-4 divide-y divide-slate-200 dark:divide-slate-800">
              {packingList.map((item) => (
                <li
                  key={item.id}
                  className="flex items-center justify-between gap-2 py-2.5"
                >
                  <button
                    type="button"
                    onClick={() => togglePacking(item.id)}
                    className="flex min-w-0 flex-1 items-center gap-2.5 text-left text-xs"
                  >
                    {item.packed ? (
                      <CheckSquare className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                    ) : (
                      <Square className="h-4 w-4 shrink-0 text-slate-400" />
                    )}
                    <span
                      className={`truncate ${
                        item.packed
                          ? 'text-slate-400 line-through dark:text-slate-500'
                          : 'text-slate-800 dark:text-slate-200'
                      }`}
                    >
                      {item.label}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setPackingList((prev) =>
                        prev.filter((p) => p.id !== item.id)
                      )
                    }
                    aria-label={`Delete ${item.label}`}
                    className="p-1 text-slate-400 hover:text-red-600 dark:hover:text-red-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <form onSubmit={addPackingItem} className="mt-4 flex gap-2">
            <input
              type="text"
              value={newItemText}
              onChange={(e) => setNewItemText(e.target.value)}
              placeholder="Add gear item..."
              className="h-9 flex-1 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
            <button
              type="submit"
              aria-label="Add packing item"
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-teal-700 text-white hover:bg-teal-800 dark:bg-teal-600"
            >
              <Plus className="h-4 w-4" />
            </button>
          </form>
        </section>

        {/* Tool 2: Group Cost Splitter */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <div className="flex items-center gap-2">
              <Calculator className="h-4 w-4 text-teal-600 dark:text-teal-400" />
              <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
                Group Expense Splitter
              </h2>
            </div>

            <div className="mt-4 space-y-4">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                  Total Shared Expense (INR base)
                </label>
                <input
                  type="number"
                  min={0}
                  step={100}
                  value={splitTotalInr}
                  onChange={(e) => setSplitTotalInr(Math.max(0, Number(e.target.value)))}
                  className="font-mono-num h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                />
              </div>

              <div>
                <div className="mb-1 flex justify-between text-xs">
                  <span className="font-medium text-slate-600 dark:text-slate-300">
                    Travelers Splitting
                  </span>
                  <span className="font-mono-num font-semibold text-slate-900 dark:text-white">
                    {splitCount}
                  </span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={10}
                  value={splitCount}
                  onChange={(e) => setSplitCount(Number(e.target.value))}
                  className="h-2 w-full cursor-pointer accent-teal-700 dark:accent-teal-500"
                />
              </div>
            </div>
          </div>

          <div className="mt-6 border-t border-slate-200 pt-4 dark:border-slate-800">
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Per-Person Contribution
            </p>
            <p className="mt-1 font-mono-num text-2xl font-bold text-emerald-700 dark:text-emerald-400">
              {formatMoney(perPersonInr, currency)}
            </p>
          </div>
        </section>

        {/* Tool 3: Transit Buffer Simulator */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-teal-600 dark:text-teal-400" />
              <h2 className="font-display text-base font-bold text-slate-900 dark:text-white">
                Transit Buffer Estimator
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Check how inter-stop transfer margins affect your {trip?.destination ?? 'Jaipur'} day schedule.
            </p>

            <div className="mt-4">
              <div className="mb-1 flex justify-between text-xs">
                <span className="font-medium text-slate-600 dark:text-slate-300">
                  Buffer Between Stops
                </span>
                <span className="font-mono-num font-semibold text-slate-900 dark:text-white">
                  {bufferMins} mins
                </span>
              </div>
              <input
                type="range"
                min={10}
                max={45}
                step={5}
                value={bufferMins}
                onChange={(e) => setBufferMins(Number(e.target.value))}
                className="h-2 w-full cursor-pointer accent-teal-700 dark:accent-teal-500"
              />
            </div>
          </div>

          <div className="mt-6 border-t border-slate-200 pt-4 dark:border-slate-800">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-500 dark:text-slate-400">
                Daily Transit Overhead ({dailyStopCount} stops)
              </span>
              <span className="font-mono-num font-semibold text-slate-900 dark:text-white">
                {transitOverheadMins} mins
              </span>
            </div>
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
              {bufferMins >= 20
                ? 'Healthy slack for Old City traffic and ticket queues.'
                : 'Tight transfers; consider grouping adjacent Old City stops.'}
            </p>
          </div>
        </section>
      </div>
    </div>
  );
};
