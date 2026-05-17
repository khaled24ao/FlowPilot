import logging
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import settings
from app.browser import BrowserManager
from app.agent import BrowserAgent

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("FastAPIServer")

app = FastAPI(
    title="Browser Automation Agent API",
    description="Backend API for the structured browser automation agent using Playwright and Groq.",
    version="1.0.0"
)

# Enable CORS for React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket client connected. Active connections: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
        logger.info(f"WebSocket client disconnected. Active connections: {len(self.active_connections)}")

    async def send_json(self, websocket: WebSocket, data: dict):
        try:
            await websocket.send_json(data)
        except Exception as e:
            logger.error(f"Error sending message via WebSocket: {e}")

manager = ConnectionManager()

@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "groq_key_configured": bool(settings.GROQ_API_KEY),
        "groq_model": settings.GROQ_MODEL,
        "headless": settings.HEADLESS
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    
    browser_manager = None
    task_running = False
    
    try:
        # Wait for configuration & start signal from client
        initial_data = await websocket.receive_json()
        task = initial_data.get("task", "").strip()
        custom_api_key = initial_data.get("apiKey", "").strip()
        
        if not task:
            await websocket.send_json({
                "type": "error",
                "message": "Task cannot be empty."
            })
            return

        # Setup progress handler to stream back to WebSocket
        async def on_progress(event: dict):
            logger.debug(f"Streaming event: {event.get('type')}")
            await manager.send_json(websocket, event)

        # Initialize Browser and Agent
        await on_progress({"type": "log", "message": "Starting Playwright Chromium browser..."})
        browser_manager = BrowserManager()
        await browser_manager.start()
        
        await on_progress({"type": "log", "message": "Configuring Groq LLM Agent..."})
        agent = BrowserAgent(task=task, custom_api_key=custom_api_key)
        
        task_running = True
        await on_progress({"type": "log", "message": f"Starting task execution: '{task}'"})

        # Primary Loop Execution
        while task_running:
            # Check for incoming cancel messages from user while agent is executing
            # We use asyncio.wait_for to run execute_step while checking for user inputs
            try:
                # Run the agent step
                should_continue = await agent.execute_step(browser_manager, on_progress)
                if not should_continue:
                    task_running = False
            except Exception as loop_err:
                logger.exception("Error in agent run loop step")
                await on_progress({
                    "type": "error",
                    "message": f"Execution error: {str(loop_err)}"
                })
                task_running = False

    except WebSocketDisconnect:
        logger.info("WebSocket connection closed by client.")
    except Exception as e:
        logger.exception("Unexpected error in WebSocket session")
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        manager.disconnect(websocket)
        if browser_manager:
            logger.info("Ensuring browser is stopped in finally block...")
            try:
                await browser_manager.stop()
            except Exception as e:
                logger.error(f"Error while stopping browser: {e}")
