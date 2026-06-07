# 2D Fish Aquarium

A multi-agent 2D aquarium system. Each aquarium is managed by a Claude LLM agent that autonomously picks a biome, researches real fish species, populates the tank, and keeps the fish alive by feeding them on schedule.

## How it works

1. The server starts the **fish-researcher** Apify actor as a local HTTP subprocess.
2. One **Claude agent** per aquarium calls the researcher to look up species data (morphology, locomotion, colors), then adds fish to its tank.
3. Fish are drawn on an HTML5 Canvas — body shape, fin geometry, and colors are all derived from the species data. Tail wag speed and body undulation match the fish's locomotion type.
4. Agents tick every 12–22 seconds. Each tick they **check hunger states** and drop food near hungry fish. Feeding a full fish kills it; starving a fish also kills it.

### Hunger system

Every fish has a feeding cycle. `describe_scene` reports each fish's status:

- `HUNGRY — feed within Xs` → agent must call `feed_fish(x_fraction)` near that fish's position
- `FULL — do NOT feed for Xs` → feeding now is fatal

Warm-colored fish have short cycles (~100 s); darker/deep-sea fish have longer cycles (~280 s). Food drops at a horizontal position and only reaches fish within ±18% of that x coordinate.

## Prerequisites

- Python 3.13+
- An Anthropic API key — [get one here](https://console.anthropic.com/)

## Setup

### 1. Install Python dependencies

```bash
pip3 install -r aquarium-backend/requirements.txt
pip3 install -r fish-researcher/requirements.txt
```

### 2. Set your API key

```bash
cp .env.example .env
# Edit .env and fill in your key
```

Or export it directly:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

## Run

```bash
cd aquarium-backend && PYTHONPATH=. uvicorn main:app --port 8000
```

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
│   ├── tools.py            Agent tools: research_species, add_fish, feed_fish,
│   │                         set_fish_behavior, describe_scene, set_theme
│   ├── ws_protocol.py      Maps researcher JSON → 2D render spec; food/fed/death events
│   └── models.py           Pydantic state models (fish hunger, alive status)
└── aquarium-frontend/      Browser canvas app (no build step)
    ├── index.html
    ├── species-showcase.html
    └── js/
        ├── fish-renderer.js    Procedural fish drawing
        ├── fish-animator.js    Swim / stationary / action state machine
        ├── aquarium-canvas.js  Per-aquarium rAF loop + WebSocket
        └── aquarium-grid.js    Multi-canvas grid layout
```

## Endpoints

| Path | Description |
|---|---|
| `/` | Main aquarium grid |
| `/showcase` | Species showcase — browse all researched fish |
| `/api/state` | Current aquarium state as JSON (debug) |
| `/ws/{aquarium_id}` | WebSocket — live fish events |
