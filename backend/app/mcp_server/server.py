import hmac
from typing import Any, Optional

from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.user import User
from app.services.calendar_service import CalendarService

mcp = MCPServer(
    "Chela Calendar MCP",
    instructions=(
        "Manage Google Calendar meetings for Chela users: list scheduled meetings, "
        "create meetings with Google Meet links and attendee invites, reschedule events, and cancel events. "
        "Default timezone is Asia/Kolkata (+05:30) unless specified otherwise."
    ),
)


def _verify_mcp_key(api_key: Optional[str]) -> None:
    expected = settings.MCP_API_KEY
    if not expected:
        raise PermissionError("MCP_API_KEY is not configured on the server.")
    if not api_key or not hmac.compare_digest(api_key, expected):
        raise PermissionError("Invalid or missing MCP api_key.")


async def _resolve_user(session, user_email: Optional[str] = None) -> User:
    target_email = user_email or settings.MCP_DEFAULT_USER_EMAIL
    if target_email:
        res = await session.execute(select(User).where(User.email == target_email))
        user = res.scalar_one_or_none()
        if not user:
            raise ValueError(f"No user found with email {target_email}")
        return user

    res = await session.execute(select(User).limit(1))
    user = res.scalar_one_or_none()
    if not user:
        raise ValueError("No users found in database. Complete Google OAuth first.")
    return user


@mcp.tool()
async def list_scheduled_meetings(
    api_key: str,
    time_min: Optional[str] = None,
    time_max: Optional[str] = None,
    max_results: int = 20,
    query: Optional[str] = None,
    user_email: Optional[str] = None,
) -> dict[str, Any]:
    """List upcoming or filtered meetings from the user's primary Google Calendar."""
    _verify_mcp_key(api_key)
    async with AsyncSessionLocal() as session:
        user = await _resolve_user(session, user_email)
        cal = CalendarService(session, user.id)
        events = await cal.list_events(
            time_min=time_min,
            time_max=time_max,
            max_results=max_results,
            query=query,
        )
        return {"user": user.email, "count": len(events), "events": events}


@mcp.tool()
async def create_meeting(
    api_key: str,
    summary: str,
    start: str,
    end: str,
    description: Optional[str] = None,
    location: Optional[str] = None,
    time_zone: str = "Asia/Kolkata",
    attendee_emails: Optional[list[str]] = None,
    create_meet_link: bool = True,
    user_email: Optional[str] = None,
) -> dict[str, Any]:
    """Create a Google Calendar meeting with an optional Google Meet link and email invites."""
    _verify_mcp_key(api_key)
    async with AsyncSessionLocal() as session:
        user = await _resolve_user(session, user_email)
        cal = CalendarService(session, user.id)
        event = await cal.create_event(
            summary=summary,
            start=start,
            end=end,
            description=description,
            location=location,
            time_zone=time_zone,
            attendee_emails=attendee_emails,
            create_meet_link=create_meet_link,
        )
        return {"user": user.email, "event": event}


@mcp.tool()
async def reschedule_meeting(
    api_key: str,
    event_id: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    summary: Optional[str] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    time_zone: Optional[str] = None,
    attendee_emails: Optional[list[str]] = None,
    user_email: Optional[str] = None,
) -> dict[str, Any]:
    """Reschedule or update an existing Google Calendar meeting by event_id."""
    _verify_mcp_key(api_key)
    async with AsyncSessionLocal() as session:
        user = await _resolve_user(session, user_email)
        cal = CalendarService(session, user.id)
        event = await cal.reschedule_event(
            event_id,
            start=start,
            end=end,
            summary=summary,
            description=description,
            location=location,
            time_zone=time_zone,
            attendee_emails=attendee_emails,
        )
        return {"user": user.email, "event": event}


@mcp.tool()
async def cancel_meeting(
    api_key: str,
    event_id: str,
    user_email: Optional[str] = None,
) -> dict[str, Any]:
    """Cancel and delete a Google Calendar meeting by event_id."""
    _verify_mcp_key(api_key)
    async with AsyncSessionLocal() as session:
        user = await _resolve_user(session, user_email)
        cal = CalendarService(session, user.id)
        result = await cal.cancel_event(event_id)
        return {"user": user.email, **result}


if __name__ == "__main__":
    mcp.run()