const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export interface AuthUser {
  id?: string | number;
  email: string;
  name?: string | null;
  calendar_connected?: boolean;
  google_calendar_connected?: boolean;
}

export interface CalendarEventItem {
  id: string;
  summary?: string;
  description?: string | null;
  location?: string | null;
  status?: string;
  start?: string | { dateTime?: string; date?: string; timeZone?: string };
  end?: string | { dateTime?: string; date?: string; timeZone?: string };
  html_link?: string | null;
  meet_link?: string | null;
  attendees?: Array<{
    email?: string;
    displayName?: string;
    responseStatus?: string;
  }>;
}

export interface CalendarEventsResponse {
  events?: CalendarEventItem[];
  items?: CalendarEventItem[];
  count?: number;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const errBody = await res.json();
      detail = errBody.detail || errBody.message || JSON.stringify(errBody);
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new ApiError(detail, res.status);
  }

  return res.json() as Promise<T>;
}

export const chelaApi = {
  getMe: () => apiFetch<AuthUser>("/api/auth/me"),

  getCalendarConnectUrl: () => `${API_BASE}/api/calendar/connect`,

  startCalendarConnect: () =>
    apiFetch<{ auth_url?: string; url?: string; connected?: boolean }>(
      "/api/calendar/connect"
    ),

  refreshCalendar: () =>
    apiFetch<{ status?: string; message?: string; refreshed?: boolean }>(
      "/api/calendar/refresh",
      { method: "POST" }
    ),

  listCalendarEvents: (params?: {
    time_min?: string;
    time_max?: string;
    max_results?: number;
    q?: string;
  }) => {
    const search = new URLSearchParams();
    if (params?.time_min) search.set("time_min", params.time_min);
    if (params?.time_max) search.set("time_max", params.time_max);
    if (params?.max_results) search.set("max_results", String(params.max_results));
    if (params?.q) search.set("q", params.q);
    const qs = search.toString();
    return apiFetch<CalendarEventsResponse | CalendarEventItem[]>(
      `/api/calendar/events${qs ? `?${qs}` : ""}`
    );
  },
};