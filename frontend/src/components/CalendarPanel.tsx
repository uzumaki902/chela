"use client";

import { useState } from "react";
import {
  Calendar,
  ExternalLink,
  RefreshCw,
  Search,
  UserCheck,
  Video,
} from "lucide-react";
import { AuthUser, CalendarEventItem } from "@/lib/api";
import { formatEventTime } from "@/hooks/useChelaWorkspace";

interface CalendarPanelProps {
  user: AuthUser | null;
  authLoading: boolean;
  authError: string | null;
  isCalendarConnected: boolean;
  events: CalendarEventItem[];
  eventsLoading: boolean;
  eventsError: string | null;
  actionBusy: "connect" | "refresh" | null;
  onConnectCalendar: () => Promise<void>;
  onRefreshCalendar: () => Promise<void>;
  onFilterEvents: (opts: { q?: string; upcomingOnly: boolean }) => Promise<void>;
}

export function CalendarPanel({
  user,
  authLoading,
  authError,
  isCalendarConnected,
  events,
  eventsLoading,
  eventsError,
  actionBusy,
  onConnectCalendar,
  onRefreshCalendar,
  onFilterEvents,
}: CalendarPanelProps) {
  const [query, setQuery] = useState("");
  const [upcomingOnly, setUpcomingOnly] = useState(true);

  const handleSearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onFilterEvents({ q: query, upcomingOnly });
  };

  const handleToggleScope = async (nextUpcomingOnly: boolean) => {
    setUpcomingOnly(nextUpcomingOnly);
    await onFilterEvents({ q: query, upcomingOnly: nextUpcomingOnly });
  };

  return (
    <aside className="flex h-full flex-col gap-4 rounded-2xl border border-zinc-800 bg-zinc-950/90 p-4 text-zinc-100">
      <div className="rounded-xl border border-zinc-800/90 bg-zinc-900/70 p-3.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-zinc-400">
            <UserCheck className="h-4 w-4 text-emerald-400" />
            <span>Session &amp; Account</span>
          </div>
          <span
            className={`rounded-full px-2 py-0.5 text-xs font-medium ${
              isCalendarConnected
                ? "border border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                : "border border-amber-500/30 bg-amber-500/15 text-amber-300"
            }`}
          >
            {isCalendarConnected ? "Calendar Connected" : "Calendar Needs Setup"}
          </span>
        </div>

        {authLoading ? (
          <p className="mt-2 text-sm text-zinc-400">Checking session…</p>
        ) : user ? (
          <div className="mt-2">
            <p className="text-sm font-semibold text-white">{user.email}</p>
            {user.name && <p className="text-xs text-zinc-400">{user.name}</p>}
          </div>
        ) : (
          <p className="mt-2 text-xs text-amber-300/90">
            {authError ||
              "Session not detected — check backend auth cookie or /api/auth/me."}
          </p>
        )}

        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void onConnectCalendar()}
            disabled={actionBusy !== null}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50"
          >
            <Calendar className="h-3.5 w-3.5" />
            {actionBusy === "connect" ? "Connecting…" : "Connect Google Calendar"}
          </button>

          <button
            type="button"
            onClick={() => void onRefreshCalendar()}
            disabled={actionBusy !== null}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-800/80 px-3 py-1.5 text-xs font-medium text-zinc-200 transition hover:bg-zinc-700 disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${
                actionBusy === "refresh" ? "animate-spin" : ""
              }`}
            />
            {actionBusy === "refresh" ? "Refreshing…" : "Refresh Token"}
          </button>
        </div>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-zinc-200">
            Schedule{" "}
            <span className="text-xs font-normal text-zinc-500">(IST)</span>
          </h2>
          <div className="inline-flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => void handleToggleScope(true)}
              className={`rounded-md px-2.5 py-1 transition ${
                upcomingOnly
                  ? "bg-zinc-800 text-white"
                  : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              Upcoming
            </button>
            <button
              type="button"
              onClick={() => void handleToggleScope(false)}
              className={`rounded-md px-2.5 py-1 transition ${
                !upcomingOnly
                  ? "bg-zinc-800 text-white"
                  : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              All
            </button>
          </div>
        </div>

        <form onSubmit={(e) => void handleSearchSubmit(e)} className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-zinc-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter meetings…"
            className="w-full rounded-lg border border-zinc-800 bg-zinc-900/90 py-1.5 pl-8 pr-3 text-xs text-zinc-100 placeholder:text-zinc-500 focus:border-indigo-500 focus:outline-none"
          />
        </form>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto pr-1">
        {eventsError && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-300">
            {eventsError}
          </div>
        )}

        {eventsLoading ? (
          <p className="py-6 text-center text-xs text-zinc-400">
            Loading events…
          </p>
        ) : events.length === 0 ? (
          <div className="rounded-xl border border-dashed border-zinc-800 p-6 text-center text-xs text-zinc-500">
            No {upcomingOnly ? "upcoming " : ""}events found.
          </div>
        ) : (
          events.map((ev) => (
            <div
              key={ev.id}
              className="rounded-xl border border-zinc-800/80 bg-zinc-900/50 p-3 transition hover:border-zinc-700"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="text-sm font-medium text-zinc-100">
                  {ev.summary || "(Untitled Event)"}
                </p>
                {ev.html_link && (
                  <a
                    href={ev.html_link}
                    target="_blank"
                    rel="noreferrer"
                    className="text-zinc-400 hover:text-indigo-400"
                    title="Open in Google Calendar"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>

              <p className="mt-1 text-xs text-zinc-400">
                {formatEventTime(ev.start)}
              </p>

              {ev.meet_link && (
                <a
                  href={ev.meet_link}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-2 inline-flex items-center gap-1 rounded-md bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                >
                  <Video className="h-3 w-3" />
                  Join Google Meet
                </a>
              )}
            </div>
          ))
        )}
      </div>
    </aside>
  );
}