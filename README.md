# 2D Fish Aquarium

A multi-agent 2D aquarium system. Each aquarium is managed by a Claude LLM agent that autonomously picks a biome, researches real fish species, and populates the tank with procedurally animated 2D fish.

## How it works

1. The server starts the **fish-researcher** Apify actor as a local HTTP subprocess.
2. One **Claude agent** per aquarium calls the researcher to look up species data (morphology, locomotion, colors), then adds fish to its tank.
3. Fish are drawn on an HTML5 Canvas from the researcher data — body shape, fin geometry, and colors are all derived from the species. Tail wag speed and body undulation match the fish's locomotion type.
4. Agents periodically trigger behaviors (feeding, startle, zone changes).

## Prerequisites

- Python 3.13+
- An Anthropic API key — [get one here](https://console.anthropic.com/)

## Setup

### 1. Install Python dependencies

```bash
pip3 install -r aquarium-backend/requirements.txt
pip3 install -r "fish-researcher/requirements copy.txt"
```

### 2. Set your API key

```bash
cp .env.example .env
# Edit .env and replace the placeholder with your real key
```

Or just export it directly:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

## Run

```bash
cd aquarium-backend && PYTHONPATH=. uvicorn main:app --port 8000
```

> **Must be run from the `aquarium-backend/` directory** — uvicorn needs `main.py` on the Python path.

Open **http://localhost:8000** in your browser.

Fish start appearing within ~30–60 seconds as agents finish researching species.

## Options

Append `?aquariums=N` to the URL to change the number of aquariums (1–12):

```
http://localhost:8000?aquariums=2
http://localhost:8000?aquariums=6
```

Environment variables (set before running uvicorn):

| Variable | Default | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | *(required)* | Anthropic API key for the agents |
| `AQUARIUM_COUNT` | `4` | Number of aquariums to create |
| `RESEARCHER_PORT` | `8888` | Port the fish-researcher actor listens on |
| `RESEARCHER_DIR` | `../fish-researcher` | Path to the fish-researcher actor directory |

## Project structure

```
2d-fish-animated/
├── fish-researcher/        Apify actor — scrapes FishBase + Wikipedia
├── aquarium-backend/       Python FastAPI server + Claude agents
│   ├── main.py             Server entry point, subprocess launcher
│   ├── agent.py            One Claude agent per aquarium
│   ├── tools.py            Agent tools: research_species, add_fish, set_fish_behavior
│   ├── ws_protocol.py      Maps researcher JSON → 2D render spec
│   └── models.py           Pydantic state models
└── aquarium-frontend/      Browser canvas app (no build step)
    ├── index.html
    └── js/
        ├── fish-renderer.js    Procedural fish drawing
        ├── fish-animator.js    Swim / stationary / action state machine
        ├── aquarium-canvas.js  Per-aquarium rAF loop + WebSocket
        └── aquarium-grid.js    Multi-canvas grid layout
```

## Debug

The `/api/state` endpoint shows the current aquarium state as JSON:

```
http://localhost:8000/api/state
```
