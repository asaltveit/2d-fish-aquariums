"""Tool implementations for aquarium Claude agents."""
from __future__ import annotations
import json
import random
import time
from typing import TYPE_CHECKING, Any

from models import AquariumState, FishState
from ws_protocol import build_render_spec, msg_fish_add, msg_fish_action, biome_background, msg_aquarium_init

if TYPE_CHECKING:
    from researcher_client import ResearcherClient

_ZONE_Y: dict[str, tuple[float, float]] = {
    "surface": (0.05, 0.25),
    "mid":     (0.25, 0.65),
    "deep":    (0.55, 0.80),
    "bottom":  (0.75, 0.92),
}

TOOL_DEFINITIONS = [
    {
        "name": "research_species",
        "description": (
            "Look up detailed morphological, locomotion, and coloration data for a fish species "
            "by its common or scientific name. Returns structured JSON used to add the fish."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "species_name": {
                    "type": "string",
                    "description": "Common or scientific name, e.g. 'clownfish' or 'Amphiprion ocellaris'",
                }
            },
            "required": ["species_name"],
        },
    },
    {
        "name": "add_fish",
        "description": "Add a fish to this aquarium using species data from research_species. Returns fish_id.",
        "input_schema": {
            "type": "object",
            "properties": {
                "species_data": {"type": "object", "description": "Full JSON from research_species"},
                "count": {"type": "integer", "description": "Number to add (default 1, max 4)", "default": 1},
                "zone": {"type": "string", "enum": ["surface", "mid", "deep", "bottom"], "default": "mid"},
            },
            "required": ["species_data"],
        },
    },
    {
        "name": "set_fish_behavior",
        "description": "Trigger a behavior/animation for one or more fish.",
        "input_schema": {
            "type": "object",
            "properties": {
                "fish_id": {"type": "string", "description": "fish_id, species common name, or 'all'"},
                "action": {"type": "string", "description": "Animation name e.g. 'idle_swim', 'startle', 'feeding_bite'"},
                "duration_seconds": {"type": "number", "default": 5},
                "target_zone": {"type": "string", "enum": ["surface", "mid", "deep", "bottom"]},
            },
            "required": ["fish_id", "action"],
        },
    },
    {
        "name": "describe_scene",
        "description": "Get current aquarium state: fish present, zones, active behaviors.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "set_theme",
        "description": "Set the biome/theme label and background color for this aquarium.",
        "input_schema": {
            "type": "object",
            "properties": {
                "biome": {"type": "string", "description": "e.g. 'tropical coral reef', 'deep sea', 'freshwater lake'"},
                "theme": {"type": "string", "description": "Short display name, e.g. 'Coral Reef'"},
            },
            "required": ["biome"],
        },
    },
]


class AquariumTools:
    def __init__(self, state: AquariumState, researcher, broadcast_fn) -> None:
        self._state    = state
        self._researcher = researcher
        self._broadcast  = broadcast_fn

    async def execute(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        if tool_name == "research_species":
            return await self._research_species(tool_input["species_name"])
        if tool_name == "add_fish":
            return await self._add_fish(
                tool_input["species_data"],
                tool_input.get("count", 1),
                tool_input.get("zone", "mid"),
            )
        if tool_name == "set_fish_behavior":
            return await self._set_fish_behavior(
                tool_input["fish_id"],
                tool_input["action"],
                tool_input.get("duration_seconds", 5),
                tool_input.get("target_zone"),
            )
        if tool_name == "describe_scene":
            return self._describe_scene()
        if tool_name == "set_theme":
            biome = tool_input.get("biome", "")
            theme = tool_input.get("theme", biome.title())
            await self.set_aquarium_theme(theme, biome)
            return json.dumps({"theme": theme, "biome": biome})
        return f"Unknown tool: {tool_name}"

    async def _research_species(self, name: str) -> str:
        try:
            data = await self._researcher.research_species(name)
            return json.dumps(data)
        except Exception as exc:
            return f"Error researching '{name}': {exc}"

    async def _add_fish(self, species_data: dict, count: int, zone: str) -> str:
        count = max(1, min(4, int(count)))
        zone  = zone if zone in _ZONE_Y else "mid"
        render_spec  = build_render_spec(species_data)
        species_name = (species_data.get("species") or {}).get("scientific_name", "unknown")
        common_name  = (species_data.get("species") or {}).get("common_name", species_name)

        added_ids = []
        y_min, y_max = _ZONE_Y[zone]
        for _ in range(count):
            fish = FishState(
                species_name=species_name,
                common_name=common_name,
                render_spec=render_spec,
                x=random.uniform(0.1, 0.9),
                y=random.uniform(y_min, y_max),
                zone=zone,
            )
            self._state.fish[fish.fish_id] = fish
            await self._broadcast(msg_fish_add(
                self._state.aquarium_id, fish.fish_id, species_name, common_name,
                render_spec, fish.x, fish.y, zone,
            ))
            added_ids.append(fish.fish_id)

        return json.dumps({"added_fish_ids": added_ids, "species": common_name, "zone": zone})

    async def _set_fish_behavior(self, fish_id: str, action: str, duration_s: float, target_zone) -> str:
        duration_ms = int(duration_s * 1000)
        targets     = self._resolve_targets(fish_id)
        if not targets:
            return f"No fish found matching '{fish_id}'"

        target_pos = None
        if target_zone and target_zone in _ZONE_Y:
            y_min, y_max = _ZONE_Y[target_zone]
            target_pos = {"x": random.uniform(0.1, 0.9), "y": random.uniform(y_min, y_max)}

        now = time.time()
        for fid in targets:
            fish = self._state.fish[fid]
            fish.current_action    = action
            fish.action_expires_at = now + duration_s
            await self._broadcast(msg_fish_action(
                self._state.aquarium_id, fid, action, duration_ms, target_pos
            ))

        return json.dumps({"triggered": action, "fish_count": len(targets), "duration_s": duration_s})

    def _resolve_targets(self, fish_id: str) -> list[str]:
        if fish_id == "all":
            return list(self._state.fish.keys())
        if fish_id in self._state.fish:
            return [fish_id]
        lower = fish_id.lower()
        return [
            fid for fid, f in self._state.fish.items()
            if lower in f.common_name.lower() or lower in f.species_name.lower()
        ]

    def _describe_scene(self) -> str:
        if not self._state.fish:
            return (
                f"Aquarium '{self._state.aquarium_id}' — biome: {self._state.biome or 'not set'}. "
                "No fish yet. Canvas is 16:10 aspect ratio."
            )
        lines = [
            f"Aquarium '{self._state.aquarium_id}' — biome: {self._state.biome}. "
            f"{len(self._state.fish)} fish:"
        ]
        for fish in self._state.fish.values():
            lines.append(
                f"  * {fish.common_name} ({fish.species_name}) [id={fish.fish_id}] "
                f"zone={fish.zone}, action={fish.current_action}"
            )
        return "\n".join(lines)

    async def set_aquarium_theme(self, theme: str, biome: str) -> None:
        self._state.theme  = theme
        self._state.biome  = biome
        bg_deep, bg_surface = biome_background(biome)
        self._state.background_color = bg_deep
        await self._broadcast(msg_aquarium_init(
            self._state.aquarium_id, theme, biome, bg_deep, bg_surface
        ))
