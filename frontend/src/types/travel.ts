export type TabId =
  | 'dashboard'
  | 'create'
  | 'places'
  | 'planner'
  | 'alerts'
  | 'decisions'
  | 'changes'
  | 'labs';

export type CurrencyCode = 'INR' | 'USD' | 'EUR';

export type TravelPace = 'Relaxed' | 'Balanced' | 'Fast-Paced';

export type TripStatus = 'Active' | 'Draft' | 'Archived';

export type PlaceCategory = 'Heritage' | 'Culinary' | 'Nature' | 'Markets';

export type ArtMotif = 'palace' | 'fort' | 'observatory' | 'bazaar' | 'lake' | 'temple';

export type DisruptionType =
  | 'Weather (Storm / Heavy Rain)'
  | 'Transport / Road Closure'
  | 'Venue Closure / Crowd Control'
  | 'Safety / Police Advisory';

export type DisruptionVerdict =
  | 'Verified Advisory'
  | 'Conflicting Evidence'
  | 'Unverified Rumor';

export interface DisruptionSubmission {
  disruptionType: DisruptionType;
  targetDay: number;
  activityIndex: number;
  primarySource: string;
  confidence: number;
  reliability: number;
  claimStatement: string;
  corroboratingSources: string;
  conflictingClaims: string;
}

export interface DisruptionAuditEntry extends DisruptionSubmission {
  id: string;
  proposalId?: string;
  timestamp: string;
  verdict: DisruptionVerdict;
  trustScore: number;
  recommendedAction: string;
  applied: boolean;
}

export interface ActivityItem {
  id: string;
  time: string;
  title: string;
  location: string;
  category: PlaceCategory;
  durationMins: number;
  costInr: number;
  notes: string;
  completed?: boolean;
  motif: ArtMotif;
}

export interface ItineraryDay {
  dayNumber: number;
  title: string;
  dateLabel: string;
  activities: ActivityItem[];
}

export interface RevisionEntry {
  id: string;
  revision: number;
  timestamp: string;
  summary: string;
  reason: string;
  before: string;
  after: string;
  budgetDeltaInr: number;
}

export interface Trip {
  id: string;
  destination: string;
  country: string;
  budgetInr: number;
  travelers: number;
  pace: TravelPace;
  status: TripStatus;
  revision: number;
  createdAt: string;
  startDate: string;
  endDate?: string;
  interests: string[];
  days: ItineraryDay[];
  revisions: RevisionEntry[];
  disruptions?: DisruptionAuditEntry[];
}

export interface Place {
  id: string;
  name: string;
  city: string;
  category: PlaceCategory;
  rating: number;
  reviewsCount: number;
  durationMins: number;
  entryCostInr: number;
  bestTime: string;
  summary: string;
  coords: { x: number; y: number; lat: string; lng: string };
  motif: ArtMotif;
}

export interface TravelAlert {
  id: string;
  severity: 'Critical' | 'Advisory' | 'Clear';
  category: 'Weather' | 'Transit' | 'Crowds' | 'Venue';
  title: string;
  location: string;
  impactedActivityId?: string;
  impactSummary: string;
  suggestedAction: string;
  timestamp: string;
  resolved: boolean;
}

export interface DecisionOption {
  id: string;
  topic: string;
  title: string;
  subtitle: string;
  costInr: number;
  timeImpact: string;
  comfortLevel: 'Essential' | 'Balanced' | 'Premium';
  tradeOff: string;
  recommended?: boolean;
}

export interface UserProfile {
  name: string;
  email: string;
  role: 'Guest' | 'Member';
  homeCity: string;
  preferredPace: TravelPace;
  dietaryPreference: string;
  mobilityNote: string;
}

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  variant: 'info' | 'success' | 'warning' | 'error';
}
