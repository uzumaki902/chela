from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.services.calendar_service import CalendarService

router = APIRouter()


class CreateEventRequest(BaseModel):
    summary: str = Field(..., min_length=1, max_length=500)
    start: str = Field(..., description="ISO 8601 datetime (e.g. 2026-12-10T10:00:00+05:30) or YYYY-MM-DD")
    end: str = Field(..., description="ISO 8601 datetime or YYYY-MM-DD")
    description: Optional[str] = None
    location: Optional[str] = None
    time_zone: Optional[str] = Field(default=None, description="IANA timezone, e.g. Asia/Kolkata")
    attendee_emails: list[str] = Field(default_factory=list)
    create_meet_link: bool = True
    send_updates: Literal["all", "externalOnly", "none"] = "all"


class RescheduleEventRequest(BaseModel):
    start: Optional[str] = None
    end: Optional[str] = None
    summary: Optional[str] = Field(default=None, min_length=1, max_length=500)
    description: Optional[str] = None
    location: Optional[str] = None
    time_zone: Optional[str] = None
    attendee_emails: Optional[list[str]] = None
    send_updates: Literal["all", "externalOnly", "none"] = "all"


@router.get("/events")
async def list_calendar_events(
    time_min: Optional[str] = Query(default=None),
    time_max: Optional[str] = Query(default=None),
    max_results: int = Query(default=20, ge=1, le=100),
    q: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = CalendarService(db, current_user.id)
    events = await service.list_events(
        time_min=time_min,
        time_max=time_max,
        max_results=max_results,
        query=q,
    )
    return {"events": events, "count": len(events)}


@router.post("/events", status_code=201)
async def create_calendar_event(
    payload: CreateEventRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = CalendarService(db, current_user.id)
    event = await service.create_event(
        summary=payload.summary,
        start=payload.start,
        end=payload.end,
        description=payload.description,
        location=payload.location,
        time_zone=payload.time_zone,
        attendee_emails=payload.attendee_emails,
        create_meet_link=payload.create_meet_link,
        send_updates=payload.send_updates,
    )
    return {"event": event}


@router.patch("/events/{event_id}")
async def reschedule_calendar_event(
    event_id: str,
    payload: RescheduleEventRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = CalendarService(db, current_user.id)
    event = await service.reschedule_event(
        event_id,
        start=payload.start,
        end=payload.end,
        summary=payload.summary,
        description=payload.description,
        location=payload.location,
        time_zone=payload.time_zone,
        attendee_emails=payload.attendee_emails,
        send_updates=payload.send_updates,
    )
    return {"event": event}


@router.delete("/events/{event_id}")
async def cancel_calendar_event(
    event_id: str,
    send_updates: Literal["all", "externalOnly", "none"] = Query(default="all"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = CalendarService(db, current_user.id)
    return await service.cancel_event(event_id, send_updates=send_updates)