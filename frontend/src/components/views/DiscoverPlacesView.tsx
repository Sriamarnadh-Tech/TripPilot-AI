import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Clock,
  Heart,
  MapPin,
  Plus,
  Search,
  Star,
} from 'lucide-react';
import { api, ApiError, BackendDiscoveredPlace } from '../../api/client';
import { formatMoney } from '../../data/travelData';
import { CurrencyCode, Place, PlaceCategory } from '../../types/travel';
import { DestinationArt } from '../DestinationArt';
import { OlaPlacesMap } from '../OlaPlacesMap';

interface DiscoverPlacesViewProps {
  places: Place[];
  activeDestination?: string;
  isAuthenticated?: boolean;
  theme?: 'light' | 'dark';
  wishlistIds: string[];
  currency: CurrencyCode;
  onToggleWishlist: (place: Place) => void;
  onAddToItinerary: (place: Place) => void;
}

const CATEGORIES: ('All' | PlaceCategory)[] = [
  'All',
  'Heritage',
  'Culinary',
  'Nature',
  'Markets',
];

function mapDiscoveredPlace(p: BackendDiscoveredPlace, fallbackCity: string): Place | null {
  if (!p.name || !Number.isFinite(p.latitude) || !Number.isFinite(p.longitude)) {
    return null;
  }
  const catLower = (p.category || '').toLowerCase();
  const subLower = (p.subcategory || '').toLowerCase();
  let category: PlaceCategory = 'Heritage';
  if (catLower.includes('food') || subLower.includes('restaurant') || subLower.includes('cafe')) {
    category = 'Culinary';
  } else if (catLower.includes('nature') || subLower.includes('park') || subLower.includes('garden')) {
    category = 'Nature';
  } else if (catLower.includes('shop') || subLower.includes('market')) {
    category = 'Markets';
  }
  return {
    id: `${p.provider}-${p.provider_place_id}`,
    name: p.name,
    city: p.locality || fallbackCity,
    category,
    summary: p.description || p.address || `${p.source_attribution} (${p.verification_status})`,
    coords: {
      x: 50,
      y: 50,
      lat: String(p.latitude),
      lng: String(p.longitude),
    },
    motif: category === 'Culinary' || category === 'Markets' ? 'bazaar' : category === 'Nature' ? 'lake' : 'palace',
    imageUrl: p.image_refs?.[0],
    sourceAttribution: p.source_attribution,
  };
}

