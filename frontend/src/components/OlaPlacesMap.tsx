import React, { useEffect, useMemo, useRef, useState } from 'react';
import { OlaMaps } from 'olamaps-web-sdk';
import { AlertCircle, LocateFixed, MapPin, Plus, ZoomIn, ZoomOut } from 'lucide-react';
import { Place } from '../types/travel';

interface OlaPlacesMapProps {
  places: Place[];
  selectedPlaceId: string;
  destination: string;
  theme?: 'light' | 'dark';
  onSelectPlace: (placeId: string) => void;
  onAddToItinerary: (place: Place) => void;
}

interface ValidatedPlace {
  place: Place;
  lat: number;
  lng: number;
}

const OLA_STYLES = {
  dark: 'https://api.olamaps.io/tiles/vector/v1/styles/default-dark-standard/style.json',
  light: 'https://api.olamaps.io/tiles/vector/v1/styles/default-light-standard/style.json',
};

function parseValidCoords(place: Place): { lat: number; lng: number } | null {
  const lat = Number(place.coords.lat);
  const lng = Number(place.coords.lng);
  if (
    !Number.isFinite(lat) ||
    !Number.isFinite(lng) ||
    lat < -90 ||
    lat > 90 ||
    lng < -180 ||
    lng > 180 ||
    (lat === 0 && lng === 0)
  ) {
    return null;
  }
  return { lat, lng };
}

