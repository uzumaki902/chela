import uuid
from datetime import datetime
from typing import Any, Optional

import httpx
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_valid_google_access_token

GOOGLE_CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


def _normalize_event(raw: dict[str, Any]) -> dict[str, Any]:
    start_obj = raw.get("start", {})
    end_obj = raw.get("end", {})

    meet_link: Optional[str] = raw.get("hangoutLink")
    if not meet_link:
        entry_points = raw.get("conferenceData", {}).get("entryPoints", [])
        for ep in entry_points:
            if ep.get("entryPointType") == "video" and ep.get("uri"):
                meet_link = ep["uri"]
                break

    attendees = [
        {
            "email": a.get("email"),
            "display_name": a.get("displayName"),
            "response_status": a.get("responseStatus"),
        }
        for a in raw.get("attendees", [])
        if a.get("email")
    ]

    return {
        "id": raw.get("id"),
        "summary": raw.get("summary") or "(No title)",
        "description": raw.get("description"),
        "location": raw.get("location"),
        "status": raw.get("status"),
        "start": start_obj.get("dateTime") or start_obj.get("date"),
        "end": end_obj.get("dateTime") or end_obj.get("date"),
        "time_zone": start_obj.get("timeZone") or end_obj.get("timeZone"),
        "html_link": raw.get("htmlLink"),
        "meet_link": meet_link,
        "attendees": attendees,
    }


def _build_time_payload(dt_or_date: str, time_zone: Optional[str] = None) -> dict[str, str]:

    if len(dt_or_date) == 10 and dt_or_date.count("-") == 2:
        return {"date": dt_or_date}
    payload: dict[str, str] = {"dateTime": dt_or_date}
    if time_zone:
        payload["timeZone"] = time_zone
    return payload


class CalendarService:
    def __init__(self, db: AsyncSession, user_id: uuid.UUID) -> None:
        self.db = db
        self.user_id = user_id

    async def _auth_headers(self) -> dict[str, str]:
        access_token = await get_valid_google_access_token(self.db, self.user_id)
        return {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        allow_204: bool = False,
    ) -> Optional[dict[str, Any]]:
        headers = await self._auth_headers()
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.request(method, url, headers=headers, params=params, json=json_body)

        if allow_204 and resp.status_code in (200, 204):
            return None

        if resp.status_code >= 400:
            detail = resp.text
            try:
                err_json = resp.json()
                detail = err_json.get("error", {}).get("message", detail)
            except ValueError:
                pass
            raise HTTPException(
                status_code=resp.status_code if resp.status_code < 500 else status.HTTP_502_BAD_GATEWAY,
                detail=f"Google Calendar API error: {detail}",
            )

        return resp.json()

    async def list_events(
        self,
        *,
        time_min: Optional[str] = None,
        time_max: Optional[str] = None,
        max_results: int = 20,
        query: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": max_results,
        }
        if time_min:
            params["timeMin"] = time_min
        if time_max:
            params["timeMax"] = time_max
        if query:
            params["q"] = query

        data = await self._request("GET", GOOGLE_CALENDAR_EVENTS_URL, params=params) or {}
        items = data.get("items", [])
        return [_normalize_event(item) for item in items]

    async def create_event(
        self,
        *,
        summary: str,
        start: str,
        end: str,
        description: Optional[str] = None,
        location: Optional[str] = None,
        time_zone: Optional[str] = None,
        attendee_emails: Optional[list[str]] = None,
        create_meet_link: bool = True,
        send_updates: str = "all",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "summary": summary,
            "start": _build_time_payload(start, time_zone),
            "end": _build_time_payload(end, time_zone),
        }
        if description is not None:
            body["description"] = description
        if location is not None:
            body["location"] = location
        if attendee_emails:
            body["attendees"] = [{"email": email.strip()} for email in attendee_emails if email.strip()]

        params: dict[str, Any] = {}
        if create_meet_link:
            params["conferenceDataVersion"] = 1
            body["conferenceData"] = {
                "createRequest": {
                    "requestId": str(uuid.uuid4()),
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            }
        if attendee_emails:
            params["sendUpdates"] = send_updates

        created = await self._request("POST", GOOGLE_CALENDAR_EVENTS_URL, params=params, json_body=body)
        return _normalize_event(created or {})

    async def reschedule_event(
        self,
        event_id: str,
        *,
        start: Optional[str] = None,
        end: Optional[str] = None,
        summary: Optional[str] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        time_zone: Optional[str] = None,
        attendee_emails: Optional[list[str]] = None,
        send_updates: str = "all",
    ) -> dict[str, Any]:
        url = f"{GOOGLE_CALENDAR_EVENTS_URL}/{event_id}"
        patch_body: dict[str, Any] = {}

        if start is not None:
            patch_body["start"] = _build_time_payload(start, time_zone)
        if end is not None:
            patch_body["end"] = _build_time_payload(end, time_zone)
        if summary is not None:
            patch_body["summary"] = summary
        if description is not None:
            patch_body["description"] = description
        if location is not None:
            patch_body["location"] = location
        if attendee_emails is not None:
            patch_body["attendees"] = [{"email": email.strip()} for email in attendee_emails if email.strip()]

        params: dict[str, Any] = {"conferenceDataVersion": 1}
        if attendee_emails is not None or start is not None or end is not None:
            params["sendUpdates"] = send_updates

        updated = await self._request("PATCH", url, params=params, json_body=patch_body)
        return _normalize_event(updated or {})

    async def cancel_event(self, event_id: str, *, send_updates: str = "all") -> dict[str, Any]:
        url = f"{GOOGLE_CALENDAR_EVENTS_URL}/{event_id}"
        await self._request("DELETE", url, params={"sendUpdates": send_updates}, allow_204=True)
        return {"cancelled": True, "event_id": event_id}