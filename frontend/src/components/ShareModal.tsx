import React, { useState } from 'react';
import { Check, Copy, Download, Share2, X } from 'lucide-react';
import { formatMoney, getTripEstimatedCost } from '../data/travelData';
import { CurrencyCode, Trip } from '../types/travel';

interface ShareModalProps {
  open: boolean;
  trip: Trip | null;
  currency: CurrencyCode;
  onClose: () => void;
  onNotify: (title: string, description?: string) => void;
}

export const ShareModal: React.FC<ShareModalProps> = ({
  open,
  trip,
  currency,
  onClose,
  onNotify,
}) => {
  const [copiedType, setCopiedType] = useState<'link' | 'markdown' | null>(null);

  if (!open || !trip) return null;

  const shareUrl = `${window.location.origin}/?trip=${trip.id}`;

  const buildMarkdownSummary = () => {
    const lines: string[] = [
      `# ${trip.destination}, ${trip.country} (${trip.id})`,
      `${trip.days.length} Days · ${trip.travelers} Travelers · ${trip.pace} Pace · Est. ${formatMoney(getTripEstimatedCost(trip), currency)}`,
      '',
    ];
    trip.days.forEach((day) => {
      lines.push(`## Day ${day.dayNumber}: ${day.title} (${day.dateLabel})`);
      day.activities.forEach((act) => {
        lines.push(
          `- ${act.time} — ${act.title} (${act.location}) · ${formatMoney(act.costInr, currency)}`
        );
      });
      lines.push('');
    });
    return lines.join('\n');
  };

  const handleCopy = async (type: 'link' | 'markdown') => {
    const content = type === 'link' ? shareUrl : buildMarkdownSummary();
    try {
      await navigator.clipboard.writeText(content);
      setCopiedType(type);
      onNotify(
        type === 'link' ? 'Share link copied' : 'Itinerary copied as Markdown',
        `Ready to paste for ${trip.destination}.`
      );
      setTimeout(() => setCopiedType(null), 2000);
    } catch {
      onNotify('Clipboard unavailable', 'Select and copy the link manually.');
    }
  };

  const handleDownloadJson = () => {
    const blob = new Blob([JSON.stringify(trip, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${trip.destination.toLowerCase()}-${trip.id.toLowerCase()}.json`;
    link.click();
    URL.revokeObjectURL(url);
    onNotify('Itinerary JSON downloaded', `${trip.destination} (${trip.id}) exported.`);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="share-modal-title"
    >
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400">
              <Share2 className="h-5 w-5" />
            </span>
            <div>
              <h2
                id="share-modal-title"
                className="font-display text-base font-bold text-slate-900 dark:text-white"
              >
                Share & Export Itinerary
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {trip.destination} · Revision {trip.revision} · {trip.days.length} Days
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close share dialog"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Shareable Trip Reference Link
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                readOnly
                value={shareUrl}
                className="font-mono-num h-10 flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              />
              <button
                type="button"
                onClick={() => handleCopy('link')}
                className="inline-flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg bg-teal-700 px-3.5 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
              >
                {copiedType === 'link' ? (
                  <>
                    <Check className="h-3.5 w-3.5" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" />
                    <span>Copy Link</span>
                  </>
                )}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => handleCopy('markdown')}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-4 text-xs font-semibold text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
            >
              {copiedType === 'markdown' ? (
                <Check className="h-4 w-4 text-emerald-600" />
              ) : (
                <Copy className="h-4 w-4 text-slate-500" />
              )}
              <span>Copy Text Summary</span>
            </button>

            <button
              type="button"
              onClick={handleDownloadJson}
              className="inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-4 text-xs font-semibold text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
            >
              <Download className="h-4 w-4 text-slate-500" />
              <span>Export JSON File</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
