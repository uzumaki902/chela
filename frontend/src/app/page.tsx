"use client";

import { Sparkles } from "lucide-react";
import { useChelaWorkspace } from "@/hooks/useChelaWorkspace";
import { CalendarPanel } from "@/components/CalendarPanel";

export default function HomePage() {
  const {
    user,
    authLoading,
    authError,
    isCalendarConnected,
    events,
    eventsLoading,
    eventsError,
    actionBusy,
    loadEvents,
    connectCalendar,
    refreshCalendar,
  } = useChelaWorkspace();

  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 py-6 lg:px-8">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800/80 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600/20 text-indigo-400 ring-1 ring-indigo-500/30">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-white">
                Chela
              </h1>
              <p className="text-xs text-zinc-400">
                AI Scheduling Assistant · Google Calendar &amp; Preference Memory
              </p>
            </div>
          </div>
        </header>

        <div className="grid grid-cols-1 gap-6 lg:h-[calc(100vh-120px)] lg:grid-cols-12">
          <section className="h-full lg:col-span-4">
            <CalendarPanel
              user={user}
              authLoading={authLoading}
              authError={authError}
              isCalendarConnected={isCalendarConnected}
              events={events}
              eventsLoading={eventsLoading}
              eventsError={eventsError}
              actionBusy={actionBusy}
              onConnectCalendar={connectCalendar}
              onRefreshCalendar={refreshCalendar}
              onFilterEvents={({ q, upcomingOnly }) =>
                loadEvents({ q, upcomingOnly })
              }
            />
          </section>

          <section className="flex h-full items-center justify-center rounded-2xl border border-dashed border-zinc-800 bg-zinc-900/30 p-6 text-center lg:col-span-8">
            <div className="max-w-md space-y-2">
              <p className="text-sm font-medium text-zinc-200">
                Streaming Chat Panel Next
              </p>
              <p className="text-xs text-zinc-400">
                Auth &amp; Calendar state is wired up. Next step is connecting{" "}
                <code className="text-indigo-300">POST /api/chat</code> SSE
                events with live status pills and saved memory badges.
              </p>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}