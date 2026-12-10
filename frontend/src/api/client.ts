/**
 * Typed HTTP client for the TripPilot AI FastAPI backend.
 *
 * Uses relative `/api/v1` paths by default (proxied by Vite in dev), or
 * `import.meta.env.VITE_API_BASE_URL` when deployed on a separate origin.
 */

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '');
const API_V1 = `${API_BASE}/api/v1`;

const TOKEN_STORAGE = {
  access: 'trippilot_access_token',
  refresh: 'trippilot_refresh_token',
};

export interface BackendUser {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  activation_status: string;
  is_google_account: boolean;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_at: string;
  activation_required?: boolean;
}

export interface RegisterResponse {
  user: BackendUser;
  token: TokenPair | null;
  activation_required: boolean;
  activation_token?: string | null;
  message: string;
}

export interface BackendTripOut {
  id: string;
  destination: string;
  start_date: string;
  end_date: string;
  budget: number | string;
  currency: string;
  travelers: number;
  status: string;
  current_revision_number: number;
  destination_resolved: string | null;
  preferences?: {
    interests: string[];
    travel_style: string;
    daily_start_time: string;
    daily_end_time: string;
    accessibility_required: boolean;
  } | null;
  created_at: string;
  updated_at: string;
}

export interface BackendItineraryActivity {
  id?: string;
  title: string;
  start_time?: string;
  end_time?: string;
  duration_minutes?: number;
  estimated_cost?: number;
  category?: string;
  location_name?: string;
  place_id?: string | null;
  is_real_place?: boolean;
  data_source?: string | null;
  image_refs?: string[] | null;
  latitude?: number | null;
  longitude?: number | null;
  notes?: string;
}

export interface BackendItineraryDay {
  day_number: number;
  date?: string;
  destination?: string;
  theme?: string;
  activities: BackendItineraryActivity[];
  estimated_daily_cost?: number;
}

export interface BackendItineraryOut {
  available?: boolean;
  revision_number?: number;
  days?: BackendItineraryDay[];
  estimated_total_cost?: number;
  currency?: string;
}

export interface BackendDisruptionSubmitPayload {
  report: {
    disruption_type: string;
    affected_day: number;
    affected_activity_index: number;
    source: string;
    observed_at: string;
    confidence: number;
    source_reliability: number;
    location_relevance: number;
    claim: string;
    corroborating_sources: string[];
    conflicting_claims: string[];
  };
}

export interface BackendDisruptionProcessResponse {
  success: boolean;
  status: string;
  decision: string;
  action?: string | null;
  decision_result?: {
    final_action?: string;
    evidence_score?: number;
    explanation?: string;
    reason_codes?: string[];
  } | null;
  proposed_revision?: number | null;
  current_revision?: number | null;
  repair_proposal_id?: string | null;
  changes: Array<Record<string, unknown>>;
  trace: Array<Record<string, unknown>>;
  explanation?: string | null;
  workflow_id?: string | null;
  llm_used: boolean;
}

export interface BackendRepairProposal {
  id: string;
  trip_id: string;
  status: string;
  base_revision_number: number;
  proposed_revision_number: number;
  changes: Array<Record<string, unknown>>;
  preserved_activity_count: number;
  changed_activity_count: number;
  estimated_cost_difference: number | string;
  explanation?: string | null;
  created_at?: string | null;
}

export interface BackendRevisionItem {
  revision_number: number;
  action: string;
  reason: string;
  committed_at: string;
  changes?: Record<string, unknown> | null;
}

export interface BackendDiscoveredPlace {
  provider: string;
  provider_place_id: string;
  name: string;
  category: string;
  subcategory?: string | null;
  latitude: number;
  longitude: number;
  address?: string | null;
  locality?: string | null;
  description?: string | null;
  image_refs?: string[] | null;
  source_attribution: string;
  verification_status: string;
  data_completeness?: number;
}

