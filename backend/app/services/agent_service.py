import json
import uuid
from datetime import datetime
from typing import Any, AsyncGenerator
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.conversation import Message
from app.models.user import User
from app.services.calendar_service import CalendarService
from app.services.memory_service import MemoryService

_client = genai.Client(api_key=settings.GEMINI_API_KEY)

CALENDAR_TOOLS = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="list_events",
            description="List upcoming or filtered events from the user's primary Google Calendar.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "time_min": types.Schema(type=types.Type.STRING, description="ISO 8601 lower bound timestamp"),
                    "time_max": types.Schema(type=types.Type.STRING, description="ISO 8601 upper bound timestamp"),
                    "max_results": types.Schema(type=types.Type.INTEGER, description="Max events to return (default 20)"),
                    "query": types.Schema(type=types.Type.STRING, description="Free-text search filter"),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="create_event",
            description="Create a new Google Calendar meeting with optional Google Meet link and attendee invites.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "summary": types.Schema(type=types.Type.STRING, description="Meeting title"),
                    "start": types.Schema(type=types.Type.STRING, description="ISO 8601 start datetime with offset"),
                    "end": types.Schema(type=types.Type.STRING, description="ISO 8601 end datetime with offset"),
                    "description": types.Schema(type=types.Type.STRING),
                    "location": types.Schema(type=types.Type.STRING),
                    "time_zone": types.Schema(type=types.Type.STRING, description="IANA timezone e.g. Asia/Kolkata"),
                    "attendee_emails": types.Schema(
                        type=types.Type.ARRAY,
                        items=types.Schema(type=types.Type.STRING),
                    ),
                    "create_meet_link": types.Schema(type=types.Type.BOOLEAN),
                },
                required=["summary", "start", "end"],
            ),
        ),
        types.FunctionDeclaration(
            name="reschedule_event",
            description="Reschedule or update an existing Google Calendar event by event_id.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "event_id": types.Schema(type=types.Type.STRING),
                    "start": types.Schema(type=types.Type.STRING),
                    "end": types.Schema(type=types.Type.STRING),
                    "summary": types.Schema(type=types.Type.STRING),
                    "description": types.Schema(type=types.Type.STRING),
                    "location": types.Schema(type=types.Type.STRING),
                    "time_zone": types.Schema(type=types.Type.STRING),
                    "attendee_emails": types.Schema(
                        type=types.Type.ARRAY,
                        items=types.Schema(type=types.Type.STRING),
                    ),
                },
                required=["event_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="cancel_event",
            description="Cancel/delete an existing Google Calendar event by event_id.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "event_id": types.Schema(type=types.Type.STRING),
                },
                required=["event_id"],
            ),
        ),
    ]
)

STATUS_LABELS = {
    "list_events": "Checking your calendar...",
    "create_event": "Booking meeting slot...",
    "reschedule_event": "Rescheduling meeting...",
    "cancel_event": "Canceling meeting...",
}


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, default=str)}\n\n"


class CalendarAgentService:
    def __init__(self, db: AsyncSession, user: User) -> None:
        self.db = db
        self.user = user
        self.calendar = CalendarService(db, user.id)
        self.memory = MemoryService(db, user.id)

    async def _execute_tool(self, name: str, args: dict[str, Any]) -> Any:
        if name == "list_events":
            return await self.calendar.list_events(
                time_min=args.get("time_min"),
                time_max=args.get("time_max"),
                max_results=int(args.get("max_results", 20)),
                query=args.get("query"),
            )
        if name == "create_event":
            return await self.calendar.create_event(
                summary=args["summary"],
                start=args["start"],
                end=args["end"],
                description=args.get("description"),
                location=args.get("location"),
                time_zone=args.get("time_zone", "Asia/Kolkata"),
                attendee_emails=args.get("attendee_emails"),
                create_meet_link=args.get("create_meet_link", True),
            )
        if name == "reschedule_event":
            return await self.calendar.reschedule_event(
                args["event_id"],
                start=args.get("start"),
                end=args.get("end"),
                summary=args.get("summary"),
                description=args.get("description"),
                location=args.get("location"),
                time_zone=args.get("time_zone"),
                attendee_emails=args.get("attendee_emails"),
            )
        if name == "cancel_event":
            return await self.calendar.cancel_event(args["event_id"])
        raise ValueError(f"Unknown tool: {name}")

    async def stream_turn(
        self,
        *,
        conversation_id: uuid.UUID,
        history: list[Message],
        user_message: str,
    ) -> AsyncGenerator[str, None]:
        yield _sse({"type": "status", "message": "Recalling preferences..."})
        memories = await self.memory.search_memories(user_message, limit=5)
        memory_block = (
            "\n".join(f"- {m.content}" for m in memories)
            if memories
            else "No stored scheduling preferences yet."
        )

        now_ist = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
        system_instruction = (
            f"You are Chela, an intelligent calendar scheduling assistant for {self.user.name or self.user.email}.\n"
            f"Current local date & time (Asia/Kolkata, IST +05:30): {now_ist}.\n"
            "Always check existing events before booking if there could be a conflict, and respect the user's "
            "stored preferences below unless explicitly overridden:\n"
            f"{memory_block}\n\n"
            "When creating or rescheduling events, pass full ISO 8601 timestamps with +05:30 offset (unless the user "
            "specifies another timezone). Include the Google Meet link and event details clearly in your final response."
        )

        contents: list[types.Content] = []
        for msg in history[-12:]:
            role = "model" if msg.role == "assistant" else "user"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg.content)]))
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[CALENDAR_TOOLS],
            temperature=0.2,
        )

        executed_tools: list[dict[str, Any]] = []
        final_text = ""

        # Tool-calling loop
        for _ in range(5):
            response = await _client.aio.models.generate_content(
                model=settings.GEMINI_CHAT_MODEL,
                contents=contents,
                config=config,
            )
            candidate = response.candidates[0]
            model_content = candidate.content
            contents.append(model_content)

            fn_calls = [p.function_call for p in (model_content.parts or []) if p.function_call]
            if not fn_calls:
                final_text = response.text or ""
                break

            fn_response_parts: list[types.Part] = []
            for fc in fn_calls:
                tool_name = fc.name
                tool_args = dict(fc.args or {})
                yield _sse({"type": "status", "message": STATUS_LABELS.get(tool_name, f"Running {tool_name}...")})

                try:
                    result = await self._execute_tool(tool_name, tool_args)
                except Exception as exc:
                    result = {"error": str(exc)}

                executed_tools.append({"tool": tool_name, "args": tool_args, "result": result})
                yield _sse({"type": "tool_result", "tool": tool_name, "data": result})

                fn_response_parts.append(
                    types.Part.from_function_response(
                        name=tool_name,
                        response={"result": result},
                    )
                )

            contents.append(types.Content(role="user", parts=fn_response_parts))

        # Stream the final reply in clean chunks
        if final_text:
            chunk_size = 24
            for i in range(0, len(final_text), chunk_size):
                yield _sse({"type": "token", "content": final_text[i : i + chunk_size]})

        assistant_msg = Message(
            conversation_id=conversation_id,
            role="assistant",
            content=final_text or "Done.",
            tool_calls=executed_tools or None,
        )
        self.db.add(assistant_msg)

        new_memories = await self.memory.extract_and_store_preferences(user_message, final_text)
        if new_memories:
            yield _sse({"type": "memory_saved", "memories": new_memories})

        await self.db.commit()
        yield _sse({"type": "done", "conversation_id": str(conversation_id)})