export const OlaPlacesMap: React.FC<OlaPlacesMapProps> = ({
  places,
  selectedPlaceId,
  destination,
  theme = 'dark',
  onSelectPlace,
  onAddToItinerary,
}) => {
  const apiKey = (import.meta.env.VITE_OLA_MAPS_API_KEY ?? '').trim();
  const containerRef = useRef<HTMLDivElement | null>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const olaRef = useRef<OlaMaps | null>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const mapRef = useRef<any>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const markersRef = useRef<Map<string, { marker: any; el: HTMLButtonElement }>>(new Map());
  const [mapError, setMapError] = useState<string | null>(null);
  const [mapReady, setMapReady] = useState(false);

  const validPlaces = useMemo<ValidatedPlace[]>(() => {
    const out: ValidatedPlace[] = [];
    for (const place of places) {
      const coords = parseValidCoords(place);
      if (coords) out.push({ place, lat: coords.lat, lng: coords.lng });
    }
    return out;
  }, [places]);

  const activeEntry =
    validPlaces.find((v) => v.place.id === selectedPlaceId) ??
    validPlaces[0] ??
    null;

  const fitAllMarkers = () => {
    const map = mapRef.current;
    if (!map || validPlaces.length === 0) return;
    if (validPlaces.length === 1) {
      map.easeTo({
        center: [validPlaces[0].lng, validPlaces[0].lat],
        zoom: 13,
        duration: 450,
      });
      return;
    }
    let minLng = Infinity;
    let maxLng = -Infinity;
    let minLat = Infinity;
    let maxLat = -Infinity;
    for (const v of validPlaces) {
      if (v.lng < minLng) minLng = v.lng;
      if (v.lng > maxLng) maxLng = v.lng;
      if (v.lat < minLat) minLat = v.lat;
      if (v.lat > maxLat) maxLat = v.lat;
    }
    map.fitBounds(
      [
        [minLng, minLat],
        [maxLng, maxLat],
      ],
      { padding: 48, maxZoom: 14, duration: 500 }
    );
  };

  useEffect(() => {
    if (!apiKey || !containerRef.current) return;
    let cancelled = false;
    setMapError(null);
    setMapReady(false);

    const initMap = async () => {
      try {
        const ola = new OlaMaps({ apiKey });
        olaRef.current = ola;
        const initialCenter: [number, number] = activeEntry
          ? [activeEntry.lng, activeEntry.lat]
          : [77.209, 28.6139];
        const map = await ola.init({
          style: theme === 'dark' ? OLA_STYLES.dark : OLA_STYLES.light,
          container: containerRef.current,
          center: initialCenter,
          zoom: 12,
        });
        if (cancelled) {
          map?.remove?.();
          return;
        }
        mapRef.current = map;
        map.on?.('load', () => {
          if (map.getLayer?.('3d_model_data')) {
            map.removeLayer('3d_model_data');
          }
        });
        map.on?.('error', (evt: { error?: { message?: string } }) => {
          const msg = evt?.error?.message;
          if (!msg) return;
          // Ola Maps hosted styles include a 3d_model_data layer whose source-layer
          // is absent in some tile regions; MapLibre emits this as a non-fatal warning.
          if (msg.includes('3d_model')) return;
          setMapError(`Ola Maps error: ${msg}`);
        });
        setMapReady(true);
      } catch (err) {
        if (!cancelled) {
          setMapError(
            err instanceof Error
              ? `Failed to initialize Ola Maps: ${err.message}`
              : 'Failed to initialize Ola Maps.'
          );
        }
      }
    };

    void initMap();

    return () => {
      cancelled = true;
      markersRef.current.forEach(({ marker }) => marker?.remove?.());
      markersRef.current.clear();
      mapRef.current?.remove?.();
      mapRef.current = null;
      olaRef.current = null;
      setMapReady(false);
    };
    // Re-init only when API key or theme changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiKey, theme]);

  // Synchronize markers whenever validPlaces or mapReady changes
  useEffect(() => {
    const map = mapRef.current;
    const ola = olaRef.current;
    if (!map || !ola || !mapReady) return;

    markersRef.current.forEach(({ marker }) => marker?.remove?.());
    markersRef.current.clear();

    validPlaces.forEach(({ place, lat, lng }, index) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('aria-label', place.name);
      btn.title = place.name;
      btn.textContent = String(index + 1);
      btn.className =
        'flex h-7 w-7 cursor-pointer items-center justify-center rounded-full border-2 text-[11px] font-bold shadow-md transition-transform duration-150';
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        onSelectPlace(place.id);
      });

      const marker = ola
        .addMarker({ element: btn, anchor: 'center' })
        .setLngLat([lng, lat])
        .addTo(map);
      markersRef.current.set(place.id, { marker, el: btn });
    });

    fitAllMarkers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [validPlaces, mapReady]);

  // Highlight selected marker and pan/focus map
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    markersRef.current.forEach(({ el }, id) => {
      const isSelected = id === activeEntry?.place.id;
      el.style.transform = isSelected ? 'scale(1.25)' : 'scale(1)';
      el.style.zIndex = isSelected ? '20' : '1';
      el.style.backgroundColor = isSelected ? '#0f766e' : '#0f172a';
      el.style.borderColor = isSelected ? '#5eead4' : '#cbd5e1';
      el.style.color = '#ffffff';
      el.style.boxShadow = isSelected
        ? '0 0 0 4px rgba(20, 184, 166, 0.35)'
        : '0 2px 6px rgba(0, 0, 0, 0.35)';
    });

    if (activeEntry) {
      map.easeTo?.({
        center: [activeEntry.lng, activeEntry.lat],
        zoom: Math.max(map.getZoom?.() ?? 12, 13),
        duration: 450,
      });
    }
  }, [activeEntry, mapReady]);

  return (
    <div className="sticky top-20 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
        <div>
          <h2 className="font-display text-sm font-bold text-slate-900 dark:text-white">
            Ola Maps · {destination}
          </h2>
          <p className="font-mono-num text-xs text-slate-500 dark:text-slate-400">
            {activeEntry
              ? `${activeEntry.lat.toFixed(4)}° N, ${activeEntry.lng.toFixed(4)}° E`
              : `${validPlaces.length} mapped locations`}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={!mapReady || validPlaces.length === 0}
            onClick={fitAllMarkers}
            aria-label="Fit all markers"
            title="Fit all markers"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <LocateFixed className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={!mapReady}
            onClick={() => mapRef.current?.zoomOut?.()}
            aria-label="Zoom out map"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={!mapReady}
            onClick={() => mapRef.current?.zoomIn?.()}
            aria-label="Zoom in map"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {!apiKey ? (
        <div className="flex h-80 flex-col items-center justify-center bg-slate-50 p-6 text-center dark:bg-slate-950">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-50 text-amber-600 dark:bg-amber-950/60 dark:text-amber-400">
            <AlertCircle className="h-5 w-5" />
          </span>
          <p className="mt-3 font-display text-sm font-bold text-slate-900 dark:text-white">
            Ola Maps API Key Required
          </p>
          <p className="mt-1.5 max-w-xs text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            Set <code className="rounded bg-slate-200 px-1 py-0.5 font-mono text-[11px] dark:bg-slate-800">VITE_OLA_MAPS_API_KEY</code> in{' '}
            <code className="rounded bg-slate-200 px-1 py-0.5 font-mono text-[11px] dark:bg-slate-800">frontend/.env</code>{' '}
            and restart the frontend dev server to render the interactive Ola Maps view.
          </p>
          <p className="mt-2 font-mono-num text-[11px] text-slate-500 dark:text-slate-400">
            {validPlaces.length} discovered place(s) with verified coordinates ready to plot.
          </p>
        </div>
      ) : (
        <div className="relative h-80 w-full bg-slate-100 dark:bg-slate-950">
          <div ref={containerRef} className="h-full w-full" />
          {mapError && (
            <div className="absolute inset-x-3 bottom-3 rounded-lg border border-rose-300 bg-rose-50/95 p-2.5 text-xs text-rose-800 dark:border-rose-900 dark:bg-rose-950/95 dark:text-rose-200">
              {mapError}
            </div>
          )}
        </div>
      )}

      {activeEntry && (
        <div className="border-t border-slate-200 p-4 dark:border-slate-800">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <span className="text-[11px] font-semibold text-teal-700 dark:text-teal-400">
                Selected Marker · {activeEntry.place.category}
              </span>
              <h3 className="truncate font-display text-sm font-bold text-slate-900 dark:text-white">
                {activeEntry.place.name}
              </h3>
              <p className="mt-0.5 flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                <MapPin className="h-3 w-3 shrink-0" />
                <span className="truncate">{activeEntry.place.city}</span>
              </p>
              {activeEntry.place.sourceAttribution && (
                <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
                  {activeEntry.place.sourceAttribution}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => onAddToItinerary(activeEntry.place)}
              className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg bg-teal-700 px-3 text-xs font-semibold text-white hover:bg-teal-800 dark:bg-teal-600 dark:hover:bg-teal-500"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Add</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
