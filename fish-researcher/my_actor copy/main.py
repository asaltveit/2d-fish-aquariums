"""
main.py  —  Apify actor entry point.

Supports two modes:
  • Standby (HTTP server): Actor keeps running and handles GET/POST /research
    requests from a website in real time, with KV-store caching.
  • Batch (one-shot): Actor reads speciesName from input, runs research once,
    pushes output to dataset, and exits.  Used by `apify run` locally and by
    scheduled/manual runs on the platform.

Standby mode is active when usesStandbyMode=true is set in actor.json AND
the APIFY_STANDBY_PORT env var is provided by the platform.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
from typing import Any

from aiohttp import web
from apify import Actor

from .research import research_species

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Cache helpers (Apify KV store, 24-hour TTL)
# ---------------------------------------------------------------------------

_CACHE_TTL_S = 86_400   # 24 h


def _cache_key(species_name: str) -> str:
    return 'FISH_' + hashlib.md5(species_name.strip().lower().encode()).hexdigest()


async def _get_cached(key: str) -> dict[str, Any] | None:
    try:
        entry = await Actor.get_value(key)
        if not entry:
            return None
        import time
        if time.time() - entry.get('_cached_at', 0) > _CACHE_TTL_S:
            return None
        return entry.get('data')
    except Exception:
        return None


async def _set_cached(key: str, data: dict[str, Any]) -> None:
    import time
    try:
        await Actor.set_value(key, {'_cached_at': time.time(), 'data': data})
    except Exception as exc:
        log.warning(f'Cache write failed: {exc}')


# ---------------------------------------------------------------------------
# CORS helper
# ---------------------------------------------------------------------------

_CORS_HEADERS = {
    'Access-Control-Allow-Origin':  '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
}


def _json_response(data: Any, status: int = 200) -> web.Response:
    return web.Response(
        text=json.dumps(data, ensure_ascii=False),
        status=status,
        content_type='application/json',
        headers=_CORS_HEADERS,
    )


# ---------------------------------------------------------------------------
# Request handlers
# ---------------------------------------------------------------------------

async def handle_health(request: web.Request) -> web.Response:
    """Readiness probe + health check endpoint."""
    if 'x-apify-container-server-readiness-probe' in request.headers:
        return web.Response(text='Readiness probe OK', headers=_CORS_HEADERS)
    return web.Response(
        text=json.dumps({'status': 'ok', 'service': 'fish-species-researcher'}),
        content_type='application/json',
        headers=_CORS_HEADERS,
    )


async def handle_options(request: web.Request) -> web.Response:
    """CORS pre-flight."""
    return web.Response(status=204, headers=_CORS_HEADERS)


async def handle_research(request: web.Request) -> web.Response:
    """GET /research?species=Atlantic+bluefin+tuna
       POST /research  {"species": "Atlantic bluefin tuna"}
    """
    if request.method == 'GET':
        species_name = request.rel_url.query.get('species', '').strip()
    else:
        try:
            body = await request.json()
            species_name = (body.get('species') or body.get('speciesName') or '').strip()
        except Exception:
            return _json_response({'error': 'Invalid JSON body'}, 400)

    if not species_name:
        return _json_response(
            {'error': 'Missing required parameter: species (or speciesName)'},
            400,
        )

    # Check cache
    cache_key = _cache_key(species_name)
    cached = await _get_cached(cache_key)
    if cached:
        log.info(f'Cache hit for: {species_name!r}')
        return _json_response({'cached': True, 'data': cached})

    log.info(f'Researching: {species_name!r}')
    try:
        result = await research_species(species_name)
    except ValueError as exc:
        return _json_response({'error': str(exc)}, 404)
    except Exception as exc:
        log.exception(f'Research failed for {species_name!r}')
        return _json_response({'error': f'Research failed: {exc}'}, 500)

    await _set_cached(cache_key, result)
    # Also push to dataset so runs are recorded in Apify Console
    try:
        await Actor.push_data(result)
    except Exception:
        pass

    return _json_response({'cached': False, 'data': result})


# ---------------------------------------------------------------------------
# Standby server
# ---------------------------------------------------------------------------

async def run_standby_server(port: int) -> None:
    app = web.Application()
    app.router.add_route('GET',     '/',         handle_health)
    app.router.add_route('GET',     '/health',   handle_health)
    app.router.add_route('OPTIONS', '/research', handle_options)
    app.router.add_route('GET',     '/research', handle_research)
    app.router.add_route('POST',    '/research', handle_research)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    Actor.log.info(f'Standby server listening on :{port}')

    # Run forever — Apify terminates the container when the run is stopped
    await asyncio.Event().wait()


# ---------------------------------------------------------------------------
# Batch mode (one-shot)
# ---------------------------------------------------------------------------

async def run_batch() -> None:
    inp = await Actor.get_input() or {}
    species_name: str = (inp.get('speciesName') or '').strip()

    if not species_name:
        Actor.log.error('Required input "speciesName" is missing')
        await Actor.fail(status_message='Missing required input: speciesName')
        return

    Actor.log.info(f'Researching species: {species_name!r}')
    try:
        result = await research_species(species_name)
    except ValueError as exc:
        Actor.log.error(str(exc))
        await Actor.fail(status_message=str(exc))
        return
    except Exception as exc:
        Actor.log.exception('Research failed')
        await Actor.fail(status_message=f'Research failed: {exc}')
        return

    await Actor.set_value('FISH_DATA', result)
    await Actor.push_data(result)

    loco   = result.get('locomotion', {})
    bp     = result.get('blender_params', {})
    clips  = len(bp.get('animation_clips', []))
    Actor.log.info(
        f'Done. Locomotion: {loco.get("type")} | '
        f'Feeding: {bp.get("feeding_style")} | '
        f'{clips} animation clips'
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    async with Actor:
        standby_port = os.environ.get('ACTOR_STANDBY_PORT')
        if standby_port:
            Actor.log.info(f'Starting in standby mode on port {standby_port}')
            await run_standby_server(int(standby_port))
        else:
            Actor.log.info('Starting in batch mode')
            await run_batch()


if __name__ == '__main__':
    asyncio.run(main())
