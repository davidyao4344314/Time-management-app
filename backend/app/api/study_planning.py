"""HTTP interface for proactive study planning."""

from contextlib import closing
from sqlite3 import Error as SQLiteError

from fastapi import APIRouter, HTTPException

from backend.app.database import create_connection
from backend.app.planner import study_planning

router = APIRouter(prefix="/study-planning")


def call_service(function, *args):
    try:
        with closing(create_connection()) as connection, connection:
            connection.execute("BEGIN")
            return function(connection, *args)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    except SQLiteError:
        raise HTTPException(500, "Could not access study planning data. Please try again.") from None


@router.get("/exam-gaps")
def exam_gaps():
    return call_service(study_planning.exam_gaps)
