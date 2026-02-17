import os
import asyncio
import json
import uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # we'll restrict later
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class Step(BaseModel):
    step_type: str
    order: int
    name: Optional[str] = None
    description: Optional[str] = None
    config: Dict[str, Any]
    next_step_id: Optional[str] = None
    error_step_id: Optional[str] = None
    is_active: bool = True

class FlowConfig(BaseModel):
    steps: List[Step]

class VoiceFlow(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    language: str = "en"
    voice_tone: Optional[str] = None
    voice_name: Optional[str] = None
    escalation_enabled: bool = False
    escalation_extension: Optional[str] = None
    escalation_condition: Optional[str] = None
    is_default: bool = False
    config: FlowConfig
    is_active: bool = True

class LoginRequest(BaseModel):
    username: str
    password: str


class ResponseTemplate(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    content: str
    variables: List[str] = Field(default_factory=list)
    version: int = 1
    is_active: bool = True


class TransferRule(BaseModel):
    id: Optional[str] = None
    name: str
    condition: Optional[str] = None
    target_extension: Optional[str] = None
    priority: int = 0
    is_active: bool = True
    condition_type: Optional[str] = "custom"
    condition_config: Dict[str, Any] = Field(default_factory=dict)
    action: Optional[str] = "transfer"


class UserRecord(BaseModel):
    id: Optional[str] = None
    username: str
    email: Optional[str] = None
    role: str = "agent"
    is_active: bool = True
    password: Optional[str] = None

@app.post("/api/auth/login")
async def login(req: LoginRequest):
    # Mock login for now
    return {
        "access_token": "mock-token-123",
        "user": {
            "id": 1,
            "username": req.username,
            "role": "admin"
        }
    }

@app.get("/api/auth/me")
async def get_me():
    return {
        "id": 1,
        "username": "admin",
        "role": "admin"
    }

@app.get("/")
async def root():
    """Simple health/status endpoint for load balancers and sanity checks."""
    return {
        "status": "ok",
        "service": "emma-backend",
        "version": "1.0",
    }

# Emma Configuration API
from config_manager import ConfigManager, EmmaConfig
import redis

# Initialize Redis and Config Manager
redis_client = None
_memory_store: Dict[str, Any] = {
    "responses": {},
    "rules": {},
    "users": {},
    "settings": {},
}

try:
    redis_client = redis.Redis(host=os.getenv("REDIS_HOST", "redis"), port=6379, decode_responses=True)
    redis_client.ping()
    config_manager = ConfigManager(redis_client)
except Exception as e:
    print(f"Redis connection failed: {e}. Using environment variables only.")
    config_manager = ConfigManager(None)


def _key_prefix(resource: str) -> str:
    return f"{resource}:"


def _save_resource(resource: str, resource_id: str, payload: Dict[str, Any]) -> None:
    if redis_client:
        redis_client.set(f"{_key_prefix(resource)}{resource_id}", json.dumps(payload))
        return
    _memory_store[resource][resource_id] = payload


def _get_resource(resource: str, resource_id: str) -> Optional[Dict[str, Any]]:
    if redis_client:
        data = redis_client.get(f"{_key_prefix(resource)}{resource_id}")
        return json.loads(data) if data else None
    return _memory_store[resource].get(resource_id)


def _list_resources(resource: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if redis_client:
        for key in redis_client.keys(f"{_key_prefix(resource)}*"):
            data = redis_client.get(key)
            if data:
                items.append(json.loads(data))
    else:
        items = list(_memory_store[resource].values())
    items.sort(key=lambda x: x.get("name", "").lower())
    return items


def _delete_resource(resource: str, resource_id: str) -> None:
    if redis_client:
        redis_client.delete(f"{_key_prefix(resource)}{resource_id}")
        return
    _memory_store[resource].pop(resource_id, None)

@app.get("/api/config/emma")
async def get_emma_config():
    """Get current Emma configuration"""
    config = config_manager.get_config()
    return config.model_dump()

@app.post("/api/config/emma")
async def update_emma_config(config: EmmaConfig):
    """Update Emma configuration"""
    success = config_manager.update_config(config)
    if success:
        return {"status": "success", "message": "Configuration updated successfully"}
    else:
        return {"status": "error", "message": "Failed to update configuration"}

@app.get("/api/config/emma/presets")
async def get_emma_presets():
    """Get personality presets"""
    return ConfigManager.get_presets()

@app.post("/api/config/emma/reset")
async def reset_emma_config():
    """Reset Emma configuration to defaults"""
    config = config_manager.reset_to_defaults()
    return {"status": "success", "config": config.model_dump()}


@app.get("/api/settings/")
async def get_settings():
    return _memory_store["settings"] if not redis_client else (json.loads(redis_client.get("app:settings") or "{}"))


@app.put("/api/settings/")
async def update_settings(settings: Dict[str, Any]):
    if redis_client:
        redis_client.set("app:settings", json.dumps(settings))
    else:
        _memory_store["settings"] = settings
    return {"status": "success", "settings": settings}


@app.get("/api/responses/")
async def list_responses():
    return _list_resources("responses")


@app.post("/api/responses/")
async def create_response(template: ResponseTemplate):
    template_id = str(uuid.uuid4())
    payload = template.model_dump()
    payload["id"] = template_id
    payload["version"] = payload.get("version", 1)
    payload["is_active"] = payload.get("is_active", True)
    _save_resource("responses", template_id, payload)
    return payload


@app.put("/api/responses/{template_id}")
async def update_response(template_id: str, template: ResponseTemplate):
    payload = template.model_dump()
    payload["id"] = template_id
    existing = _get_resource("responses", template_id)
    if existing:
        payload["version"] = max(int(existing.get("version", 1)), int(payload.get("version", 1)))
    _save_resource("responses", template_id, payload)
    return payload


@app.delete("/api/responses/{template_id}")
async def delete_response(template_id: str):
    _delete_resource("responses", template_id)
    return {"status": "success"}


@app.get("/api/rules/")
async def list_rules():
    return _list_resources("rules")


@app.post("/api/rules/")
async def create_rule(rule: TransferRule):
    rule_id = str(uuid.uuid4())
    payload = rule.model_dump()
    payload["id"] = rule_id
    payload["condition_config"] = payload.get("condition_config") or (
        {"expression": payload.get("condition")} if payload.get("condition") else {}
    )
    _save_resource("rules", rule_id, payload)
    return payload


@app.put("/api/rules/{rule_id}")
async def update_rule(rule_id: str, rule: TransferRule):
    payload = rule.model_dump()
    payload["id"] = rule_id
    payload["condition_config"] = payload.get("condition_config") or (
        {"expression": payload.get("condition")} if payload.get("condition") else {}
    )
    _save_resource("rules", rule_id, payload)
    return payload


@app.delete("/api/rules/{rule_id}")
async def delete_rule(rule_id: str):
    _delete_resource("rules", rule_id)
    return {"status": "success"}


@app.get("/api/users/")
async def list_users():
    users = _list_resources("users")
    if not users:
        default_admin = {
            "id": "admin",
            "username": "admin",
            "email": "admin@example.com",
            "role": "admin",
            "is_active": True,
        }
        _save_resource("users", "admin", default_admin)
        users = [default_admin]
    return users


@app.post("/api/users/")
async def create_user(user: UserRecord):
    user_id = str(uuid.uuid4())
    payload = user.model_dump()
    payload["id"] = user_id
    _save_resource("users", user_id, payload)
    payload.pop("password", None)
    return payload


@app.put("/api/users/{user_id}")
async def update_user(user_id: str, user: UserRecord):
    payload = user.model_dump()
    payload["id"] = user_id
    _save_resource("users", user_id, payload)
    payload.pop("password", None)
    return payload


@app.delete("/api/users/{user_id}")
async def delete_user(user_id: str):
    _delete_resource("users", user_id)
    return {"status": "success"}

# Voice Flow API
@app.get("/api/voice-flows")
async def get_voice_flows():
    """Get all voice flows"""
    if not redis_client:
        return []
    
    flow_keys = redis_client.keys("flow:*")
    flows = []
    for key in flow_keys:
        flow_data = redis_client.get(key)
        if flow_data:
            flows.append(json.loads(flow_data))
    
    # Sort by name
    flows.sort(key=lambda x: x.get('name', ''))
    return flows

@app.post("/api/voice-flows")
async def create_voice_flow(flow: VoiceFlow):
    """Create a new voice flow"""
    import uuid
    flow_id = str(uuid.uuid4())
    flow.id = flow_id
    
    if redis_client:
        redis_client.set(f"flow:{flow_id}", flow.model_dump_json())
    
    return flow.model_dump()

@app.put("/api/voice-flows/{flow_id}")
async def update_voice_flow(flow_id: str, flow: VoiceFlow):
    """Update an existing voice flow"""
    flow.id = flow_id
    if redis_client:
        redis_client.set(f"flow:{flow_id}", flow.model_dump_json())
    return flow.model_dump()

@app.delete("/api/voice-flows/{flow_id}")
async def delete_voice_flow(flow_id: str):
    """Delete (archive) a voice flow"""
    if redis_client:
        redis_client.delete(f"flow:{flow_id}")
    return {"status": "success"}

@app.post("/api/voice-flows/{flow_id}/activate")
async def activate_flow(flow_id: str):
    """Activate a voice flow"""
    if redis_client:
        flow_data = redis_client.get(f"flow:{flow_id}")
        if flow_data:
            flow_dict = json.loads(flow_data)
            flow_dict['is_active'] = True
            redis_client.set(f"flow:{flow_id}", json.dumps(flow_dict))
            return {"status": "success"}
    return {"status": "error", "message": "Flow not found"}

@app.post("/api/voice-flows/{flow_id}/deactivate")
async def deactivate_flow(flow_id: str):
    """Deactivate a voice flow"""
    if redis_client:
        flow_data = redis_client.get(f"flow:{flow_id}")
        if flow_data:
            flow_dict = json.loads(flow_data)
            flow_dict['is_active'] = False
            redis_client.set(f"flow:{flow_id}", json.dumps(flow_dict))
            return {"status": "success"}
    return {"status": "error", "message": "Flow not found"}

@app.post("/api/voice-flows/{flow_id}/clone")
async def clone_flow(flow_id: str):
    """Clone an existing flow"""
    if redis_client:
        flow_data = redis_client.get(f"flow:{flow_id}")
        if flow_data:
            import uuid
            flow_dict = json.loads(flow_data)
            new_id = str(uuid.uuid4())
            flow_dict['id'] = new_id
            flow_dict['name'] = f"{flow_dict['name']} (Clone)"
            redis_client.set(f"flow:{new_id}", json.dumps(flow_dict))
            return {"status": "success", "id": new_id}
    return {"status": "error", "message": "Flow not found"}

# Metrics API (for Dashboard)
@app.get("/api/metrics/overview")
async def get_metrics_overview(hours: int = 24):
    """Get overview metrics for the dashboard"""
    return {
        "active_calls": 0,
        "total_calls": 0,
        "completed_calls": 0,
        "failed_calls": 0,
        "success_rate": 0.0,
        "avg_duration_seconds": 0.0,
        "total_duration": 0,
        "transfer_rate": 0.0,
        "total_transfers": 0,
        "avg_response_time": 0.0,
        "avg_turns_per_call": 0.0,
        "asr_accuracy": 0.0,
        "llm_latency": 0.0,
        "tts_renders": 0,
        "recent_calls": []
    }

@app.get("/api/metrics/calls-per-hour")
async def get_calls_per_hour(hours: int = 24):
    """Get calls per hour data for chart"""
    return []

@app.get("/api/metrics/intent-distribution")
async def get_intent_distribution(hours: int = 24):
    """Get intent distribution data for chart"""
    return []

# Calls API
@app.get("/api/calls/active")
async def get_active_calls():
    """List all active calls"""
    return []

@app.get("/api/calls")
async def list_calls():
    """List all calls"""
    return []

# Shared HTTP Client
from shared import close_clients

@app.on_event("shutdown")
async def shutdown_event():
    await close_clients()

from orchestrator import Orchestrator

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    print("Client connected")
    orchestrator = Orchestrator(websocket, config_manager)
    
    try:
        while True:
            message = await websocket.receive()
            await orchestrator.handle_message(message)
                
    except WebSocketDisconnect:
        print("Client disconnected")
    except Exception as e:
        print(f"Error: {e}")
        await websocket.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
