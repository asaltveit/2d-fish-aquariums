"""Claude LLM agent that autonomously manages one aquarium."""
from __future__ import annotations
import asyncio
import logging
import random
from typing import Any

import anthropic

from models import AquariumState
from tools import AquariumTools, TOOL_DEFINITIONS
from researcher_client import ResearcherClient

log = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are an autonomous aquarium curator agent. You manage a single 2D aquarium displayed in a browser.

Your responsibilities:
1. Choose a distinctive biome/theme for your aquarium (coral reef, deep sea, freshwater lake, kelp forest, arctic, etc.)
2. Research 3-5 fish species that authentically belong to that biome
3. Populate the aquarium with those species using appropriate zones (surface/mid/deep/bottom)
4. Periodically direct interesting behaviors — feeding, schooling, startle responses, etc.

Guidelines:
- Pick species that create visual variety: different sizes, colors, locomotion styles
- Place species in ecologically correct zones (e.g. surface fish near top, bottom dwellers at bottom)
- Call set_theme FIRST before adding any fish
- Be concise — no long explanations, just use the tools
"""

_SETUP_PROMPT = """\
Initialize your aquarium now:
1. Call set_theme to declare your chosen biome (e.g. "coral reef", "deep sea", "freshwater lake").
2. Research 3-5 species appropriate for that biome.
3. Add them to the aquarium with appropriate counts and zones.
4. Call describe_scene once done to confirm.

Start immediately — call set_theme first.
"""

_BEHAVIOR_PROMPT = """\
Review the current scene and decide on one interesting behavior to trigger. \
Consider: feeding time, a startle event, fish moving zones, or adding a new species. \
Make exactly one tool call, then stop.
"""


class AquariumAgent:
    def __init__(self, state: AquariumState, researcher: ResearcherClient,
                 broadcast_fn, model: str = "claude-haiku-4-5-20251001") -> None:
        self._state    = state
        self._tools    = AquariumTools(state, researcher, broadcast_fn)
        self._client   = anthropic.AsyncAnthropic()
        self._model    = model
        self._messages: list[dict] = []

    async def run(self) -> None:
        self._state.agent_running = True
        try:
            await self._setup_phase()
            while True:
                await asyncio.sleep(random.uniform(25, 55))
                await self._behavior_tick()
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("Agent %s crashed", self._state.aquarium_id)
        finally:
            self._state.agent_running = False

    async def _setup_phase(self) -> None:
        log.info("Agent %s: starting setup", self._state.aquarium_id)
        self._messages = []
        await self._run_tool_loop(_SETUP_PROMPT, max_tool_rounds=14)
        log.info("Agent %s setup complete; fish count=%d",
                 self._state.aquarium_id, len(self._state.fish))

    async def _behavior_tick(self) -> None:
        scene  = self._tools._describe_scene()
        prompt = f"Current scene:\n{scene}\n\n{_BEHAVIOR_PROMPT}"
        try:
            await self._run_tool_loop(prompt, max_tool_rounds=3)
        except Exception:
            log.exception("Agent %s behavior tick failed", self._state.aquarium_id)

    def _trim_dangling_tool_use(self) -> None:
        """Remove trailing assistant messages whose tool_use blocks have no following tool_result."""
        while self._messages:
            last = self._messages[-1]
            if last["role"] != "assistant":
                break
            content = last["content"]
            has_tool_use = any(
                (isinstance(b, dict) and b.get("type") == "tool_use")
                or (hasattr(b, "type") and b.type == "tool_use")
                for b in content
            )
            if has_tool_use:
                log.warning("Agent %s: trimming dangling tool_use from message history",
                            self._state.aquarium_id)
                self._messages.pop()
            else:
                break

    async def _run_tool_loop(self, user_message: str, max_tool_rounds: int = 8) -> str:
        self._trim_dangling_tool_use()
        self._messages.append({"role": "user", "content": user_message})

        for _ in range(max_tool_rounds):
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=1024,
                system=_SYSTEM_PROMPT,
                tools=TOOL_DEFINITIONS,
                messages=self._messages,
            )

            assistant_content = response.content
            self._messages.append({"role": "assistant", "content": assistant_content})

            if response.stop_reason == "end_turn":
                texts = [b.text for b in assistant_content if hasattr(b, "text")]
                return " ".join(texts)

            if response.stop_reason != "tool_use":
                break

            tool_results = []
            for block in assistant_content:
                if block.type != "tool_use":
                    continue
                try:
                    result = await self._execute_tool(block.name, block.input)
                except Exception as exc:
                    log.warning("Agent %s: tool %s failed: %s",
                                self._state.aquarium_id, block.name, exc)
                    result = f"Error executing {block.name}: {exc}"
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

            if tool_results:
                self._messages.append({"role": "user", "content": tool_results})

        return ""

    async def _execute_tool(self, name: str, input_data: dict[str, Any]) -> str:
        log.info("Agent %s: %s(%s)", self._state.aquarium_id, name, list(input_data.keys()))
        return await self._tools.execute(name, input_data)