export interface BackendTripCreatePayload {
  destination: string;
  start_date: string;
  end_date: string;
  budget: number;
  currency: string;
  travelers: number;
  preferences: {
    interests: string[];
    travel_style: 'budget_friendly' | 'balanced' | 'comfort';
    daily_start_time: string;
    daily_end_time: string;
    accessibility_required: boolean;
  };
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, message: string, code = 'api_error') {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getAccessToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE.access);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE.refresh);
}

export function saveTokens(tokens: Pick<TokenPair, 'access_token' | 'refresh_token'>): void {
  localStorage.setItem(TOKEN_STORAGE.access, tokens.access_token);
  localStorage.setItem(TOKEN_STORAGE.refresh, tokens.refresh_token);
}

export function clearTokens(): void {
  localStorage.removeItem(TOKEN_STORAGE.access);
  localStorage.removeItem(TOKEN_STORAGE.refresh);
}

let refreshPromise: Promise<boolean> | null = null;

async function tryRefreshTokens(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  const refresh = getRefreshToken();
  if (!refresh) return false;

  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_V1}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (!res.ok) {
        clearTokens();
        return false;
      }
      const data = (await res.json()) as TokenPair;
      saveTokens(data);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  { auth = true, retry = true }: { auth?: boolean; retry?: boolean } = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (auth) {
    const token = getAccessToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(`${API_V1}${path}`, { ...options, headers });

  if (res.status === 401 && auth && retry && getRefreshToken()) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return request<T>(path, options, { auth, retry: false });
    }
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let code = 'api_error';
    try {
      const err = (await res.json()) as {
        message?: string;
        detail?: string | Array<{ msg?: string }>;
        error?: string;
      };
      if (typeof err.message === 'string') message = err.message;
      else if (typeof err.detail === 'string') message = err.detail;
      else if (Array.isArray(err.detail) && err.detail[0]?.msg) message = err.detail[0].msg;
      if (typeof err.error === 'string') code = err.error;
    } catch {
      // Non-JSON error body
    }
    throw new ApiError(res.status, message, code);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  checkHealth: async (): Promise<{ status: string }> => {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) throw new ApiError(res.status, 'Backend unavailable');
    return (await res.json()) as { status: string };
  },

  register: async (payload: {
    email: string;
    password: string;
    full_name?: string;
  }): Promise<RegisterResponse> => {
    const data = await request<RegisterResponse>(
      '/auth/register',
      { method: 'POST', body: JSON.stringify(payload) },
      { auth: false }
    );
    if (data.token) saveTokens(data.token);
    return data;
  },

  login: async (payload: { email: string; password: string }): Promise<TokenPair> => {
    const data = await request<TokenPair>(
      '/auth/login',
      { method: 'POST', body: JSON.stringify(payload) },
      { auth: false }
    );
    saveTokens(data);
    return data;
  },

  logout: async (): Promise<void> => {
    const refresh = getRefreshToken();
    try {
      if (refresh) {
        await request('/auth/logout', {
          method: 'POST',
          body: JSON.stringify({ refresh_token: refresh }),
        });
      }
    } finally {
      clearTokens();
    }
  },

  getMe: (): Promise<BackendUser> => request<BackendUser>('/auth/me'),

  updateMe: (payload: { full_name?: string | null }): Promise<BackendUser> =>
    request<BackendUser>('/auth/me', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  listTrips: (): Promise<BackendTripOut[]> => request<BackendTripOut[]>('/trips'),

  createTrip: (payload: BackendTripCreatePayload): Promise<BackendTripOut> =>
    request<BackendTripOut>('/trips', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteTrip: (tripId: string, hard = true): Promise<void> =>
    request<void>(`/trips/${encodeURIComponent(tripId)}?hard=${hard}`, {
      method: 'DELETE',
    }),

  getCurrentItinerary: (tripId: string): Promise<BackendItineraryOut> =>
    request<BackendItineraryOut>(`/trips/${encodeURIComponent(tripId)}/itinerary/current`),

  updateItinerary: (
    tripId: string,
    payload: {
      days: Array<{
        day_number: number;
        date: string;
        destination: string;
        activities: Array<{
          day_number: number;
          date: string;
          start_time: string;
          duration_minutes: number;
          title: string;
          category?: string | null;
          estimated_cost: number;
          is_real_place?: boolean;
          planning_note?: string | null;
        }>;
      }>;
      reason: string;
    }
  ): Promise<BackendItineraryOut> =>
    request<BackendItineraryOut>(`/trips/${encodeURIComponent(tripId)}/itinerary`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  updateBudget: (tripId: string, newBudget: number): Promise<{ success: boolean; revision: number; budget: string }> =>
    request(`/trips/${encodeURIComponent(tripId)}/budget`, {
      method: 'POST',
      body: JSON.stringify({ new_budget: newBudget }),
    }),

  listRevisions: (tripId: string): Promise<{ revisions: BackendRevisionItem[] }> =>
    request<{ revisions: BackendRevisionItem[] }>(
      `/trips/${encodeURIComponent(tripId)}/revisions`
    ),

  submitDisruption: (
    tripId: string,
    payload: BackendDisruptionSubmitPayload
  ): Promise<BackendDisruptionProcessResponse> =>
    request<BackendDisruptionProcessResponse>(
      `/trips/${encodeURIComponent(tripId)}/disruptions`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),

  listDisruptions: (tripId: string): Promise<Array<Record<string, unknown>>> =>
    request<Array<Record<string, unknown>>>(`/trips/${encodeURIComponent(tripId)}/disruptions`),

  listRepairs: (
    tripId: string,
    pendingOnly = false
  ): Promise<{ proposals: BackendRepairProposal[] }> =>
    request<{ proposals: BackendRepairProposal[] }>(
      `/trips/${encodeURIComponent(tripId)}/repairs?pending_only=${pendingOnly}`
    ),

  acceptRepair: (
    tripId: string,
    proposalId: string,
    expectedBaseRevision: number
  ): Promise<{ success: boolean; committed_revision: number; message: string }> =>
    request(`/trips/${encodeURIComponent(tripId)}/repairs/${encodeURIComponent(proposalId)}/accept`, {
      method: 'POST',
      body: JSON.stringify({ expected_base_revision: expectedBaseRevision }),
    }),

  rejectRepair: (
    tripId: string,
    proposalId: string,
    reason?: string
  ): Promise<{ success: boolean; message: string }> =>
    request(`/trips/${encodeURIComponent(tripId)}/repairs/${encodeURIComponent(proposalId)}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason ?? 'Traveller preferred retaining the current itinerary.' }),
    }),

  discoverPlaces: (destination: string, category = 'both', limit = 30) =>
    request<{
      success: boolean;
      destination: string;
      resolved_location?: string | null;
      center?: { lat: number; lon: number } | null;
      provider?: string;
      provider_available?: boolean;
      places: BackendDiscoveredPlace[];
      notes?: string[];
    }>(
      `/places/discover?destination=${encodeURIComponent(destination)}&category=${encodeURIComponent(category)}&limit=${limit}`
    ),

  verifyPlace: (destination: string, query: string) =>
    request<{
      verified: boolean;
      message?: string;
      place?: {
        name: string;
        address: string;
        latitude?: number | null;
        longitude?: number | null;
        types?: string[];
      };
    }>(
      `/places/verify?destination=${encodeURIComponent(destination)}&query=${encodeURIComponent(query)}`
    ),

  getWeather: (destination: string, forecastDays = 3): Promise<Record<string, unknown>> =>
    request(`/weather?destination=${encodeURIComponent(destination)}&forecast_days=${forecastDays}`),

  getLlmStatus: (): Promise<{
    configured: boolean;
    available: boolean;
    model: string | null;
    base_url: string;
    detail: string | null;
  }> => request('/agents/llm/status'),
};
