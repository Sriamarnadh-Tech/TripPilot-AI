import React from 'react';
import { ArtMotif } from '../types/travel';

interface DestinationArtProps {
  motif: ArtMotif;
  className?: string;
}

const MOTIF_STYLES: Record<
  ArtMotif,
  { bg: string; accent: string; secondary: string }
> = {
  palace: {
    bg: 'from-amber-50 via-orange-50/70 to-rose-50 dark:from-slate-800 dark:via-slate-800/90 dark:to-amber-950/40',
    accent: '#D97706',
    secondary: '#9A3412',
  },
  fort: {
    bg: 'from-stone-100 via-amber-50/60 to-slate-100 dark:from-slate-800 dark:via-slate-900 dark:to-stone-900',
    accent: '#B45309',
    secondary: '#475569',
  },
  observatory: {
    bg: 'from-teal-50 via-cyan-50/70 to-stone-100 dark:from-slate-800 dark:via-slate-900 dark:to-teal-950/50',
    accent: '#0F766E',
    secondary: '#334155',
  },
  bazaar: {
    bg: 'from-rose-50 via-amber-50/60 to-orange-50 dark:from-slate-800 dark:via-slate-900 dark:to-rose-950/40',
    accent: '#BE123C',
    secondary: '#B45309',
  },
  lake: {
    bg: 'from-sky-50 via-cyan-50/60 to-slate-100 dark:from-slate-800 dark:via-slate-900 dark:to-sky-950/40',
    accent: '#0284C7',
    secondary: '#0F766E',
  },
  temple: {
    bg: 'from-emerald-50 via-teal-50/60 to-slate-100 dark:from-slate-800 dark:via-slate-900 dark:to-emerald-950/40',
    accent: '#059669',
    secondary: '#334155',
  },
};

export const DestinationArt: React.FC<DestinationArtProps> = ({
  motif,
  className = '',
}) => {
  const palette = MOTIF_STYLES[motif];

  return (
    <div
      className={`relative overflow-hidden bg-gradient-to-br ${palette.bg} ${className}`}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 240 140"
        className="h-full w-full"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        preserveAspectRatio="xMidYMid slice"
      >
        <defs>
          <pattern
            id={`grid-${motif}`}
            width="20"
            height="20"
            patternUnits="userSpaceOnUse"
          >
            <path
              d="M 20 0 L 0 0 0 20"
              stroke="currentColor"
              strokeOpacity="0.06"
              strokeWidth="0.75"
            />
          </pattern>
        </defs>
        <rect width="240" height="140" fill={`url(#grid-${motif})`} />

        {motif === 'palace' && (
          <g stroke={palette.accent} strokeWidth="1.5" strokeLinecap="round">
            <circle cx="195" cy="34" r="14" fill={palette.accent} fillOpacity="0.14" stroke="none" />
            <path d="M24 116 H216" stroke={palette.secondary} strokeOpacity="0.35" />
            <path d="M52 116 V74 H188 V116" fill={palette.accent} fillOpacity="0.08" />
            <path d="M76 74 V52 Q98 32 120 52 Q142 32 164 52 V74" fill={palette.accent} fillOpacity="0.12" />
            <path d="M104 116 V90 Q120 78 136 90 V116" stroke={palette.secondary} />
            <path d="M66 98 H78 M162 98 H174 M90 64 H100 M140 64 H150" />
            <path d="M120 26 V38" />
          </g>
        )}

        {motif === 'fort' && (
          <g stroke={palette.accent} strokeWidth="1.5" strokeLinecap="round">
            <path d="M18 118 Q72 86 124 94 T224 112" stroke={palette.secondary} strokeOpacity="0.3" fill={palette.secondary} fillOpacity="0.05" />
            <path d="M56 96 V58 H70 V66 H84 V58 H98 V66 H112 V54 H142 V66 H156 V58 H170 V96 Z" fill={palette.accent} fillOpacity="0.11" />
            <path d="M118 96 V76 Q127 68 136 76 V96" stroke={palette.secondary} />
            <circle cx="48" cy="34" r="12" fill={palette.accent} fillOpacity="0.14" stroke="none" />
          </g>
        )}

        {motif === 'observatory' && (
          <g stroke={palette.accent} strokeWidth="1.5" strokeLinecap="round">
            <circle cx="120" cy="72" r="42" strokeOpacity="0.18" strokeDasharray="3 3" />
            <path d="M40 114 H200" stroke={palette.secondary} strokeOpacity="0.35" />
            <path d="M68 114 L138 34 L152 114 Z" fill={palette.accent} fillOpacity="0.12" />
            <path d="M98 114 A 34 34 0 0 1 166 114" stroke={palette.secondary} />
            <line x1="138" y1="34" x2="178" y2="62" strokeOpacity="0.5" />
          </g>
        )}

        {motif === 'bazaar' && (
          <g stroke={palette.accent} strokeWidth="1.5" strokeLinecap="round">
            <path d="M24 116 H216" stroke={palette.secondary} strokeOpacity="0.35" />
            <path d="M42 56 L66 38 L90 56 L114 38 L138 56 L162 38 L186 56 L204 44" fill={palette.accent} fillOpacity="0.1" />
            <path d="M50 56 V116 M114 56 V116 M178 56 V116" stroke={palette.secondary} strokeOpacity="0.45" />
            <circle cx="82" cy="84" r="10" fill={palette.accent} fillOpacity="0.14" />
            <circle cx="146" cy="84" r="10" fill={palette.secondary} fillOpacity="0.12" />
          </g>
        )}

        {motif === 'lake' && (
          <g stroke={palette.accent} strokeWidth="1.5" strokeLinecap="round">
            <path d="M22 92 Q70 84 120 92 T218 92" strokeOpacity="0.4" />
            <path d="M36 104 Q84 98 134 104 T206 104" strokeOpacity="0.28" />
            <path d="M78 88 V62 H162 V88" fill={palette.accent} fillOpacity="0.12" />
            <path d="M96 62 V46 L120 36 L144 46 V62" fill={palette.accent} fillOpacity="0.16" />
            <circle cx="186" cy="34" r="11" fill={palette.accent} fillOpacity="0.15" stroke="none" />
          </g>
        )}

        {motif === 'temple' && (
          <g stroke={palette.accent} strokeWidth="1.5" strokeLinecap="round">
            <path d="M28 116 H212" stroke={palette.secondary} strokeOpacity="0.35" />
            <path d="M74 116 V74 M166 116 V74" strokeWidth="2" />
            <path d="M56 74 Q120 58 184 74" strokeWidth="2" />
            <path d="M68 56 Q120 44 172 56" strokeWidth="2" />
            <path d="M104 116 V92 H136 V116" fill={palette.accent} fillOpacity="0.12" />
          </g>
        )}
      </svg>
    </div>
  );
};
