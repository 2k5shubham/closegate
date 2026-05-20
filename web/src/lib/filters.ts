// Phase B / M2 polish — persist the workspace's filter state across reloads.
//
// Keeps an operator's working context (period + search + quick-filter +
// date-range) sticky between sessions. Pure localStorage — no server round
// trip. Values are read once on workspace mount and saved on any change.

const KEY = 'closegate:filters:v1';

export interface SavedFilters {
  quickFilter?: string;                       // 'all' | 'above' | 'exact' | ...
  searchQuery?: string;                       // free-text on proposed list
  exceptionSearch?: string;                   // free-text on exceptions
  selectedPeriod?: string | null;             // YYYY-MM
  dateRangeFilter?: [string, string] | null;  // ISO dates
}

export function loadFilters(): SavedFilters {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return typeof parsed === 'object' && parsed !== null ? parsed : {};
  } catch {
    return {};
  }
}

export function saveFilters(filters: SavedFilters): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(filters));
  } catch {
    // Quota exceeded or storage unavailable — silent fail; filter state
    // simply won't persist this session.
  }
}

export function clearSavedFilters(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // ignore
  }
}
