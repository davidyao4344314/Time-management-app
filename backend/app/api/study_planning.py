"""HTTP interface for proactive study planning."""

from contextlib import closing
from datetime import date
from sqlite3 import Error as SQLiteError

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.app.database import create_connection
from backend.app.planner import study_planning
from backend.app.planner.study_sessions import SessionNotFoundError

router = APIRouter(prefix="/study-planning")


def call_service(function, *args):
    try:
        with closing(create_connection()) as connection, connection:
            connection.execute("BEGIN")
            return function(connection, *args)
    except SessionNotFoundError as error:
        raise HTTPException(404, str(error)) from None
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    except SQLiteError:
        raise HTTPException(500, "Could not access study planning data. Please try again.") from None


@router.get("/exam-gaps")
def exam_gaps():
    return call_service(study_planning.exam_gaps)


@router.get("/recovery/{activity_id}/{session_date}")
def recovery_slots(activity_id: int, session_date: date):
    return call_service(study_planning.recovery_slots, activity_id, session_date)


class GoalSubject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=1, max_length=100)


class GoalRequest(GoalSubject):
    target_minutes: int = Field(strict=True, ge=1, le=10080)


@router.get("/goals")
def weekly_goals():
    return call_service(study_planning.weekly_goals)


@router.put("/goals", status_code=204)
def save_goal(body: GoalRequest):
    call_service(study_planning.save_goal, body.subject, body.target_minutes)
    return Response(status_code=204)


@router.delete("/goals", status_code=204)
def remove_goal(body: GoalSubject):
    call_service(study_planning.remove_goal, body.subject)
    return Response(status_code=204)