export const DiscoverPlacesView: React.FC<DiscoverPlacesViewProps> = ({
  places,
  activeDestination = 'Jaipur',
  isAuthenticated = false,
  theme = 'dark',
  wishlistIds,
  currency,
  onToggleWishlist,
  onAddToItinerary,
}) => {
  const [query, setQuery] = useState('');
  const [searchDestination, setSearchDestination] = useState(activeDestination);
  const [livePlaces, setLivePlaces] = useState<Place[] | null>(null);
  const [liveProvider, setLiveProvider] = useState<string | null>(null);
  const [discovering, setDiscovering] = useState(false);
  const [discoverError, setDiscoverError] = useState<string | null>(null);
  const [category, setCategory] = useState<'All' | PlaceCategory>('All');
  const [sortBy, setSortBy] = useState<'rating' | 'cost'>('rating');
  const [selectedPlaceId, setSelectedPlaceId] = useState<string>(
    places[0]?.id ?? ''
  );
  const cardRefs = useRef<Map<string, HTMLElement>>(new Map());

  const runLiveDiscover = async (targetDest: string) => {
    const dest = targetDest.trim() || activeDestination;
    setDiscovering(true);
    setDiscoverError(null);
    try {
      const res = await api.discoverPlaces(dest, 'both', 30);
      if (res.success && res.places.length > 0) {
        const mapped = res.places
          .map((p) => mapDiscoveredPlace(p, dest))
          .filter((p): p is Place => p !== null);
        setLivePlaces(mapped);
        setLiveProvider(res.provider || 'openstreetmap');
        if (mapped.length > 0) setSelectedPlaceId(mapped[0].id);
      } else {
        setLivePlaces([]);
        setDiscoverError(
          res.notes?.[0] || `No live places returned for ${dest}.`
        );
      }
    } catch (err) {
      setDiscoverError(
        err instanceof ApiError
          ? err.message
          : 'Live place discovery failed (sign in required).'
      );
    } finally {
      setDiscovering(false);
    }
  };

  const handleLiveDiscover = () => {
    void runLiveDiscover(searchDestination);
  };

  useEffect(() => {
    setSearchDestination(activeDestination);
    if (isAuthenticated && activeDestination.trim()) {
      void runLiveDiscover(activeDestination);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeDestination, isAuthenticated]);

  const handleSelectPlace = (placeId: string, scrollCard = false) => {
    setSelectedPlaceId(placeId);
    if (scrollCard) {
      const el = cardRefs.current.get(placeId);
      el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const sourcePlaces = livePlaces ?? (isAuthenticated ? [] : places);

  const filteredPlaces = useMemo(() => {
    const q = query.trim().toLowerCase();
    return sourcePlaces
      .filter((place) => {
        const matchCat = category === 'All' || place.category === category;
        const matchQuery =
          !q ||
          place.name.toLowerCase().includes(q) ||
          place.summary.toLowerCase().includes(q) ||
          place.category.toLowerCase().includes(q);
        return matchCat && matchQuery;
      })
      .sort((a, b) =>
        sortBy === 'rating'
          ? (b.rating ?? 0) - (a.rating ?? 0)
          : (a.entryCostInr ?? 0) - (b.entryCostInr ?? 0)
      );
  }, [sourcePlaces, query, category, sortBy]);

  const activePlace =
    filteredPlaces.find((p) => p.id === selectedPlaceId) ??
    filteredPlaces[0] ??
    null;

  return (
    <div className="space-y-6">
      {/* Filter Toolbar */}
      <section className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 lg:flex-row lg:items-center dark:border-slate-800 dark:bg-slate-900">
        <div>
          <h1 className="font-display text-xl font-bold text-slate-900 dark:text-white">
            Discover Places · {livePlaces ? searchDestination : activeDestination}
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Explore <span className="font-mono-num">{filteredPlaces.length}</span>{' '}
            {liveProvider ? `live (${liveProvider})` : 'curated'} stops, bookmark favorites, or inspect coordinates.
          </p>
          {discoverError && (
            <p className="mt-1 text-xs font-medium text-amber-600 dark:text-amber-400">
              {discoverError}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {isAuthenticated && (
            <div className="flex items-center gap-1.5">
              <input
                type="text"
                value={searchDestination}
                onChange={(e) => setSearchDestination(e.target.value)}
                placeholder="City (e.g. Udaipur)"
                className="h-9 w-36 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
              <button
                type="button"
                disabled={discovering}
                onClick={handleLiveDiscover}
                className="h-9 rounded-lg bg-teal-700 px-3 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-60 dark:bg-teal-600"
              >
                {discovering ? 'Searching...' : 'Live Search'}
              </button>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-1 rounded-lg bg-slate-100 p-1 dark:bg-slate-800">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setCategory(cat)}
                className={`whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  category === cat
                    ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-900 dark:text-white'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                {cat}
              </button>
            ))}
          </div>

          <div className="relative flex-1 sm:w-52 sm:flex-initial">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter places..."
              className="h-9 w-full rounded-lg border border-slate-200 bg-white pr-3 pl-9 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            />
          </div>

          <select
            aria-label="Sort places"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'rating' | 'cost')}
            className="h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <option value="rating">Highest Rated</option>
            <option value="cost">Lowest Entry Cost</option>
          </select>
        </div>
      </section>

      {/* Split Grid: Cards + Interactive Route Map */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:col-span-7">
          {filteredPlaces.length === 0 ? (
            <div className="col-span-full rounded-2xl border border-slate-200 bg-white p-10 text-center dark:border-slate-800 dark:bg-slate-900">
              <p className="text-sm font-semibold text-slate-900 dark:text-white">
                No places match your filter
              </p>
              <button
                type="button"
                onClick={() => {
                  setQuery('');
                  setCategory('All');
                }}
                className="mt-3 rounded-lg border border-slate-200 px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200"
              >
                Reset Filters
              </button>
            </div>
          ) : (
            filteredPlaces.map((place) => {
              const saved = wishlistIds.includes(place.id);
              const isSelected = activePlace?.id === place.id;
              return (
                <article
                  key={place.id}
                  ref={(el) => {
                    if (el) cardRefs.current.set(place.id, el);
                    else cardRefs.current.delete(place.id);
                  }}
                  onClick={() => handleSelectPlace(place.id)}
                  className={`flex cursor-pointer flex-col justify-between overflow-hidden rounded-2xl border bg-white transition-colors dark:bg-slate-900 ${
                    isSelected
                      ? 'border-teal-600 ring-2 ring-teal-500/20 dark:border-teal-500'
                      : 'border-slate-200 hover:border-slate-300 dark:border-slate-800 dark:hover:border-slate-700'
                  }`}
                >
                  <div>
                    <div className="relative">
                      {place.imageUrl ? (
                        <img
                          src={place.imageUrl}
                          alt={place.name}
                          className="h-32 w-full object-cover"
                        />
                      ) : (
                        <DestinationArt motif={place.motif} className="h-32 w-full" />
                      )}
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleWishlist(place);
                        }}
                        aria-label={
                          saved
                            ? `Remove ${place.name} from wishlist`
                            : `Save ${place.name} to wishlist`
                        }
                        className={`absolute top-2.5 right-2.5 inline-flex h-9 w-9 items-center justify-center rounded-lg border transition-colors ${
                          saved
                            ? 'border-rose-200 bg-rose-50 text-rose-600 dark:border-rose-900 dark:bg-rose-950/80 dark:text-rose-400'
                            : 'border-slate-200/80 bg-white/90 text-slate-500 hover:text-rose-600 dark:border-slate-700 dark:bg-slate-900/90 dark:text-slate-300'
                        }`}
                      >
                        <Heart
                          className={`h-4 w-4 ${saved ? 'fill-current' : ''}`}
                        />
                      </button>
                    </div>

                    <div className="p-4">
                      <div className="flex items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
                        <span>
                          {place.category}
                          {place.bestTime ? ` · ${place.bestTime}` : ''}
                        </span>
                        {place.rating !== undefined && (
                          <span className="inline-flex items-center gap-1 font-mono-num font-semibold text-slate-800 dark:text-slate-200">
                            <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                            {place.rating.toFixed(1)}
                          </span>
                        )}
                      </div>

                      <h2 className="mt-1.5 font-display text-base font-bold text-slate-900 dark:text-white">
                        {place.name}
                      </h2>
                      <p className="mt-1 flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                        <MapPin className="h-3 w-3 shrink-0" />
                        <span className="truncate">{place.city}</span>
                      </p>
                      <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                        {place.summary}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 dark:border-slate-800">
                    <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                      {place.durationMins !== undefined && (
                        <>
                          <Clock className="h-3.5 w-3.5" />
                          <span className="font-mono-num">{place.durationMins}m</span>
                        </>
                      )}
                      {place.entryCostInr !== undefined && (
                        <>
                          {place.durationMins !== undefined && <span aria-hidden="true">·</span>}
                          <span className="font-mono-num font-semibold text-slate-800 dark:text-slate-200">
                            {place.entryCostInr === 0
                              ? 'Free'
                              : formatMoney(place.entryCostInr, currency)}
                          </span>
                        </>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onAddToItinerary(place);
                      }}
                      className="inline-flex h-8 items-center gap-1 whitespace-nowrap rounded-lg bg-slate-900 px-2.5 text-xs font-semibold text-white transition-colors hover:bg-slate-800 dark:bg-teal-600 dark:hover:bg-teal-500"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      <span>Add to Trip</span>
                    </button>
                  </div>
                </article>
              );
            })
          )}
        </div>

        {/* Real Ola Maps Interactive Map */}
        <aside className="xl:col-span-5">
          <OlaPlacesMap
            places={filteredPlaces}
            selectedPlaceId={activePlace?.id ?? ''}
            destination={livePlaces ? searchDestination : activeDestination}
            theme={theme}
            onSelectPlace={(id) => handleSelectPlace(id, true)}
            onAddToItinerary={onAddToItinerary}
          />
        </aside>
      </div>
    </div>
  );
};
