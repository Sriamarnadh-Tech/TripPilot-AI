import {
  ArtMotif,
  CurrencyCode,
  DisruptionSubmission,
  Place,
  PlaceCategory,
  TravelAlert,
  Trip,
  UserProfile,
} from '../types/travel';

export const CURRENCY_CONFIG: Record<
  CurrencyCode,
  { symbol: string; rateFromInr: number; label: string }
> = {
  INR: { symbol: '₹', rateFromInr: 1, label: 'INR (₹)' },
  USD: { symbol: '$', rateFromInr: 0.012, label: 'USD ($)' },
  EUR: { symbol: '€', rateFromInr: 0.011, label: 'EUR (€)' },
};

export function formatMoney(amountInr: number, currency: CurrencyCode): string {
  const { symbol, rateFromInr } = CURRENCY_CONFIG[currency];
  const converted = Math.round(amountInr * rateFromInr);
  const abs = Math.abs(converted);
  const formatted = abs.toLocaleString(currency === 'INR' ? 'en-IN' : 'en-US');
  return `${converted < 0 ? '-' : ''}${symbol}${formatted}`;
}

export function getTripEstimatedCost(trip: Trip): number {
  return trip.days.reduce(
    (sum, day) =>
      sum + day.activities.reduce((daySum, act) => daySum + act.costInr, 0),
    0
  );
}

export const DEFAULT_USER: UserProfile = {
  name: 'Guest Mode',
  email: 'guest@trippilot.local',
  role: 'Guest',
  homeCity: 'Bengaluru',
  preferredPace: 'Balanced',
  dietaryPreference: 'Vegetarian-friendly',
  mobilityNote: 'Standard walking routes',
};

