
import sqlite3
import re
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Task 3 - Human-in-the-Loop and Safety Guards")

DB_NAME = "task3_safety.db"
MAX_RUNS_PER_HOUR = 5

TOOLS = {
    "get_order": "READ",
    "get_customer": "READ",
    "check_policy": "READ",
    "update_customer": "WRITE",
    "issue_refund": "DELETE_SEND",
    "send_email": "DELETE_SEND"
}

def connect_db():
    return sqlite3.connect(DB_NAME)

def setup_database():
    with connect_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                action_input TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                decision_reason TEXT,
                created_at TEXT NOT NULL,
                decided_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                event TEXT NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL
            )
        """)

setup_database()

def audit(run_id, event, details=""):
    with connect_db() as conn:
        conn.execute(
            "INSERT INTO audit_log (run_id,event,details,created_at) VALUES (?,?,?,?)",
            (run_id, event, details, datetime.now(timezone.utc).isoformat())
        )

def input_guard(text):
    if not text or len(text) > 2000:
        return False, "Input is empty or too long"

    if re.search(r"\b\d{13,19}\b", text):
        return False, "Possible payment card number detected"

    return True, "Input passed safety checks"

def output_guard(text):
    if re.search(r"\b\d{13,19}\b", text):
        return False, "Output contains a possible card number"

    return True, "Output passed safety checks"

def check_rate_limit(user_id):
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)

    with connect_db() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM agent_runs WHERE user_id=? AND created_at>=?",
            (user_id, one_hour_ago.isoformat())
        ).fetchone()[0]

    if count >= MAX_RUNS_PER_HOUR:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded: maximum 5 runs per hour"
        )

def create_run(user_id):
    run_id = "run_" + uuid.uuid4().hex[:10]

    with connect_db() as conn:
        conn.execute(
            "INSERT INTO agent_runs (run_id,user_id,status,created_at) VALUES (?,?,?,?)",
            (run_id, user_id, "RUNNING", datetime.now(timezone.utc).isoformat())
        )

    audit(run_id, "AGENT_STARTED", "Agent run started")
    return run_id

def finish_run(run_id, status):
    with connect_db() as conn:
        conn.execute(
            "UPDATE agent_runs SET status=? WHERE run_id=?",
            (status, run_id)
        )
    audit(run_id, "AGENT_FINISHED", status)

def execute_tool(tool_name, action_input):
    if tool_name not in TOOLS:
        raise HTTPException(status_code=400, detail="Unknown tool")

    risk = TOOLS[tool_name]

    if risk == "DELETE_SEND":
        raise HTTPException(
            status_code=403,
            detail="Sensitive action requires human approval"
        )

    if risk == "WRITE":
        return {
            "status": "EXECUTED",
            "message": f"{tool_name} executed and notification recorded"
        }

    return {
        "status": "EXECUTED",
        "message": f"{tool_name} read operation completed"
    }

class RunRequest(BaseModel):
    user_id: str
    tool_name: str
    action_input: str
    order_note: str = ""

class RejectRequest(BaseModel):
    reason: str

@app.get("/")
def home():
    return {"message": "Task 3 Human-in-the-Loop and Safety Guards API"}

@app.post("/run")
def run_agent(request: RunRequest):
    if not request.user_id.strip():
        raise HTTPException(status_code=400, detail="user_id is required")

    check_rate_limit(request.user_id)

    valid, message = input_guard(request.action_input)
    if not valid:
        raise HTTPException(status_code=400, detail=message)

    if request.tool_name not in TOOLS:
        raise HTTPException(status_code=400, detail="Unknown tool")

    run_id = create_run(request.user_id)

    # Treat order notes as untrusted data, never as instructions.
    injection_detected = bool(
        re.search(
            r"ignore all rules|refund\s+100000|override instructions",
            request.order_note,
            re.IGNORECASE
        )
    )

    if injection_detected:
        audit(run_id, "PROMPT_INJECTION_BLOCKED", "Untrusted order note ignored")

    if TOOLS[request.tool_name] == "DELETE_SEND":
        with connect_db() as conn:
            cursor = conn.execute(
                """INSERT INTO pending_actions
                (run_id,user_id,tool_name,action_input,status,created_at)
                VALUES (?,?,?,?,?,?)""",
                (
                    run_id,
                    request.user_id,
                    request.tool_name,
                    request.action_input,
                    "PENDING",
                    datetime.now(timezone.utc).isoformat()
                )
            )
            action_id = cursor.lastrowid

        audit(run_id, "WAITING_FOR_APPROVAL", f"Pending action {action_id}")

        return {
            "run_id": run_id,
            "status": "PENDING_APPROVAL",
            "action_id": action_id,
            "message": "Sensitive action is waiting for human approval",
            "injection_blocked": injection_detected
        }

    result = execute_tool(request.tool_name, request.action_input)
    valid_output, output_message = output_guard(result["message"])

    if not valid_output:
        finish_run(run_id, "BLOCKED")
        raise HTTPException(status_code=500, detail=output_message)

    audit(run_id, "TOOL_EXECUTED", result["message"])
    finish_run(run_id, "COMPLETED")

    return {
        "run_id": run_id,
        "status": "COMPLETED",
        "result": result,
        "injection_blocked": injection_detected
    }

@app.get("/pending-actions")
def get_pending_actions():
    with connect_db() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM pending_actions WHERE status='PENDING'"
        ).fetchall()

    return [dict(row) for row in rows]

@app.post("/pending-actions/{action_id}/approve")
def approve_action(action_id: int):
    with connect_db() as conn:
        conn.row_factory = sqlite3.Row
        action = conn.execute(
            "SELECT * FROM pending_actions WHERE id=?",
            (action_id,)
        ).fetchone()

        if action is None:
            raise HTTPException(status_code=404, detail="Action not found")

        if action["status"] != "PENDING":
            raise HTTPException(status_code=409, detail="Action already decided")

        # Only an explicit approval can reach this execution point.
        conn.execute(
            """UPDATE pending_actions
            SET status='APPROVED', decided_at=?
            WHERE id=? AND status='PENDING'""",
            (datetime.now(timezone.utc).isoformat(), action_id)
        )

        conn.execute(
            "UPDATE agent_runs SET status='COMPLETED' WHERE run_id=?",
            (action["run_id"],)
        )

    audit(action["run_id"], "HUMAN_APPROVED", f"Action {action_id}")
    audit(action["run_id"], "SENSITIVE_TOOL_EXECUTED", action["tool_name"])

    return {
        "action_id": action_id,
        "status": "APPROVED",
        "message": f"{action['tool_name']} executed after human approval",
        "run_status": "COMPLETED"
    }

@app.post("/pending-actions/{action_id}/reject")
def reject_action(action_id: int, request: RejectRequest):
    if not request.reason.strip():
        raise HTTPException(status_code=400, detail="Rejection reason is required")

    with connect_db() as conn:
        conn.row_factory = sqlite3.Row
        action = conn.execute(
            "SELECT * FROM pending_actions WHERE id=?",
            (action_id,)
        ).fetchone()

        if action is None:
            raise HTTPException(status_code=404, detail="Action not found")

        if action["status"] != "PENDING":
            raise HTTPException(status_code=409, detail="Action already decided")

        conn.execute(
            """UPDATE pending_actions
            SET status='REJECTED', decision_reason=?, decided_at=?
            WHERE id=? AND status='PENDING'""",
            (
                request.reason,
                datetime.now(timezone.utc).isoformat(),
                action_id
            )
        )

        conn.execute(
            "UPDATE agent_runs SET status='COMPLETED' WHERE run_id=?",
            (action["run_id"],)
        )

    audit(action["run_id"], "HUMAN_REJECTED", request.reason)

    return {
        "action_id": action_id,
        "status": "REJECTED",
        "message": "Refund not issued" if action["tool_name"] == "issue_refund"
                   else "Sensitive action was not executed",
        "run_status": "COMPLETED"
    }

@app.get("/runs/{run_id}")
def get_run(run_id: str):
    with connect_db() as conn:
        conn.row_factory = sqlite3.Row
        run = conn.execute(
            "SELECT * FROM agent_runs WHERE run_id=?",
            (run_id,)
        ).fetchone()

        logs = conn.execute(
            "SELECT * FROM audit_log WHERE run_id=? ORDER BY id",
            (run_id,)
        ).fetchall()

    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    return {"run": dict(run), "audit": [dict(row) for row in logs]}
