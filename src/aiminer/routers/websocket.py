"""Real-time log streaming and WebSocket APIRouter."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger

from aiminer.routers.common import *

router = APIRouter(tags=["websocket"])
websocket_router = router


@websocket_router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token")
    if not AUTH_DISABLED:
        if not AUTH_TOKEN:
            await websocket.close(code=1011)
            return
        if token != AUTH_TOKEN:
            await websocket.close(code=1008)
            return
    await websocket.accept()
    with state.lock:
        state.sockets.add(websocket)
    try:
        # `active_run_ids()` scans run manifests and probes OS processes; keep
        # it off the event loop so one slow filesystem cannot stall broadcasts.
        active_run_ids = await asyncio.to_thread(state.active_run_ids)
        await websocket.send_json(
            {
                "type": "status",
                "event": "connected",
                "status": "ok",
                "active_run_ids": active_run_ids,
                "max_concurrent": MAX_CONCURRENT_SWARMS,
            }
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # pragma: no cover - transport errors
        logger.debug(f"[ws] socket closed: {exc}")
    finally:
        # Any abnormal close (RuntimeError/ConnectionResetError) used to leak
        # the socket until the next broadcast cleaned it up.
        with state.lock:
            state.sockets.discard(websocket)