export const INITIAL_TRIPS: Trip[] = [
  {
    id: 'TP-4081',
    destination: 'Jaipur',
    country: 'India',
    budgetInr: 15000,
    travelers: 2,
    pace: 'Balanced',
    status: 'Active',
    revision: 1,
    createdAt: '2026-11-28',
    startDate: '2026-12-01',
    endDate: '2026-12-02',
    interests: ['History', 'Food'],
    disruptions: [],
    days: [
      {
        dayNumber: 1,
        title: 'Pink City Courtyards & Observatory',
        dateLabel: 'Tue, Dec 01',
        activities: [
          {
            id: 'act-101',
            time: '08:30',
            title: 'Hawa Mahal Facade & Courtyard Walk',
            location: 'Badi Choupad, Old City',
            category: 'Heritage',
            durationMins: 75,
            costInr: 500,
            notes: 'Arrive early for morning light across the sandstone jharokhas.',
            completed: true,
            motif: 'palace',
          },
          {
            id: 'act-102',
            time: '10:30',
            title: 'Jantar Mantar Astronomical Instruments',
            location: 'Gangori Bazaar Road',
            category: 'Heritage',
            durationMins: 90,
            costInr: 400,
            notes: 'Hire an accredited heritage guide at the east gate.',
            completed: false,
            motif: 'observatory',
          },
          {
            id: 'act-103',
            time: '13:00',
            title: 'Thali Tasting at Laxmi Mishtan Bhandar',
            location: 'Johari Bazaar',
            category: 'Culinary',
            durationMins: 75,
            costInr: 1400,
            notes: 'Try Dal Baati Churma and traditional ghewar.',
            completed: false,
            motif: 'bazaar',
          },
          {
            id: 'act-104',
            time: '16:30',
            title: 'Nahargarh Fort Sunset Ridge',
            location: 'Aravalli Ridge',
            category: 'Nature',
            durationMins: 120,
            costInr: 800,
            notes: 'Panoramic view over the illuminated Jaipur basin at dusk.',
            completed: false,
            motif: 'fort',
          },
        ],
      },
      {
        dayNumber: 2,
        title: 'Amber Hilltop & Stepwell Craft Trail',
        dateLabel: 'Wed, Dec 02',
        activities: [
          {
            id: 'act-201',
            time: '08:00',
            title: 'Amber Fort & Sheesh Mahal Mirror Hall',
            location: 'Devisinghpura, Amer',
            category: 'Heritage',
            durationMins: 150,
            costInr: 1100,
            notes: 'Use the Suraj Pol courtyard entry before tour buses arrive.',
            completed: false,
            motif: 'fort',
          },
          {
            id: 'act-202',
            time: '11:15',
            title: 'Panna Meena ka Kund Stepwell',
            location: 'Amer Old Town',
            category: 'Heritage',
            durationMins: 45,
            costInr: 0,
            notes: 'Geometric 16th-century stepwell five minutes from Amber Fort.',
            completed: false,
            motif: 'lake',
          },
          {
            id: 'act-203',
            time: '13:30',
            title: 'Jal Mahal Promenade & Craft Lunch',
            location: 'Man Sagar Lake',
            category: 'Nature',
            durationMins: 90,
            costInr: 1100,
            notes: 'Lakeside promenade stop en route back to central Jaipur.',
            completed: false,
            motif: 'lake',
          },
          {
            id: 'act-204',
            time: '17:00',
            title: 'Bapu Bazaar Block-Print Textiles',
            location: 'Sanganeri Gate',
            category: 'Markets',
            durationMins: 90,
            costInr: 800,
            notes: 'Artisan textile stalls and mojari footwear workshops.',
            completed: false,
            motif: 'bazaar',
          },
        ],
      },
    ],
  },
  {
    id: 'TP-3924',
    destination: 'Udaipur',
    country: 'India',
    budgetInr: 24000,
    travelers: 2,
    pace: 'Relaxed',
    status: 'Draft',
    revision: 2,
    createdAt: '2026-11-22',
    startDate: '2027-01-08',
    endDate: '2027-01-09',
    interests: ['Nature', 'History'],
    disruptions: [],
    days: [
      {
        dayNumber: 1,
        title: 'Lake Pichola & City Palace Terrace',
        dateLabel: 'Fri, Jan 08',
        activities: [
          {
            id: 'act-301',
            time: '09:30',
            title: 'City Palace Museum Complex',
            location: 'Old City, Udaipur',
            category: 'Heritage',
            durationMins: 120,
            costInr: 1600,
            notes: 'Explore Mor Chowk and Zenana Mahal galleries.',
            motif: 'palace',
          },
          {
            id: 'act-302',
            time: '16:45',
            title: 'Lake Pichola Sunset Boat Crossing',
            location: 'Bansi Ghat Jetty',
            category: 'Nature',
            durationMins: 75,
            costInr: 1800,
            notes: 'Stopover at Jag Mandir island courtyard.',
            motif: 'lake',
          },
        ],
      },
    ],
  },
  {
    id: 'TP-3710',
    destination: 'Kyoto',
    country: 'Japan',
    budgetInr: 85000,
    travelers: 2,
    pace: 'Balanced',
    status: 'Archived',
    revision: 3,
    createdAt: '2026-10-14',
    startDate: '2027-03-20',
    endDate: '2027-03-21',
    interests: ['Culture', 'Food', 'Nature'],
    disruptions: [],
    days: [
      {
        dayNumber: 1,
        title: 'Higashiyama & Philosopher’s Path',
        dateLabel: 'Sat, Mar 20',
        activities: [
          {
            id: 'act-401',
            time: '07:30',
            title: 'Kiyomizu-dera Cedar Veranda',
            location: 'Higashiyama Ward',
            category: 'Heritage',
            durationMins: 90,
            costInr: 900,
            notes: 'Early entry before tour coaches arrive.',
            motif: 'temple',
          },
          {
            id: 'act-402',
            time: '12:30',
            title: 'Nishiki Covered Market Tasting Walk',
            location: 'Nakagyo Ward',
            category: 'Culinary',
            durationMins: 90,
            costInr: 3200,
            notes: 'Matcha sweets, yuba, and pickled seasonal vegetables.',
            motif: 'bazaar',
          },
        ],
      },
    ],
  },
];

