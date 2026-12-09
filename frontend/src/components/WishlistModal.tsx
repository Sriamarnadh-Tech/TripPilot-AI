import React from 'react';
import { Bookmark, MapPin, Plus, Trash2, X } from 'lucide-react';
import { formatMoney } from '../data/travelData';
import { CurrencyCode, Place } from '../types/travel';
import { DestinationArt } from './DestinationArt';

interface WishlistModalProps {
  open: boolean;
  places: Place[];
  currency: CurrencyCode;
  onClose: () => void;
  onRemove: (placeId: string) => void;
  onAddToItinerary: (place: Place) => void;
  onBrowsePlaces: () => void;
}

export const WishlistModal: React.FC<WishlistModalProps> = ({
  open,
  places,
  currency,
  onClose,
  onRemove,
  onAddToItinerary,
  onBrowsePlaces,
}) => {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="wishlist-modal-title"
    >
      <div className="flex max-h-[85vh] w-full max-w-xl flex-col rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <Bookmark className="h-5 w-5 text-teal-600 dark:text-teal-400" />
            <div>
              <h2
                id="wishlist-modal-title"
                className="font-display text-base font-bold text-slate-900 dark:text-white"
              >
                Saved Wishlist
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                <span className="font-mono-num">{places.length}</span> saved places ready for scheduling
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close wishlist"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          {places.length === 0 ? (
            <div className="py-10 text-center">
              <p className="text-sm font-semibold text-slate-900 dark:text-white">
                Your wishlist is empty
              </p>
              <p className="mx-auto mt-1 max-w-xs text-xs text-slate-500 dark:text-slate-400">
                Bookmark attractions, markets, and viewpoints in Discover Places to queue them here.
              </p>
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onBrowsePlaces();
                }}
                className="mt-4 inline-flex h-10 items-center rounded-lg bg-teal-700 px-4 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
              >
                Browse Discover Places
              </button>
            </div>
          ) : (
            <ul className="divide-y divide-slate-200 dark:divide-slate-800">
              {places.map((place) => (
                <li
                  key={place.id}
                  className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex items-center gap-3.5">
                    <DestinationArt
                      motif={place.motif}
                      className="h-14 w-20 shrink-0 rounded-lg border border-slate-200 dark:border-slate-700"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">
                        {place.name}
                      </p>
                      <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                        <MapPin className="h-3 w-3 shrink-0" />
                        <span>{place.city}</span>
                        <span aria-hidden="true">·</span>
                        <span>{place.category}</span>
                        {place.entryCostInr !== undefined && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span className="font-mono-num">
                              {place.entryCostInr === 0
                                ? 'Free'
                                : formatMoney(place.entryCostInr, currency)}
                            </span>
                          </>
                        )}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onAddToItinerary(place)}
                      className="inline-flex h-9 items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
                    >
                      <Plus className="h-3.5 w-3.5 text-teal-600 dark:text-teal-400" />
                      <span>Add to Trip</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => onRemove(place.id)}
                      aria-label={`Remove ${place.name} from wishlist`}
                      className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:border-slate-700 dark:hover:bg-red-950/40 dark:hover:text-red-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
};
