/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useMemo, useState } from 'react';
import {
  api,
  ApiError,
  BackendItineraryOut,
  BackendRepairProposal,
  BackendRevisionItem,
  BackendTripOut,
  clearTokens,
  getAccessToken,
} from './api/client';
import { AuthModal } from './components/AuthModal';
import { Navbar } from './components/Navbar';
import { ShareModal } from './components/ShareModal';
import { Sidebar } from './components/Sidebar';
import { ToastContainer } from './components/ToastContainer';
import { UserProfileModal } from './components/UserProfileModal';
import { WishlistModal } from './components/WishlistModal';
import { AiTravelLabsView } from './components/views/AiTravelLabsView';
import { DashboardView } from './components/views/DashboardView';
import { DecisionGuideView } from './components/views/DecisionGuideView';
import { DiscoverPlacesView } from './components/views/DiscoverPlacesView';
import { ItineraryChangesView } from './components/views/ItineraryChangesView';
import { ItineraryPlannerView } from './components/views/ItineraryPlannerView';
import { PlanTripView } from './components/views/PlanTripView';
import { TravelAlertsView } from './components/views/TravelAlertsView';
import {
  DECISION_OPTIONS,
  DEFAULT_USER,
  DISCOVER_PLACES,
  INITIAL_TRIPS,
} from './data/travelData';
import {
  ActivityItem,
  CurrencyCode,
  DecisionOption,
  DisruptionAuditEntry,
  DisruptionSubmission,
  DisruptionVerdict,
  Place,
  TabId,
  ToastMessage,
  Trip,
  UserProfile,
} from './types/travel';

const STORAGE_KEYS = {
  theme: 'trippilot_theme_v2',
  currency: 'trippilot_currency_v2',
  trips: 'trippilot_trips_v2',
  activeTripId: 'trippilot_active_trip_v2',
  wishlist: 'trippilot_wishlist_v2',
  unlocked: 'trippilot_unlocked_v2',
  user: 'trippilot_user_v2',
};

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function mapBackendCategory(cat?: string): ActivityItem['category'] {
  const c = (cat ?? '').toLowerCase();
  if (c.includes('food') || c.includes('culinary') || c.includes('dining')) return 'Culinary';
  if (c.includes('nature') || c.includes('park') || c.includes('garden')) return 'Nature';
  if (c.includes('shop') || c.includes('market') || c.includes('bazaar')) return 'Markets';
  return 'Heritage';
}

function mapBackendPace(style?: string): Trip['pace'] {
  if (style === 'budget_friendly' || style === 'relaxed') return 'Relaxed';
  if (style === 'comfort' || style === 'fast_paced') return 'Fast-Paced';
  return 'Balanced';
}

function mapFrontendPace(pace: Trip['pace']): 'budget_friendly' | 'balanced' | 'comfort' {
  if (pace === 'Relaxed') return 'budget_friendly';
  if (pace === 'Fast-Paced') return 'comfort';
  return 'balanced';
}