export const DISCOVER_PLACES: Place[] = [
  {
    id: 'pl-amber',
    name: 'Amber Fort & Sheesh Mahal',
    city: 'Jaipur',
    category: 'Heritage',
    rating: 4.8,
    reviewsCount: 18420,
    durationMins: 150,
    entryCostInr: 550,
    bestTime: '08:00 – 10:30',
    summary: 'Hilltop Rajput fortress of red sandstone and marble overlooking Maota Lake.',
    coords: { x: 64, y: 20, lat: '26.9855', lng: '75.8513' },
    motif: 'fort',
  },
  {
    id: 'pl-hawa',
    name: 'Hawa Mahal (Palace of Winds)',
    city: 'Jaipur',
    category: 'Heritage',
    rating: 4.7,
    reviewsCount: 24110,
    durationMins: 75,
    entryCostInr: 250,
    bestTime: '08:30 – 10:00',
    summary: 'Five-story honeycomb latticework facade crafted for royal breeze circulation.',
    coords: { x: 52, y: 58, lat: '26.9239', lng: '75.8267' },
    motif: 'palace',
  },
  {
    id: 'pl-jantar',
    name: 'Jantar Mantar Observatory',
    city: 'Jaipur',
    category: 'Heritage',
    rating: 4.6,
    reviewsCount: 11290,
    durationMins: 90,
    entryCostInr: 200,
    bestTime: '10:00 – 12:00',
    summary: 'UNESCO monument housing the world’s largest stone astronomical sundial.',
    coords: { x: 46, y: 63, lat: '26.9248', lng: '75.8246' },
    motif: 'observatory',
  },
  {
    id: 'pl-nahargarh',
    name: 'Nahargarh Fort Sunset Ridge',
    city: 'Jaipur',
    category: 'Nature',
    rating: 4.7,
    reviewsCount: 14560,
    durationMins: 120,
    entryCostInr: 400,
    bestTime: '16:30 – 18:30',
    summary: 'Aravalli cliffside bastion offering wide sunset views across the Pink City.',
    coords: { x: 28, y: 38, lat: '26.9373', lng: '75.8155' },
    motif: 'fort',
  },
  {
    id: 'pl-jalmahal',
    name: 'Jal Mahal & Man Sagar Promenade',
    city: 'Jaipur',
    category: 'Nature',
    rating: 4.5,
    reviewsCount: 16200,
    durationMins: 60,
    entryCostInr: 0,
    bestTime: '06:30 – 08:00',
    summary: 'Symmetrical sandstone water palace centered in tranquil Man Sagar Lake.',
    coords: { x: 58, y: 40, lat: '26.9530', lng: '75.8461' },
    motif: 'lake',
  },
  {
    id: 'pl-johari',
    name: 'Johari Bazaar & Spice Courtyard',
    city: 'Jaipur',
    category: 'Culinary',
    rating: 4.6,
    reviewsCount: 9830,
    durationMins: 90,
    entryCostInr: 700,
    bestTime: '12:30 – 15:00',
    summary: 'Historic walled-city market renowned for Rajasthani thalis, lassi, and sweets.',
    coords: { x: 54, y: 70, lat: '26.9196', lng: '75.8260' },
    motif: 'bazaar',
  },
  {
    id: 'pl-bapu',
    name: 'Bapu Bazaar Craft Arcade',
    city: 'Jaipur',
    category: 'Markets',
    rating: 4.4,
    reviewsCount: 12440,
    durationMins: 90,
    entryCostInr: 400,
    bestTime: '17:00 – 19:30',
    summary: 'Bustling lane for Sanganeri block-printed textiles, lac bangles, and leatherwork.',
    coords: { x: 43, y: 79, lat: '26.9163', lng: '75.8206' },
    motif: 'bazaar',
  },
  {
    id: 'pl-stepwell',
    name: 'Panna Meena ka Kund Stepwell',
    city: 'Jaipur',
    category: 'Heritage',
    rating: 4.7,
    reviewsCount: 7340,
    durationMins: 45,
    entryCostInr: 0,
    bestTime: '09:30 – 11:00',
    summary: 'Crisscrossing symmetrical staircases descending into a cool 16th-century reservoir.',
    coords: { x: 72, y: 26, lat: '26.9889', lng: '75.8532' },
    motif: 'lake',
  },
];

