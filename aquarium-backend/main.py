"""FastAPI server: WebSocket hub + fish-species-researcher subprocess."""
from __future__ import annotations
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from researcher_client import ResearcherClient
from aquarium_manager import AquariumManager

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
log = logging.getLogger(__name__)

RESEARCHER_PORT = int(os.getenv("RESEARCHER_PORT", "8888"))
AQUARIUM_COUNT  = int(os.getenv("AQUARIUM_COUNT", "4"))

# RESEARCHER_DIR: path to the fish-species-researcher Apify actor directory.
# Set RESEARCHER_DIR env var to override, or place fish-species-researcher in
# the project root (sibling of aquarium-backend/).
_default_researcher = Path(__file__).resolve().parent.parent / "fish-researcher"
RESEARCHER_DIR = Path(os.getenv("RESEARCHER_DIR", str(_default_researcher)))
FRONTEND_DIR   = Path(__file__).resolve().parent.parent / "aquarium-frontend"

researcher = ResearcherClient(f"http://localhost:{RESEARCHER_PORT}")
manager: AquariumManager | None = None


async def _wait_for_researcher(timeout: int = 60) -> None:
    for _ in range(timeout):
        if await researcher.health_check():
            log.info("Researcher ready on port %d", RESEARCHER_PORT)
            return
        await asyncio.sleep(1)
    raise RuntimeError(f"Researcher did not start within {timeout}s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global manager
    await researcher.start()

    if RESEARCHER_DIR.exists():
        env = {**os.environ, "ACTOR_STANDBY_PORT": str(RESEARCHER_PORT)}
        log.info("Starting fish-species-researcher from %s on port %d…", RESEARCHER_DIR, RESEARCHER_PORT)
        proc = await asyncio.create_subprocess_exec(
            "python3", "-m", "my_actor",
            env=env,
            cwd=str(RESEARCHER_DIR),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await _wait_for_researcher()
        except RuntimeError:
            log.error("Researcher failed to start — fish research will fail but aquariums will run")
            proc = None
    else:
        log.warning("RESEARCHER_DIR not found at %s — set RESEARCHER_DIR env var. Fish research unavailable.", RESEARCHER_DIR)
        proc = None

    manager = AquariumManager(AQUARIUM_COUNT, researcher)
    manager.start_agents()
    log.info("Launched %d aquarium agents", AQUARIUM_COUNT)

    yield

    log.info("Shutting down…")
    await researcher.stop()
    if proc:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            proc.kill()


app = FastAPI(lifespan=lifespan)

app.mount("/js",  StaticFiles(directory=str(FRONTEND_DIR / "js")),  name="js")
app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")


@app.get("/", response_class=HTMLResponse)
async def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/showcase", response_class=HTMLResponse)
async def showcase():
    return FileResponse(str(FRONTEND_DIR / "species-showcase.html"))


@app.get("/api/state")
async def api_state():
    if not manager:
        return {}
    return {
        aq_id: json.loads(state.model_dump_json())
        for aq_id, state in manager.states.items()
    }


@app.websocket("/ws/{aquarium_id}")
async def ws_endpoint(websocket: WebSocket, aquarium_id: str):
    await websocket.accept()
    if not manager or aquarium_id not in manager.states:
        await websocket.close(code=4004, reason="Unknown aquarium")
        return

    async def send(msg: dict) -> None:
        await websocket.send_text(json.dumps(msg))

    manager.subscribe(aquarium_id, send)
    log.info("WS client connected to %s", aquarium_id)

    state = manager.get_state(aquarium_id)
    if state:
        from ws_protocol import msg_aquarium_init, msg_fish_add, biome_background
        bg_deep, bg_surface = biome_background(state.biome)
        await send(msg_aquarium_init(aquarium_id, state.theme, state.biome, bg_deep, bg_surface))
        for fish in state.fish.values():
            await send(msg_fish_add(
                aquarium_id, fish.fish_id, fish.species_name, fish.common_name,
                fish.render_spec, fish.x, fish.y, fish.zone,
            ))

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.unsubscribe(aquarium_id, send)
        log.info("WS client disconnected from %s", aquarium_id)
