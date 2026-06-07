"""Manages N aquariums and their agent tasks."""
from __future__ import annotations
import asyncio
import logging
from typing import Callable

from models import AquariumState
from agent import AquariumAgent
from researcher_client import ResearcherClient

log = logging.getLogger(__name__)


class AquariumManager:
    def __init__(self, count: int, researcher: ResearcherClient) -> None:
        self._researcher = researcher
        self.states: dict[str, AquariumState] = {
            f"aq-{i}": AquariumState(aquarium_id=f"aq-{i}")
            for i in range(count)
        }
        self._subscribers: dict[str, set[Callable]] = {
            aq_id: set() for aq_id in self.states
        }
        self._tasks: dict[str, asyncio.Task] = {}

    def subscribe(self, aquarium_id: str, send_fn: Callable) -> None:
        self._subscribers.setdefault(aquarium_id, set()).add(send_fn)

    def unsubscribe(self, aquarium_id: str, send_fn: Callable) -> None:
        self._subscribers.get(aquarium_id, set()).discard(send_fn)

    async def broadcast(self, aquarium_id: str, message: dict) -> None:
        for send_fn in list(self._subscribers.get(aquarium_id, set())):
            try:
                await send_fn(message)
            except Exception:
                log.debug("Broadcast failed for %s", aquarium_id)

    def start_agents(self) -> None:
        for aq_id, state in self.states.items():
            if aq_id in self._tasks and not self._tasks[aq_id].done():
                continue

            async def _broadcast(msg, _id=aq_id):
                await self.broadcast(_id, msg)

            agent = AquariumAgent(state, self._researcher, _broadcast)
            task  = asyncio.create_task(agent.run(), name=f"agent-{aq_id}")
            self._tasks[aq_id] = task
            log.info("Started agent for %s", aq_id)

    def aquarium_ids(self) -> list[str]:
        return list(self.states.keys())

    def get_state(self, aquarium_id: str) -> AquariumState | None:
        return self.states.get(aquarium_id)