export const INITIAL_ALERTS: TravelAlert[] = [
  {
    id: 'al-1',
    severity: 'Advisory',
    category: 'Crowds',
    title: 'Weekend Procession Near Badi Choupad',
    location: 'Old City · Hawa Mahal Corridor',
    impactedActivityId: 'act-102',
    impactSummary:
      'Pedestrian diversions expected between 10:15 and 12:30 around Tripolia & Jantar Mantar.',
    suggestedAction:
      'Shift Jantar Mantar entry to 14:45 or move to Albert Hall Museum during peak diversion.',
    timestamp: 'Updated 18 mins ago',
    resolved: false,
  },
  {
    id: 'al-2',
    severity: 'Critical',
    category: 'Transit',
    title: 'Amer Road Single-Lane Utility Work',
    location: 'Jal Mahal – Amer Approach',
    impactedActivityId: 'act-201',
    impactSummary:
      '25-minute outbound delay for cabs after 09:00 on Sunday morning.',
    suggestedAction:
      'Advance Amber Fort departure by 30 minutes (07:30) for unobstructed hill ascent.',
    timestamp: 'Updated 42 mins ago',
    resolved: false,
  },
];

export const DISRUPTION_PRESETS: Record<
  'storm' | 'conflict' | 'rumor',
  { label: string; payload: DisruptionSubmission }
> = {
  storm: {
    label: 'Preset: Amer Fort Severe Storm',
    payload: {
      disruptionType: 'Weather (Storm / Heavy Rain)',
      targetDay: 1,
      activityIndex: 0,
      primarySource: 'State Meteorological Warning Cell',
      confidence: 0.95,
      reliability: 0.9,
      claimStatement: 'Severe waterlogging and thunderstorm alert at attraction site.',
      corroboratingSources: 'Emergency Relief Portal, City Police Advisory',
      conflictingClaims: '',
    },
  },
  conflict: {
    label: 'Preset: Conflicting Police Notice',
    payload: {
      disruptionType: 'Safety / Police Advisory',
      targetDay: 1,
      activityIndex: 1,
      primarySource: 'Traffic Diversion Desk',
      confidence: 0.72,
      reliability: 0.65,
      claimStatement: 'Temporary perimeter restriction reported around Old City square.',
      corroboratingSources: 'Local Bus Union Bulletin',
      conflictingClaims: 'City Police statement reporting normal visitor operation',
    },
  },
  rumor: {
    label: 'Preset: Unverified Rumor',
    payload: {
      disruptionType: 'Venue Closure / Crowd Control',
      targetDay: 2,
      activityIndex: 0,
      primarySource: 'Unverified Social Post',
      confidence: 0.35,
      reliability: 0.25,
      claimStatement: 'Unconfirmed rumor of early afternoon ticket counter shutdown.',
      corroboratingSources: '',
      conflictingClaims: 'Official monument portal shows standard entry hours',
    },
  },
};

export const DESTINATION_PRESETS: Record<
  string,
  {
    country: string;
    suggestedBudgetInr: number;
    highlights: { title: string; location: string; category: PlaceCategory; costInr: number; motif: ArtMotif }[];
  }
