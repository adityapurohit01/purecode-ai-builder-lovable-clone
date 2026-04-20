import asyncio
import json
import os
import sys
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse
import httpx

# Fix Windows encoding issues
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from agent.orchestrator import Orchestrator, Phase

app = FastAPI(title="Lovable Clone Server")

# Ensure frontend directory exists
frontend_dir = Path(__file__).parent / "frontend"
frontend_dir.mkdir(exist_ok=True)

# Mount static files
app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")


@app.get("/")
async def root():
    """Serve the main UI index.html."""
    index_path = frontend_dir / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>Frontend not built yet. Create frontend/index.html</h1>")

@app.get("/api/projects")
async def list_projects():
    """Return a list of all sandbox projects."""
    from sandbox.manager import SandboxManager
    mgr = SandboxManager()
    return {"projects": mgr.list_projects()}

@app.get("/api/projects/{project_name}/chat")
async def get_project_chat(project_name: str):
    """Return the saved chat history for a project."""
    from sandbox.manager import SandboxManager
    mgr = SandboxManager()
    project_path = mgr.get_project_path(project_name)
    chat_file = project_path / ".lovable" / "chat.json"
    if chat_file.exists():
        return json.loads(chat_file.read_text(encoding="utf-8"))
    
    # For older projects created before the chat feature was added
    has_files = (project_path / "package.json").exists()
    default_phase = "iterating" if has_files else "idle"
    return {"messages": [], "phase": default_phase, "plan": {"project_name": project_name}}

from pydantic import BaseModel
class ChatSync(BaseModel):
    messages: list
    phase: str
    plan: dict | None = None

@app.post("/api/projects/{project_name}/chat")
async def save_project_chat(project_name: str, sync_data: ChatSync):
    """Save the chat history for a project."""
    from sandbox.manager import SandboxManager
    mgr = SandboxManager()
    project_path = mgr.get_project_path(project_name)
    lovable_dir = project_path / ".lovable"
    lovable_dir.mkdir(exist_ok=True)
    chat_file = lovable_dir / "chat.json"
    chat_file.write_text(json.dumps(sync_data.dict(), indent=2), encoding="utf-8")
    return {"status": "ok"}


# HTTPX client for proxying — no base_url, we build full URLs manually
proxy_client = httpx.AsyncClient(timeout=30.0)

@app.api_route("/preview/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"])
async def proxy_preview(request: Request, path: str):
    """
    Transparently proxy all requests under /preview/* to the local Vite dev
    server running at http://127.0.0.1:5173.
    
    Vite is configured with base: '/preview/', so a browser request to
    http://localhost:8000/preview/src/main.jsx needs to arrive at Vite as
    http://127.0.0.1:5173/preview/src/main.jsx.
    """
    # Build the target URL, preserving the /preview/ prefix that Vite expects
    target_url = f"http://127.0.0.1:5173/preview/{path}"
    if request.url.query:
        target_url += f"?{request.url.query}"
    
    # Build clean headers — we must NOT forward the original Host header
    # because it says "localhost:8000", which confuses Vite
    fwd_headers = {}
    for key, value in request.headers.items():
        lower = key.lower()
        # Skip hop-by-hop and host headers
        if lower in ("host", "connection", "transfer-encoding", "keep-alive"):
            continue
        fwd_headers[key] = value
    fwd_headers["host"] = "127.0.0.1:5173"
    
    try:
        r = await proxy_client.request(
            method=request.method,
            url=target_url,
            headers=fwd_headers,
            content=await request.body(),
            follow_redirects=False,
        )
        
        # Build response headers, stripping hop-by-hop headers
        resp_headers = {}
        for key, value in r.headers.items():
            lower = key.lower()
            if lower in ("transfer-encoding", "connection", "content-encoding", "content-length"):
                continue
            resp_headers[key] = value
        
        return StreamingResponse(
            iter([r.content]),
            status_code=r.status_code,
            headers=resp_headers,
        )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return HTMLResponse(
            content="""<html><body style="font-family:system-ui;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;background:#f8fafc">
            <div style="text-align:center">
                <div style="font-size:48px;margin-bottom:16px">⏳</div>
                <h3 style="color:#334155;margin:0 0 8px">Dev server is starting...</h3>
                <p style="color:#94a3b8;margin:0">Please wait a few seconds and click the refresh button.</p>
            </div></body></html>""",
            status_code=503
        )

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, project: str = None):
    """
    WebSocket endpoint for the real-time AI Agent UI.
    Each connection gets its own Orchestrator instance.
    """
    await websocket.accept()
    
    # Define an event callback to pipe orchestrator events to the WebSocket
    async def on_agent_event(event_type: str, data: dict):
        payload = {"type": event_type, **data}
        try:
            await websocket.send_json(payload)
        except Exception as e:
            print(f"Error sending WebSocket event: {e}")

    # Instantiate the Orchestrator with our callback
    orchestrator = Orchestrator(event_callback=on_agent_event)
    
    if project:
        # Resume existing project
        print(f"Resuming project: {project}")
        orchestrator.init_from_project(project)
        # We don't send the welcome message if we're resuming,
        # the frontend will fetch history via the REST API.
    else:
        # Send initial state
        await websocket.send_json({
            "type": "system_message",
            "message": "Welcome to Lovable Clone! What would you like to build?"
        })
    
    current_task = None

    async def run_message_handler(msg: str):
        try:
            result = await orchestrator.handle_message(msg)
            if result:
                await websocket.send_json({
                    "type": "system_message",
                    "message": result
                })
        except asyncio.CancelledError:
            print("Task cancelled via user interrupt.")
            await websocket.send_json({
                "type": "system_message",
                "message": "🛑 Generation stopped by user."
            })
            from agent.orchestrator import Phase
            orchestrator.state.phase = Phase.ITERATING
            await websocket.send_json({"type": "phase_change", "phase": "iterating"})

    try:
        while True:
            # Receive user message
            data = await websocket.receive_text()
            
            if data == "/stop":
                print("\n[User]: /stop")
                if current_task and not current_task.done():
                    current_task.cancel()
                continue
            
            # Optionally log to console
            print(f"\n[User]: {data}")
            
            # Process the message in a background task so we can cancel it
            current_task = asyncio.create_task(run_message_handler(data))
                
    except WebSocketDisconnect:
        print("Client disconnected.")
    except Exception as e:
        print(f"WebSocket error: {e}")
        try:
            await websocket.send_json({
                "type": "error",
                "message": f"Server error: {str(e)}"
            })
        except:
            pass


if __name__ == "__main__":
    import uvicorn
    # Run the server
    print("Starting Lovable Clone Web Server on http://localhost:8000")
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