function mapBackendTripToFrontend(
  bt: BackendTripOut,
  itinerary?: BackendItineraryOut | null,
  backendRevisions?: BackendRevisionItem[],
  backendRepairs?: BackendRepairProposal[]
): Trip {
  const days = (itinerary?.days ?? []).map((d) => ({
    dayNumber: d.day_number,
    title: d.theme || `Day ${d.day_number} in ${bt.destination}`,
    dateLabel: d.date || `Day ${d.day_number}`,
    activities: (d.activities ?? []).map((a, idx) => ({
      id: a.id || `act-${bt.id}-${d.day_number}-${idx}`,
      time: a.start_time || '09:30',
      title: a.title,
      location: a.location_name || bt.destination,
      category: mapBackendCategory(a.category),
      durationMins: a.duration_minutes ?? 90,
      costInr: Math.round(Number(a.estimated_cost ?? 0)),
      notes: a.notes || '',
      completed: false,
      motif: 'palace' as const,
    })),
  }));

  const statusMap: Record<string, Trip['status']> = {
    active: 'Active',
    draft: 'Draft',
    archived: 'Archived',
  };

  const revisions = (backendRevisions ?? []).map((r) => ({
    id: `rev-${bt.id}-${r.revision_number}`,
    revision: r.revision_number,
    timestamp: new Date(r.committed_at).toLocaleString(),
    summary: `${r.action.replace(/_/g, ' ')} (v${r.revision_number})`,
    reason: r.reason,
    before: `Revision v${Math.max(0, r.revision_number - 1)}`,
    after: `Revision v${r.revision_number}`,
    budgetDeltaInr: 0,
  }));

  const disruptions: DisruptionAuditEntry[] = (backendRepairs ?? []).map((p) => ({
    id: `rep-${p.id}`,
    proposalId: p.id,
    disruptionType: 'Weather (Storm / Heavy Rain)',
    targetDay: Number((p.changes?.[0] as Record<string, unknown> | undefined)?.day_number ?? 1),
    activityIndex: Number((p.changes?.[0] as Record<string, unknown> | undefined)?.activity_index ?? 0),
    primarySource: 'Backend Repair Engine',
    confidence: 0.85,
    reliability: 0.85,
    claimStatement: p.explanation || `Repair proposal (${p.changed_activity_count} change(s))`,
    corroboratingSources: '',
    conflictingClaims: '',
    timestamp: p.created_at ? new Date(p.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : 'Recent',
    verdict: 'Verified Advisory',
    trustScore: 0.85,
    recommendedAction: p.explanation || `Proposed revision v${p.proposed_revision_number} (${p.changed_activity_count} change(s))`,
    applied: p.status === 'accepted',
  }));

  return {
    id: bt.id,
    destination: bt.destination,
    country: bt.destination_resolved?.split(',').pop()?.trim() || 'India',
    budgetInr: Math.round(Number(bt.budget)),
    travelers: bt.travelers,
    pace: mapBackendPace(bt.preferences?.travel_style),
    status: statusMap[bt.status?.toLowerCase()] ?? 'Active',
    revision: bt.current_revision_number ?? 1,
    createdAt: bt.created_at.slice(0, 10),
    startDate: bt.start_date,
    endDate: bt.end_date,
    interests: bt.preferences?.interests ?? ['history', 'food'],
    days,
    revisions,
    disruptions,
  };
}

export default function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = localStorage.getItem(STORAGE_KEYS.theme);
    return saved === 'dark' ? 'dark' : 'light';
  });

  const [currency, setCurrency] = useState<CurrencyCode>(() => {
    const saved = localStorage.getItem(STORAGE_KEYS.currency);
    return saved === 'USD' || saved === 'EUR' ? saved : 'INR';
  });

  const [trips, setTrips] = useState<Trip[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEYS.trips);
      if (saved) {
        const parsed = JSON.parse(saved) as Trip[];
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch {
      // Fallback to default trips
    }
    return INITIAL_TRIPS;
  });

  const [activeTripId, setActiveTripId] = useState<string>(() => {
    return localStorage.getItem(STORAGE_KEYS.activeTripId) || INITIAL_TRIPS[0].id;
  });

  const [wishlistIds, setWishlistIds] = useState<string[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEYS.wishlist);
      if (saved) {
        const parsed = JSON.parse(saved) as string[];
        if (Array.isArray(parsed)) return parsed;
      }
    } catch {
      // Fallback to empty wishlist
    }
    return [];
  });

  const [isUnlocked, setIsUnlocked] = useState<boolean>(() => {
    return localStorage.getItem(STORAGE_KEYS.unlocked) === 'true';
  });

  const [user, setUser] = useState<UserProfile>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEYS.user);
      if (saved) return JSON.parse(saved) as UserProfile;
    } catch {
      // Fallback to default user
    }
    return DEFAULT_USER;
  });

  const [activeTab, setActiveTab] = useState<TabId>('dashboard');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [profileModalOpen, setProfileModalOpen] = useState(false);
  const [wishlistModalOpen, setWishlistModalOpen] = useState(false);
  const [shareModalOpen, setShareModalOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    localStorage.setItem(STORAGE_KEYS.theme, theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.currency, currency);
  }, [currency]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.trips, JSON.stringify(trips));
  }, [trips]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.activeTripId, activeTripId);
  }, [activeTripId]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.wishlist, JSON.stringify(wishlistIds));
  }, [wishlistIds]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.unlocked, String(isUnlocked));
  }, [isUnlocked]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.user, JSON.stringify(user));
  }, [user]);

  const pushToast = (
    title: string,
    description?: string,
    variant: ToastMessage['variant'] = 'info'
  ) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, title, description, variant }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3600);
  };

  const activeTrip = useMemo(
    () => trips.find((t) => t.id === activeTripId) ?? trips[0] ?? null,
    [trips, activeTripId]
  );

  const wishlistPlaces = useMemo(
    () => DISCOVER_PLACES.filter((p) => wishlistIds.includes(p.id)),
    [wishlistIds]
  );

  const unresolvedAlertsCount = useMemo(
    () =>
      (activeTrip?.disruptions ?? []).filter(
        (d) => !d.applied && d.verdict !== 'Unverified Rumor'
      ).length,
    [activeTrip]
  );

  const requireUnlock = (actionLabel: string): boolean => {
    if (isUnlocked) return true;
    setAuthModalOpen(true);
    pushToast(
      'Sign in or continue as guest',
      `Unlock the workspace to ${actionLabel}.`,
      'warning'
    );
    return false;
  };

  const syncTripsFromBackend = async () => {
    if (!getAccessToken()) return;
    try {
      const backendTrips = await api.listTrips();
      if (backendTrips.length === 0) {
        setTrips([]);
        setActiveTripId('');
        return;
      }
      const hydrated = await Promise.all(
        backendTrips.map(async (bt) => {
          const [itin, revs, reps] = await Promise.all([
            api.getCurrentItinerary(bt.id).catch(() => null),
            api.listRevisions(bt.id).catch(() => ({ revisions: [] })),
            api.listRepairs(bt.id).catch(() => ({ proposals: [] })),
          ]);
          return mapBackendTripToFrontend(bt, itin, revs.revisions, reps.proposals);
        })
      );
      setTrips(hydrated);
      setActiveTripId((prev) =>
        hydrated.some((t) => t.id === prev) ? prev : hydrated[0].id
      );
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Could not sync trips from backend.';
      pushToast('Backend sync error', msg, 'error');
    }
  };

  useEffect(() => {
    if (!getAccessToken()) return;
    api
      .getMe()
      .then((profile) => {
        setUser((prev) => ({
          ...prev,
          name: profile.full_name || profile.email.split('@')[0],
          email: profile.email,
          role: 'Member',
        }));
        setIsUnlocked(true);
        return syncTripsFromBackend();
      })
      .catch(() => {
        clearTokens();
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUnlockGuest = () => {
    setIsUnlocked(true);
    setAuthModalOpen(false);
    pushToast('Guest session unlocked', 'Full planning tools are now active.', 'success');
  };

  const handleSignIn = (name: string, email: string) => {
    setUser((prev) => ({ ...prev, name, email, role: 'Member' }));
    setIsUnlocked(true);
    setAuthModalOpen(false);
    void syncTripsFromBackend();
    pushToast(`Welcome, ${name}`, 'Your workspace preferences are synced.', 'success');
  };

  const handleSignOut = () => {
    void api.logout();
    setIsUnlocked(false);
    setProfileModalOpen(false);
    setUser(DEFAULT_USER);
    pushToast('Session locked', 'Continue as guest or sign back in anytime.');
  };

  const handleCreateTrip = async (newTrip: Trip) => {
    if (!requireUnlock('create a new trip')) return;
    if (user.role === 'Member' && getAccessToken()) {
      try {
        const endDate =
          newTrip.endDate ||
          new Date(
            new Date(newTrip.startDate).getTime() +
              Math.max(0, newTrip.days.length - 1) * 86400000
          )
            .toISOString()
            .slice(0, 10);
        const validInterests = new Set([
          'nature',
          'adventure',
          'history',
          'food',
          'shopping',
          'relaxation',
        ]);
        const mappedInterests = newTrip.interests
          .map((i) => i.toLowerCase())
          .filter((i) => validInterests.has(i));
        const created = await api.createTrip({
          destination: newTrip.destination,
          start_date: newTrip.startDate,
          end_date: endDate,
          budget: Math.max(1000, newTrip.budgetInr),
          currency,
          travelers: newTrip.travelers,
          preferences: {
            interests: mappedInterests.length > 0 ? mappedInterests : ['history', 'food'],
            travel_style: mapFrontendPace(newTrip.pace),
            daily_start_time: '09:00',
            daily_end_time: '20:00',
            accessibility_required: false,
          },
        });
        const [itin, revs] = await Promise.all([
          api.getCurrentItinerary(created.id).catch(() => null),
          api.listRevisions(created.id).catch(() => ({ revisions: [] })),
        ]);
        const mapped = mapBackendTripToFrontend(created, itin, revs.revisions);
        setTrips((prev) => [mapped, ...prev]);
        setActiveTripId(mapped.id);
        setActiveTab('planner');
        pushToast(
          `Itinerary ready for ${mapped.destination}`,
          `${mapped.days.length} days synced with PostgreSQL.`,
          'success'
        );
        return;
      } catch (err) {
        const msg = err instanceof ApiError ? err.message : 'Failed to create trip on backend.';
        pushToast('Trip creation failed', msg, 'error');
        return;
      }
    }
    setTrips((prev) => [newTrip, ...prev]);
    setActiveTripId(newTrip.id);
    setActiveTab('planner');
    pushToast(
      `Itinerary ready for ${newTrip.destination}`,
      `${newTrip.days.length} days compiled (${newTrip.id}).`,
      'success'
    );
  };

  const handleDuplicateTrip = (tripId: string) => {
    if (!requireUnlock('duplicate a trip')) return;
    const source = trips.find((t) => t.id === tripId);
    if (!source) return;
    const copy: Trip = {
      ...source,
      id: `TP-${Math.floor(1000 + Math.random() * 8999)}`,
      destination: `${source.destination} (Copy)`,
      status: 'Draft',
      revision: 1,
      createdAt: new Date().toISOString().slice(0, 10),
    };
    setTrips((prev) => [copy, ...prev]);
    pushToast('Trip duplicated', `Created draft ${copy.id}.`, 'success');
  };

  const handleDeleteTrip = (tripId: string) => {
    if (!requireUnlock('delete a trip')) return;
    const target = trips.find((t) => t.id === tripId);
    if (user.role === 'Member' && getAccessToken() && UUID_RE.test(tripId)) {
      void api.deleteTrip(tripId).catch(() => undefined);
    }
    setTrips((prev) => prev.filter((t) => t.id !== tripId));
    if (activeTripId === tripId) {
      const next = trips.find((t) => t.id !== tripId);
      setActiveTripId(next?.id ?? '');
    }
    pushToast(
      'Trip removed',
      target ? `${target.destination} (${target.id}) deleted.` : undefined
    );
  };

  const handleToggleWishlist = (place: Place) => {
    if (!requireUnlock('save places to your wishlist')) return;
    const exists = wishlistIds.includes(place.id);
    setWishlistIds((prev) =>
      exists ? prev.filter((id) => id !== place.id) : [...prev, place.id]
    );
    pushToast(
      exists ? 'Removed from wishlist' : 'Saved to wishlist',
      place.name,
      exists ? 'info' : 'success'
    );
  };

  const persistItineraryToBackend = async (
    trip: Trip,
    updatedDays: Trip['days'],
    reason: string
  ) => {
    if (user.role !== 'Member' || !getAccessToken() || !UUID_RE.test(trip.id)) {
      return;
    }
    try {
      const startMs = new Date(trip.startDate).getTime();
      const payloadDays = updatedDays.map((day) => {
        const dayDate = Number.isNaN(startMs)
          ? trip.startDate
          : new Date(startMs + (day.dayNumber - 1) * 86400000).toISOString().slice(0, 10);
        return {
          day_number: day.dayNumber,
          date: dayDate,
          destination: trip.destination,
          activities: day.activities.map((a) => ({
            day_number: day.dayNumber,
            date: dayDate,
            start_time: a.time.slice(0, 5),
            duration_minutes: Math.max(15, a.durationMins),
            title: a.title,
            category: a.category.toLowerCase(),
            estimated_cost: Math.max(0, a.costInr),
            is_real_place: false,
            planning_note: a.notes || null,
          })),
        };
      });
      await api.updateItinerary(trip.id, { days: payloadDays, reason });
      await syncTripsFromBackend();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Failed to save itinerary changes.';
      pushToast('Save failed', msg, 'error');
    }
  };

  const handleAddPlaceToItinerary = (place: Place) => {
    if (!requireUnlock('add stops to your itinerary')) return;
    if (!activeTrip) {
      setActiveTab('create');
      pushToast('Create a trip first', 'Start a trip to schedule stops.', 'warning');
      return;
    }

    const newActivity: ActivityItem = {
      id: `act-${Date.now()}`,
      time: place.bestTime.split('–')[0].trim().slice(0, 5) || '14:00',
      title: place.name,
      location: place.city,
      category: place.category,
      durationMins: place.durationMins,
      costInr: place.entryCostInr,
      notes: place.summary,
      completed: false,
      motif: place.motif,
    };

    const updatedDays = activeTrip.days.map((day, idx) =>
      idx === 0 ? { ...day, activities: [...day.activities, newActivity] } : day
    );

    setTrips((prev) =>
      prev.map((trip) => {
        if (trip.id !== activeTrip.id) return trip;
        const nextRev = trip.revision + 1;
        return {
          ...trip,
          revision: nextRev,
          days: updatedDays,
          revisions: [
            ...trip.revisions,
            {
              id: `rev-${Date.now()}`,
              revision: nextRev,
              timestamp: 'Just now',
              summary: `Added ${place.name} to Day 1`,
              reason: 'User added stop from Discover Places.',
              before: `${trip.days[0]?.activities.length ?? 0} Day 1 stops`,
              after: `${(trip.days[0]?.activities.length ?? 0) + 1} Day 1 stops`,
              budgetDeltaInr: place.entryCostInr,
            },
          ],
        };
      })
    );

    void persistItineraryToBackend(activeTrip, updatedDays, `Added ${place.name} to Day 1`);

    pushToast(
      'Added to Day 1 schedule',
      `${place.name} scheduled in ${activeTrip.destination}.`,
      'success'
    );
  };

  const handleToggleActivityComplete = (dayNumber: number, activityId: string) => {
    if (!activeTrip) return;
    setTrips((prev) =>
      prev.map((trip) =>
        trip.id !== activeTrip.id
          ? trip
          : {
              ...trip,
              days: trip.days.map((day) =>
                day.dayNumber !== dayNumber
                  ? day
                  : {
                      ...day,
                      activities: day.activities.map((act) =>
                        act.id === activityId
                          ? { ...act, completed: !act.completed }
                          : act
                      ),
                    }
              ),
            }
      )
    );
  };

  const handleMoveActivity = (
    dayNumber: number,
    index: number,
    direction: 'up' | 'down'
  ) => {
    if (!requireUnlock('reorder itinerary stops') || !activeTrip) return;
    const updatedDays = activeTrip.days.map((day) => {
      if (day.dayNumber !== dayNumber) return day;
      const targetIdx = direction === 'up' ? index - 1 : index + 1;
      if (targetIdx < 0 || targetIdx >= day.activities.length) return day;
      const copy = [...day.activities];
      [copy[index], copy[targetIdx]] = [copy[targetIdx], copy[index]];
      return { ...day, activities: copy };
    });
    setTrips((prev) =>
      prev.map((trip) =>
        trip.id !== activeTrip.id ? trip : { ...trip, days: updatedDays }
      )
    );
    void persistItineraryToBackend(activeTrip, updatedDays, `Reordered Day ${dayNumber} stops`);
  };

  const handleRemoveActivity = (dayNumber: number, activityId: string) => {
    if (!requireUnlock('remove itinerary stops') || !activeTrip) return;
    const updatedDays = activeTrip.days.map((day) =>
      day.dayNumber !== dayNumber
        ? day
        : {
            ...day,
            activities: day.activities.filter((a) => a.id !== activityId),
          }
    );
    setTrips((prev) =>
      prev.map((trip) =>
        trip.id !== activeTrip.id ? trip : { ...trip, days: updatedDays }
      )
    );
    void persistItineraryToBackend(activeTrip, updatedDays, `Removed stop from Day ${dayNumber}`);
    pushToast('Stop removed from itinerary');
  };

  const handleAddCustomActivity = (dayNumber: number, activity: ActivityItem) => {
    if (!requireUnlock('add custom stops') || !activeTrip) return;
    const updatedDays = activeTrip.days.map((day) =>
      day.dayNumber !== dayNumber
        ? day
        : { ...day, activities: [...day.activities, activity] }
    );
    setTrips((prev) =>
      prev.map((trip) => {
        if (trip.id !== activeTrip.id) return trip;
        const nextRev = trip.revision + 1;
        return {
          ...trip,
          revision: nextRev,
          days: updatedDays,
          revisions: [
            ...trip.revisions,
            {
              id: `rev-${Date.now()}`,
              revision: nextRev,
              timestamp: 'Just now',
              summary: `Added custom stop: ${activity.title}`,
              reason: `Manual addition to Day ${dayNumber} (${activity.time}).`,
              before: 'Previous schedule',
              after: `Includes ${activity.title}`,
              budgetDeltaInr: activity.costInr,
            },
          ],
        };
      })
    );
    void persistItineraryToBackend(activeTrip, updatedDays, `Added custom stop: ${activity.title}`);
    pushToast('Custom stop added', `${activity.title} on Day ${dayNumber}.`, 'success');
  };

  const handleSubmitDisruption = async (payload: DisruptionSubmission) => {
    if (!requireUnlock('process travel disruptions')) return;
    if (!activeTrip) return;

    if (user.role === 'Member' && getAccessToken() && UUID_RE.test(activeTrip.id)) {
      try {
        const typeMap: Record<DisruptionSubmission['disruptionType'], string> = {
          'Weather (Storm / Heavy Rain)': 'weather',
          'Transport / Road Closure': 'transport',
          'Venue Closure / Crowd Control': 'closure',
          'Safety / Police Advisory': 'other',
        };
        const res = await api.submitDisruption(activeTrip.id, {
          report: {
            disruption_type: typeMap[payload.disruptionType] ?? 'other',
            affected_day: payload.targetDay,
            affected_activity_index: payload.activityIndex,
            source: payload.primarySource,
            observed_at: new Date().toISOString(),
            confidence: payload.confidence,
            source_reliability: payload.reliability,
            location_relevance: 1.0,
            claim: payload.claimStatement,
            corroborating_sources: payload.corroboratingSources
              ? payload.corroboratingSources.split(',').map((s) => s.trim()).filter(Boolean)
              : [],
            conflicting_claims: payload.conflictingClaims
              ? payload.conflictingClaims.split(',').map((s) => s.trim()).filter(Boolean)
              : [],
          },
        });
        const decision = (res.decision || '').toLowerCase();
        const score = Number(res.decision_result?.evidence_score ?? payload.confidence);
        let verdict: DisruptionVerdict = 'Unverified Rumor';
        if (decision === 'repair' || decision === 'warn') {
          verdict = 'Verified Advisory';
        } else if (decision === 'verify') {
          verdict = 'Conflicting Evidence';
        }
        const newEntry: DisruptionAuditEntry = {
          ...payload,
          id: res.repair_proposal_id ? `rep-${res.repair_proposal_id}` : `aud-${Date.now()}`,
          proposalId: res.repair_proposal_id ?? undefined,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          verdict,
          trustScore: Number(score.toFixed(2)),
          recommendedAction:
            res.explanation ||
            res.decision_result?.explanation ||
            `Backend decision: ${res.decision} (status: ${res.status})`,
          applied: false,
        };
        setTrips((prev) =>
          prev.map((trip) =>
            trip.id !== activeTrip.id
              ? trip
              : { ...trip, disruptions: [newEntry, ...(trip.disruptions ?? [])] }
          )
        );
        pushToast(
          `Disruption processed: ${res.decision.toUpperCase()}`,
          res.repair_proposal_id
            ? `Repair proposal created (${Math.round(score * 100)}% evidence score).`
            : `Decision recorded (${Math.round(score * 100)}% evidence score).`,
          verdict === 'Verified Advisory' ? 'warning' : 'info'
        );
        return;
      } catch (err) {
        const msg = err instanceof ApiError ? err.message : 'Disruption workflow failed.';
        pushToast('Disruption processing failed', msg, 'error');
        return;
      }
    }

    const hasCorroboration = payload.corroboratingSources.trim().length > 0;
    const hasConflict = payload.conflictingClaims.trim().length > 0;
    const rawScore =
      payload.confidence * 0.45 +
      payload.reliability * 0.45 +
      (hasCorroboration ? 0.1 : 0) -
      (hasConflict ? 0.2 : 0);
    const trustScore = Math.max(0.05, Math.min(0.99, Number(rawScore.toFixed(2))));

    let verdict: DisruptionVerdict = 'Unverified Rumor';
    let recommendedAction =
      'Hold itinerary unchanged and continue monitoring official venue feeds.';

    if (hasConflict && trustScore >= 0.4) {
      verdict = 'Conflicting Evidence';
      recommendedAction =
        'Keep stop tentative with a 20-minute indoor backup option nearby until city authorities reconcile conflicting notices.';
    } else if (trustScore >= 0.7) {
      verdict = 'Verified Advisory';
      recommendedAction = `Shift Day ${payload.targetDay} Activity #${payload.activityIndex} to an indoor sheltered venue or reschedule to a clear window.`;
    }

    const newEntry: DisruptionAuditEntry = {
      ...payload,
      id: `aud-${Date.now()}`,
      timestamp: new Date().toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      }),
      verdict,
      trustScore,
      recommendedAction,
      applied: false,
    };

    setTrips((prev) =>
      prev.map((trip) =>
        trip.id !== activeTrip.id
          ? trip
          : {
              ...trip,
              disruptions: [...(trip.disruptions ?? []), newEntry],
            }
      )
    );

    pushToast(
      `Advisory evaluated: ${verdict}`,
      `Trust score ${Math.round(trustScore * 100)}% recorded in Audit Trail.`,
      verdict === 'Verified Advisory'
        ? 'warning'
        : verdict === 'Conflicting Evidence'
        ? 'info'
        : 'success'
    );
  };

  const handleApplyDisruptionAdaptation = async (auditId: string) => {
    if (!requireUnlock('adapt itinerary from audit trail') || !activeTrip) return;
    const audit = (activeTrip.disruptions ?? []).find((d) => d.id === auditId);
    if (!audit) return;

    if (user.role === 'Member' && getAccessToken() && UUID_RE.test(activeTrip.id) && audit.proposalId) {
      try {
        const res = await api.acceptRepair(activeTrip.id, audit.proposalId, activeTrip.revision);
        await syncTripsFromBackend();
        pushToast('Repair proposal accepted', res.message, 'success');
        return;
      } catch (err) {
        const msg = err instanceof ApiError ? err.message : 'Could not accept repair proposal.';
        pushToast('Repair failed', msg, 'error');
        return;
      }
    }

    setTrips((prev) =>
      prev.map((trip) => {
        if (trip.id !== activeTrip.id) return trip;
        const nextRev = trip.revision + 1;
        const targetDayObj = trip.days.find((d) => d.dayNumber === audit.targetDay);
        const targetAct = targetDayObj?.activities[audit.activityIndex];

        const updatedDays = trip.days.map((day) => {
          if (day.dayNumber !== audit.targetDay) return day;
          return {
            ...day,
            activities: day.activities.map((act, idx) => {
              if (idx !== audit.activityIndex) return act;
              return {
                ...act,
                time: '15:30',
                notes: `Adapted for ${audit.disruptionType}: ${audit.recommendedAction}`,
              };
            }),
          };
        });

        return {
          ...trip,
          revision: nextRev,
          days: updatedDays,
          disruptions: (trip.disruptions ?? []).map((d) =>
            d.id === auditId ? { ...d, applied: true } : d
          ),
          revisions: [
            ...trip.revisions,
            {
              id: `rev-${Date.now()}`,
              revision: nextRev,
              timestamp: 'Just now',
              summary: `Adapted Day ${audit.targetDay} (${targetAct?.title ?? 'Stop'}) for ${audit.disruptionType}`,
              reason: audit.claimStatement,
              before: targetAct ? `${targetAct.time} ${targetAct.title}` : 'Original slot',
              after: audit.recommendedAction,
              budgetDeltaInr: 0,
            },
          ],
        };
      })
    );

    pushToast(
      'Itinerary adapted',
      'Revision logged in Itinerary Changes.',
      'success'
    );
  };

  const handleApplyDecision = (option: DecisionOption) => {
    if (!requireUnlock('apply decision choices')) return;
    if (activeTrip) {
      setTrips((prev) =>
        prev.map((trip) => {
          if (trip.id !== activeTrip.id) return trip;
          const nextRev = trip.revision + 1;
          return {
            ...trip,
            revision: nextRev,
            revisions: [
              ...trip.revisions,
              {
                id: `rev-${Date.now()}`,
                revision: nextRev,
                timestamp: 'Just now',
                summary: `Selected ${option.title} (${option.topic})`,
                reason: option.timeImpact,
                before: 'Default trip logistics',
                after: option.title,
                budgetDeltaInr: 0,
              },
            ],
          };
        })
      );
    }
    pushToast('Choice applied', `${option.title} saved to trip plan.`, 'success');
  };

  return (
    <div className="flex min-h-screen bg-stone-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        unresolvedAlertsCount={unresolvedAlertsCount}
        isUnlocked={isUnlocked}
        user={user}
        onOpenAuth={() => setAuthModalOpen(true)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Navbar
          activeTab={activeTab}
          activeDestination={activeTrip?.destination ?? ''}
          theme={theme}
          onToggleTheme={() =>
            setTheme((t) => (t === 'light' ? 'dark' : 'light'))
          }
          isUnlocked={isUnlocked}
          user={user}
          onOpenAuth={() => setAuthModalOpen(true)}
          onOpenProfile={() => setProfileModalOpen(true)}
          onToggleMobileMenu={() => setMobileMenuOpen(true)}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">
          {activeTab === 'dashboard' && (
            <DashboardView
              trips={trips}
              activeTrip={activeTrip}
              currency={currency}
              wishlistCount={wishlistIds.length}
              isUnlocked={isUnlocked}
              onUnlockGuest={handleUnlockGuest}
              onOpenAuth={() => setAuthModalOpen(true)}
              onNavigate={setActiveTab}
              onSelectTrip={setActiveTripId}
              onDuplicateTrip={handleDuplicateTrip}
              onDeleteTrip={handleDeleteTrip}
              onOpenWishlist={() => setWishlistModalOpen(true)}
              onRefreshTrips={() => {
                if (user.role === 'Member' && getAccessToken()) {
                  void syncTripsFromBackend();
                }
                pushToast('Trips refreshed', `${trips.length} stored trips loaded.`);
              }}
            />
          )}

          {activeTab === 'create' && (
            <PlanTripView
              currency={currency}
              defaultPace={user.preferredPace}
              onCreateTrip={handleCreateTrip}
            />
          )}

          {activeTab === 'places' && (
            <DiscoverPlacesView
              places={DISCOVER_PLACES}
              activeDestination={activeTrip?.destination ?? 'Jaipur'}
              isAuthenticated={user.role === 'Member' && Boolean(getAccessToken())}
              wishlistIds={wishlistIds}
              currency={currency}
              onToggleWishlist={handleToggleWishlist}
              onAddToItinerary={handleAddPlaceToItinerary}
            />
          )}

          {activeTab === 'planner' && (
            <ItineraryPlannerView
              trip={activeTrip}
              currency={currency}
              onToggleComplete={handleToggleActivityComplete}
              onMoveActivity={handleMoveActivity}
              onRemoveActivity={handleRemoveActivity}
              onAddCustomActivity={handleAddCustomActivity}
              onOpenShare={() => setShareModalOpen(true)}
              onNavigate={setActiveTab}
            />
          )}

          {activeTab === 'alerts' && (
            <TravelAlertsView
              activeDestination={activeTrip?.destination ?? 'Jaipur'}
              maxDays={activeTrip?.days.length ?? 2}
              auditTrail={activeTrip?.disruptions ?? []}
              onSubmitDisruption={handleSubmitDisruption}
              onApplyAdaptation={handleApplyDisruptionAdaptation}
            />
          )}

          {activeTab === 'decisions' && (
            <DecisionGuideView
              options={DECISION_OPTIONS}
              currency={currency}
              onApplyChoice={handleApplyDecision}
            />
          )}

          {activeTab === 'changes' && (
            <ItineraryChangesView
              trip={activeTrip}
              currency={currency}
              onNavigate={setActiveTab}
            />
          )}

          {activeTab === 'labs' && (
            <AiTravelLabsView trip={activeTrip} currency={currency} />
          )}
        </main>
      </div>

      <AuthModal
        open={authModalOpen}
        onClose={() => setAuthModalOpen(false)}
        onSignIn={handleSignIn}
        onContinueGuest={handleUnlockGuest}
      />

      <UserProfileModal
        open={profileModalOpen}
        user={user}
        onClose={() => setProfileModalOpen(false)}
        onSave={(updated) => {
          setUser(updated);
          if (user.role === 'Member' && getAccessToken()) {
            void api.updateMe({ full_name: updated.name }).catch(() => undefined);
          }
          pushToast('Profile updated', 'Default pace and notes saved.', 'success');
        }}
        onSignOut={handleSignOut}
      />

      <WishlistModal
        open={wishlistModalOpen}
        places={wishlistPlaces}
        currency={currency}
        onClose={() => setWishlistModalOpen(false)}
        onRemove={(placeId) =>
          setWishlistIds((prev) => prev.filter((id) => id !== placeId))
        }
        onAddToItinerary={(place) => {
          handleAddPlaceToItinerary(place);
          setWishlistModalOpen(false);
        }}
        onBrowsePlaces={() => setActiveTab('places')}
      />

      <ShareModal
        open={shareModalOpen}
        trip={activeTrip}
        currency={currency}
        onClose={() => setShareModalOpen(false)}
        onNotify={(title, desc) => pushToast(title, desc, 'success')}
      />

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) =>
          setToasts((prev) => prev.filter((t) => t.id !== id))
        }
      />
    </div>
  );
}