> = {
  Jaipur: {
    country: 'India',
    suggestedBudgetInr: 10000,
    highlights: [
      { title: 'Hawa Mahal & Old City Walk', location: 'Badi Choupad', category: 'Heritage', costInr: 500, motif: 'palace' },
      { title: 'Amber Fort & Mirror Courtyard', location: 'Amer Hill', category: 'Heritage', costInr: 1100, motif: 'fort' },
      { title: 'Johari Bazaar Spice Tasting', location: 'Johari Bazaar', category: 'Culinary', costInr: 1200, motif: 'bazaar' },
      { title: 'Nahargarh Sunset Ridge', location: 'Aravalli Ridge', category: 'Nature', costInr: 700, motif: 'fort' },
    ],
  },
  Delhi: {
    country: 'India',
    suggestedBudgetInr: 12000,
    highlights: [
      { title: 'Humayun’s Tomb & Gardens', location: 'Nizamuddin East', category: 'Heritage', costInr: 600, motif: 'palace' },
      { title: 'Chandni Chowk Heritage Food Walk', location: 'Old Delhi', category: 'Culinary', costInr: 1100, motif: 'bazaar' },
      { title: 'Lodhi Art District & Gardens', location: 'Lodhi Road', category: 'Nature', costInr: 0, motif: 'lake' },
      { title: 'Qutub Minar Sandstone Complex', location: 'Mehrauli', category: 'Heritage', costInr: 600, motif: 'fort' },
    ],
  },
  Goa: {
    country: 'India',
    suggestedBudgetInr: 22000,
    highlights: [
      { title: 'Fontainhas Latin Quarter Walk', location: 'Panjim', category: 'Heritage', costInr: 400, motif: 'palace' },
      { title: 'Chapora Cliffside Trail', location: 'North Goa', category: 'Nature', costInr: 300, motif: 'fort' },
      { title: 'Coastal Thali & Bakery Stop', location: 'Assagao', category: 'Culinary', costInr: 1500, motif: 'bazaar' },
      { title: 'Divar Island Ferry & Marshland', location: 'Mandovi River', category: 'Nature', costInr: 600, motif: 'lake' },
    ],
  },
  Udaipur: {
    country: 'India',
    suggestedBudgetInr: 20000,
    highlights: [
      { title: 'City Palace Terrace Galleries', location: 'Lake Pichola East', category: 'Heritage', costInr: 1200, motif: 'palace' },
      { title: 'Jag Mandir Sunset Crossing', location: 'Lake Pichola', category: 'Nature', costInr: 1600, motif: 'lake' },
      { title: 'Hathi Pol Miniature Art Lanes', location: 'Old City', category: 'Markets', costInr: 600, motif: 'bazaar' },
      { title: 'Monsoon Palace Hill Viewpoint', location: 'Sajjangarh', category: 'Nature', costInr: 500, motif: 'fort' },
    ],
  },
  Agra: {
    country: 'India',
    suggestedBudgetInr: 11000,
    highlights: [
      { title: 'Taj Mahal Sunrise East Gate', location: 'Tajganj', category: 'Heritage', costInr: 1300, motif: 'palace' },
      { title: 'Agra Fort Diwan-i-Aam', location: 'Rakabganj', category: 'Heritage', costInr: 650, motif: 'fort' },
      { title: 'Mehtab Bagh Riverbank View', location: 'Yamuna North Bank', category: 'Nature', costInr: 300, motif: 'lake' },
      { title: 'Sadar Bazaar Petha & Street Bites', location: 'Agra Cantt', category: 'Culinary', costInr: 700, motif: 'bazaar' },
    ],
  },
  Mumbai: {
    country: 'India',
    suggestedBudgetInr: 18000,
    highlights: [
      { title: 'Kala Ghoda Art Precinct Walk', location: 'Fort District', category: 'Heritage', costInr: 400, motif: 'palace' },
      { title: 'Marine Drive Promenade Sunset', location: 'Back Bay', category: 'Nature', costInr: 0, motif: 'lake' },
      { title: 'Irani Café & Crawford Market', location: 'South Mumbai', category: 'Culinary', costInr: 1200, motif: 'bazaar' },
      { title: 'Elephanta Caves Ferry Crossing', location: 'Gateway of India', category: 'Heritage', costInr: 900, motif: 'temple' },
    ],
  },
  Kerala: {
    country: 'India',
    suggestedBudgetInr: 24000,
    highlights: [
      { title: 'Fort Kochi Chinese Fishing Nets', location: 'Fort Kochi', category: 'Heritage', costInr: 300, motif: 'lake' },
      { title: 'Alleppey Backwater Shikara Cruise', location: 'Vembanad', category: 'Nature', costInr: 1800, motif: 'lake' },
      { title: 'Spice Market & Appam Kitchen', location: 'Mattancherry', category: 'Culinary', costInr: 1100, motif: 'bazaar' },
      { title: 'Munnar Tea Estate Ridge Walk', location: 'Devikulam', category: 'Nature', costInr: 500, motif: 'temple' },
    ],
  },
  Manali: {
    country: 'India',
    suggestedBudgetInr: 18000,
    highlights: [
      { title: 'Hadimba Cedar Forest Temple', location: 'Dhungri', category: 'Heritage', costInr: 200, motif: 'temple' },
      { title: 'Old Manali Orchard & River Walk', location: 'Manalsu Creek', category: 'Nature', costInr: 400, motif: 'lake' },
      { title: 'Sissu Valley Waterfall Loop', location: 'Atal Tunnel North', category: 'Nature', costInr: 1800, motif: 'fort' },
      { title: 'Himalayan Café & Trout Kitchen', location: 'Mall Road', category: 'Culinary', costInr: 1300, motif: 'bazaar' },
    ],
  },
};
