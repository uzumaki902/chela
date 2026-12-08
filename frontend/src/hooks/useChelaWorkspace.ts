"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  AuthUser,
  CalendarEventItem,
  chelaApi,
} from "@/lib/api";

function normalizeEvents(
  raw: { events?: CalendarEventItem[]; items?: CalendarEventItem[] } | CalendarEventItem[]
): CalendarEventItem[] {
  if (Array.isArray(raw)) return raw;
  return raw.events ?? raw.items ?? [];
}

export function formatEventTime(
  value?: string | { dateTime?: string; date?: string }
): string {
  if (!value) return "Time TBD";
  const rawStr =
    typeof value === "string" ? value : value.dateTime || value.date || "";
  if (!rawStr) return "Time TBD";

  const dateObj = new Date(rawStr);
  if (Number.isNaN(dateObj.getTime())) return rawStr;

  const isDateOnly = /^\d{4}-\d{2}-\d{2}$/.test(rawStr);
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    ...(isDateOnly ? {} : { timeStyle: "short" }),
  }).format(dateObj);
}

export function useChelaWorkspace() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const [events, setEvents] = useState<CalendarEventItem[]>([]);
  const [eventsLoading, setEventsLoading] = useState(false);
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState<"connect" | "refresh" | null>(null);

  const loadSession = useCallback(async () => {
    setAuthLoading(true);
    setAuthError(null);
    try {
      const me = await chelaApi.getMe();
      setUser(me);
      return me;
    } catch (err) {
      setUser(null);
      if (err instanceof ApiError && err.status === 401) {
        setAuthError("Not signed in yet.");
      } else {
        setAuthError(
          err instanceof Error ? err.message : "Failed to load session"
        );
      }
      return null;
    } finally {
      setAuthLoading(false);
    }
  }, []);

  const loadEvents = useCallback(
    async (opts?: { q?: string; upcomingOnly?: boolean; maxResults?: number }) => {
      setEventsLoading(true);
      setEventsError(null);
      try {
        const res = await chelaApi.listCalendarEvents({
          q: opts?.q?.trim() || undefined,
          time_min:
            opts?.upcomingOnly !== false ? new Date().toISOString() : undefined,
          max_results: opts?.maxResults ?? 15,
        });
        setEvents(normalizeEvents(res));
      } catch (err) {
        setEvents([]);
        setEventsError(
          err instanceof Error ? err.message : "Failed to fetch calendar events"
        );
      } finally {
        setEventsLoading(false);
      }
    },
    []
  );

  const connectCalendar = useCallback(async () => {
    setActionBusy("connect");
    setEventsError(null);
    try {
      const data = await chelaApi.startCalendarConnect();
      const redirectUrl = data.auth_url || data.url;
      if (redirectUrl) {
        window.location.href = redirectUrl;
        return;
      }
      await loadSession();
      await loadEvents({ upcomingOnly: true });
    } catch (err) {
      if (err instanceof ApiError && (err.status === 302 || err.status === 307)) {
        window.location.href = chelaApi.getCalendarConnectUrl();
        return;
      }
      setEventsError(
        err instanceof Error
          ? err.message
          : "Could not start Google Calendar connect"
      );
    } finally {
      setActionBusy(null);
    }
  }, [loadEvents, loadSession]);

  const refreshCalendar = useCallback(async () => {
    setActionBusy("refresh");
    setEventsError(null);
    try {
      // Your backend handles token refresh automatically; re-sync session & events here.
      // If you add a dedicated refresh route later, call chelaApi.refreshCalendar() first.
      await loadSession();
      await loadEvents({ upcomingOnly: true });
    } catch (err) {
      setEventsError(
        err instanceof Error ? err.message : "Failed to refresh calendar connection"
      );
    } finally {
      setActionBusy(null);
    }
  }, [loadEvents, loadSession]);

  useEffect(() => {
    void (async () => {
      const me = await loadSession();
      if (me) {
        await loadEvents({ upcomingOnly: true });
      }
    })();
  }, [loadSession, loadEvents]);

  const isCalendarConnected = Boolean(
    user?.calendar_connected ?? user?.google_calendar_connected ?? events.length > 0
  );

  return {
    user,
    authLoading,
    authError,
    isCalendarConnected,
    events,
    eventsLoading,
    eventsError,
    actionBusy,
    loadSession,
    loadEvents,
    connectCalendar,
    refreshCalendar,
  };
}