"""
Third Hand - backend.

Two jobs:
  1. Mint short-lived ElevenLabs conversation tokens so the API key never
     reaches the browser.
  2. Serve the SERVER TOOLS (ElevenLabs calls these "webhook tools") that the
     voice agent hits over HTTP: procedure lookup, part lookup, ordering,
     and writing the service record.

Everything is scoped to a MACHINE. data/<machine>/parts.json and
data/<machine>/procedures.json are the only things that know what the machine
is - add a folder, add a machine. The tools do not change.

Run:
    uvicorn main:app --reload --port 8000
Expose to ElevenLabs:
    ngrok http 8000        (paste the https URL into each webhook tool)
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

DATA = Path(__file__).parent / "data"

# ---------------------------------------------------------------------------
# Load every machine folder under data/
# ---------------------------------------------------------------------------
MACHINE_NAMES = {
    "printer": "Ender-3 class FDM printer",
    "mri": "1.5T Superconducting MRI",
    "pump": "End-Suction Centrifugal Pump",
}

MACHINES: Dict[str, Dict[str, Any]] = {}
for folder in sorted(p for p in DATA.iterdir() if p.is_dir()):
    MACHINES[folder.name] = {
        "id": folder.name,
        "name": MACHINE_NAMES.get(folder.name, folder.name),
        "parts": json.loads((folder / "parts.json").read_text()),
        "procedures": json.loads((folder / "procedures.json").read_text()),
    }

DEFAULT_MACHINE = "printer" if "printer" in MACHINES else next(iter(MACHINES))

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_AGENT_ID = os.getenv("ELEVENLABS_AGENT_ID", "")
TOOL_SECRET = os.getenv("TOOL_SECRET", "third-hand-dev")

app = FastAPI(title="Third Hand")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # hackathon setting. Tighten for anything real.
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------
# In-memory session state. The frontend polls /api/session so the on-screen
# cart and service log update the moment the agent calls a server tool.
# --------------------------------------------------------------------------
SESSION: Dict[str, Any] = {
    "session_id": uuid.uuid4().hex[:8],
    "machine": DEFAULT_MACHINE,
    "cart": [],          # [{part_id, name, sku, qty, price_inr, order_id}]
    "log": [],           # [{ts, kind, detail}]
    "procedure": None,   # the active procedure dict
    "reports": {},       # session_id -> report
}


def _log(kind: str, detail: str) -> None:
    SESSION["log"].append({"ts": time.time(), "kind": kind, "detail": detail})
    SESSION["log"][:] = SESSION["log"][-60:]


def _auth(secret: Optional[str]) -> None:
    """ElevenLabs webhook tools send this as a custom header. Keeps randoms off
    your ngrok URL. Set header  X-Tool-Secret  in every webhook tool config."""
    if TOOL_SECRET and secret != TOOL_SECRET:
        raise HTTPException(status_code=401, detail="bad tool secret")


def _machine(requested: Optional[str]) -> Dict[str, Any]:
    """Tools may name a machine explicitly. If they don't, use whatever the
    browser last switched to. The agent should rarely need to pass it."""
    key = (requested or "").strip().lower()
    if key in MACHINES:
        if key != SESSION["machine"]:
            SESSION["machine"] = key
            _log("machine", MACHINES[key]["name"])
        return MACHINES[key]
    return MACHINES[SESSION["machine"]]


# --------------------------------------------------------------------------
# 1. Token minting  (browser -> here -> ElevenLabs)
# --------------------------------------------------------------------------
@app.get("/api/token")
async def conversation_token() -> Dict[str, str]:
    """WebRTC conversation token. The browser never sees ELEVENLABS_API_KEY."""
    if not ELEVENLABS_API_KEY or not ELEVENLABS_AGENT_ID:
        raise HTTPException(500, "Set ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID in backend/.env")
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(
            "https://api.elevenlabs.io/v1/convai/conversation/token",
            params={"agent_id": ELEVENLABS_AGENT_ID},
            headers={"xi-api-key": ELEVENLABS_API_KEY},
        )
    if r.status_code != 200:
        raise HTTPException(r.status_code, f"ElevenLabs token error: {r.text}")
    body = r.json()
    return {"token": body["token"], "conversation_id": body.get("conversation_id", "")}


@app.get("/api/signed-url")
async def signed_url() -> Dict[str, str]:
    """WebSocket fallback, in case WebRTC is blocked on the venue wifi.
    Swap the frontend to  startSession({ signedUrl })  if you need this."""
    if not ELEVENLABS_API_KEY or not ELEVENLABS_AGENT_ID:
        raise HTTPException(500, "Set ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID in backend/.env")
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(
            "https://api.elevenlabs.io/v1/convai/conversation/get-signed-url",
            params={"agent_id": ELEVENLABS_AGENT_ID},
            headers={"xi-api-key": ELEVENLABS_API_KEY},
        )
    if r.status_code != 200:
        raise HTTPException(r.status_code, f"ElevenLabs signed-url error: {r.text}")
    return {"signed_url": r.json()["signed_url"]}


# --------------------------------------------------------------------------
# 2. Server tools called by the agent
# --------------------------------------------------------------------------
class SymptomIn(BaseModel):
    symptom: str = Field(..., description="What the technician described, in their own words")
    machine: Optional[str] = Field(None, description="printer | mri. Omit to use what is on screen.")


@app.post("/api/tools/get_procedure")
async def get_procedure(body: SymptomIn, x_tool_secret: Optional[str] = Header(None)):
    """Fuzzy-match a spoken complaint to a repair procedure."""
    _auth(x_tool_secret)
    m = _machine(body.machine)
    q = body.symptom.lower()

    best, best_score = None, 0
    for proc in m["procedures"].values():
        score = 0
        for s in proc["symptoms"]:
            if s in q:
                score += len(s.split()) * 3
            else:
                score += sum(1 for w in s.split() if len(w) > 3 and w in q)
        for w in proc["title"].lower().split():
            if len(w) > 4 and w in q:
                score += 2
        if score > best_score:
            best, best_score = proc, score

    if not best:
        return {
            "found": False,
            "machine": m["id"],
            "message": "No matching procedure. Ask one clarifying question, then try again.",
            "available": [
                {"id": p["id"], "title": p["title"]} for p in m["procedures"].values()
            ],
        }

    SESSION["procedure"] = best
    _log("procedure", best["title"])
    return {
        "found": True,
        "machine": m["id"],
        "machine_name": m["name"],
        "procedure_id": best["id"],
        "title": best["title"],
        "estimated_minutes": best["est_minutes"],
        "safety_warning": best["safety"],
        "total_steps": len(best["steps"]),
        "steps": best["steps"],
        "likely_parts": best["likely_parts"],
        "instruction_to_agent": (
            "Read the safety warning first, before anything else. Then walk the "
            "technician through ONE step at a time. Before speaking each step, call "
            "set_explode with that step's explode value, then focus_part and "
            "highlight_part for that step's part_id, then show_step. "
            "Wait for the technician to confirm the step's check before moving on."
        ),
    }


class PartIn(BaseModel):
    part_id: str = Field(..., description="Part identifier, e.g. nozzle, cold_head, chiller")
    machine: Optional[str] = None


@app.post("/api/tools/lookup_part")
async def lookup_part(body: PartIn, x_tool_secret: Optional[str] = Header(None)):
    _auth(x_tool_secret)
    m = _machine(body.machine)
    part = m["parts"].get(body.part_id.strip().lower())
    if not part:
        return {"found": False, "machine": m["id"], "known_parts": sorted(m["parts"].keys())}
    _log("lookup", part["name"])
    return {"found": True, "machine": m["id"], **part}


class OrderIn(BaseModel):
    part_id: str
    quantity: int = 1
    machine: Optional[str] = None


@app.post("/api/tools/order_part")
async def order_part(body: OrderIn, x_tool_secret: Optional[str] = Header(None)):
    _auth(x_tool_secret)
    m = _machine(body.machine)
    part = m["parts"].get(body.part_id.strip().lower())
    if not part:
        return {"ok": False, "reason": f'unknown part {body.part_id} on {m["name"]}'}
    if part["in_stock"] <= 0 or part["price_inr"] <= 0:
        return {
            "ok": False,
            "reason": f'{part["name"]} is not a field-orderable part.',
            "guidance": part.get("notes", ""),
        }
    qty = max(1, min(body.quantity, part["in_stock"]))
    order_id = "TH-" + uuid.uuid4().hex[:6].upper()
    line = {
        "order_id": order_id,
        "part_id": part["id"],
        "name": part["name"],
        "sku": part["sku"],
        "qty": qty,
        "price_inr": part["price_inr"] * qty,
        "eta_days": part["lead_time_days"],
    }
    SESSION["cart"].append(line)
    _log("order", f'{qty} x {part["name"]} ({order_id})')
    return {
        "ok": True,
        **line,
        "cart_total_inr": sum(c["price_inr"] for c in SESSION["cart"]),
        "message": f'Ordered. {order_id} arrives in {part["lead_time_days"]} days.',
    }


class LogIn(BaseModel):
    summary: str
    root_cause: Optional[str] = None
    steps_completed: Optional[List[str]] = None
    parts_used: Optional[List[str]] = None
    outcome: Optional[str] = "resolved"


@app.post("/api/tools/log_repair")
async def log_repair(body: LogIn, x_tool_secret: Optional[str] = Header(None)):
    """Writes the service record. This is what turns a nice voice demo into a
    product: every session leaves a structured artifact behind."""
    _auth(x_tool_secret)
    sid = SESSION["session_id"]
    m = MACHINES[SESSION["machine"]]
    report = {
        "session_id": sid,
        "created_at": time.time(),
        "machine": m["name"],
        "machine_id": m["id"],
        "procedure": (SESSION["procedure"] or {}).get("title"),
        "summary": body.summary,
        "root_cause": body.root_cause,
        "steps_completed": body.steps_completed or [],
        "parts_used": body.parts_used or [],
        "parts_ordered": SESSION["cart"],
        "outcome": body.outcome,
    }
    SESSION["reports"][sid] = report
    _log("report", f"service record {sid} written")
    return {
        "ok": True,
        "session_id": sid,
        "report_url": f"/api/report/{sid}",
        "message": "Service record saved. Tell the technician it is on screen.",
    }


# --------------------------------------------------------------------------
# 3. Machine selection + frontend read models
# --------------------------------------------------------------------------
class MachineIn(BaseModel):
    machine: str


@app.post("/api/machine")
async def set_machine(body: MachineIn):
    """Called by the browser when the scene switches, so SERVER tools scope to
    the right catalogue without the agent having to name it every time."""
    key = body.machine.strip().lower()
    if key not in MACHINES:
        raise HTTPException(404, f"unknown machine {key}. have: {list(MACHINES)}")
    SESSION["machine"] = key
    SESSION["procedure"] = None
    _log("machine", MACHINES[key]["name"])
    return {"ok": True, "machine": key, "name": MACHINES[key]["name"]}


@app.get("/api/machines")
async def list_machines():
    return {
        "active": SESSION["machine"],
        "machines": [
            {
                "id": m["id"],
                "name": m["name"],
                "parts": len(m["parts"]),
                "procedures": [
                    {"id": p["id"], "title": p["title"]} for p in m["procedures"].values()
                ],
            }
            for m in MACHINES.values()
        ],
    }


@app.get("/api/session")
async def session_state():
    return {
        "session_id": SESSION["session_id"],
        "machine": SESSION["machine"],
        "machine_name": MACHINES[SESSION["machine"]]["name"],
        "cart": SESSION["cart"],
        "cart_total_inr": sum(c["price_inr"] for c in SESSION["cart"]),
        "log": SESSION["log"][-15:],
        "procedure_title": (SESSION["procedure"] or {}).get("title"),
        "report": SESSION["reports"].get(SESSION["session_id"]),
    }


@app.get("/api/report/{sid}")
async def get_report(sid: str):
    r = SESSION["reports"].get(sid)
    if not r:
        raise HTTPException(404, "no report yet")
    return r


@app.post("/api/session/reset")
async def reset():
    SESSION.update(
        session_id=uuid.uuid4().hex[:8], cart=[], log=[], procedure=None, reports={}
    )
    return {"ok": True, "session_id": SESSION["session_id"]}


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "machines": {k: {"parts": len(v["parts"]), "procedures": len(v["procedures"])}
                     for k, v in MACHINES.items()},
        "active": SESSION["machine"],
        "agent_configured": bool(ELEVENLABS_AGENT_ID and ELEVENLABS_API_KEY),
    }
