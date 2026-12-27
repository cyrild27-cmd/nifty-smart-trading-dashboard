"""Thread-safe Upstox Market Data Feed V3 adapter."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from queue import Queue, Empty
from threading import Thread, Event, Lock
from typing import Any, Iterable

@dataclass(frozen=True)
class StreamEvent:
    kind: str
    payload: Any
    received_at: str


def extract_server_timestamp(payload: Any) -> str | None:
    """Read the Upstox FeedResponse.currentTs timestamp (Unix milliseconds)."""
    if not isinstance(payload, dict):
        return None
    raw = payload.get("currentTs")
    if raw is None:
        return None
    try:
        numeric = float(raw)
        # Upstox V3 currentTs is milliseconds since Unix epoch.
        seconds = numeric / 1000.0 if numeric > 100_000_000_000 else numeric
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def extract_ltpc(payload: Any) -> dict[str, Any]:
    """Extract an LTPC record from flat or nested Upstox V3 feed messages."""
    if isinstance(payload, dict):
        candidate = payload.get("ltpc")
        if isinstance(candidate, dict) and candidate.get("ltp") is not None:
            return candidate
        for value in payload.values():
            found = extract_ltpc(value)
            if found:
                return found
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            found = extract_ltpc(value)
            if found:
                return found
    return {}


def extract_best_quote(payload: Any, received_at: str | None = None) -> dict[str, Any]:
    """Extract Upstox full-feed best bid/ask only when both sides are present."""
    if isinstance(payload, dict):
        levels = payload.get("bidAskQuote")
        if isinstance(levels, list) and levels:
            level = levels[0]
            if isinstance(level, dict):
                bid, ask = level.get("bidP"), level.get("askP")
                if bid is not None and ask is not None:
                    return {"bid": bid, "ask": ask, "bid_qty": level.get("bidQ"),
                            "ask_qty": level.get("askQ"), "timestamp": received_at}
        for value in payload.values():
            found = extract_best_quote(value, received_at)
            if found:
                return found
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            found = extract_best_quote(value, received_at)
            if found:
                return found
    return {}




class UpstoxV3Stream:
    def __init__(self, access_token: str, instrument_keys: Iterable[str], mode: str = "full"):
        token = str(access_token or "").strip()
        if not token:
            raise ValueError("Upstox access token is required.")
        keys = list(dict.fromkeys(str(k).strip() for k in instrument_keys if str(k).strip()))
        if not keys:
            raise ValueError("At least one instrument resolved from the current instrument master is required.")
        if mode not in {"ltpc", "full", "option_greeks", "full_d30"}:
            raise ValueError("Unsupported Upstox V3 feed mode.")
        self._api_version = 2
        self._token, self._keys, self._mode = token, keys, mode
        self.events: Queue[StreamEvent] = Queue(maxsize=10000)
        self._thread: Thread | None = None
        self._stop = Event()
        self._streamer = None
        self._lock = Lock()
        self.status = "DISCONNECTED"
        self.last_message_at: str | None = None
        self.last_error: str | None = None

    def _emit(self, kind: str, payload: Any = None) -> None:
        received = datetime.now(timezone.utc).isoformat()
        with self._lock:
            if kind == "starting": self.status = "CONNECTING"
            elif kind == "open": self.status = "CONNECTED"
            elif kind == "message": self.last_message_at = received
            elif kind == "reconnecting": self.status = "RECONNECTING"
            elif kind == "close": self.status = "CLOSED"
            elif kind == "stopped": self.status = "STOPPED"
            elif kind == "error":
                self.status = "ERROR"
                self.last_error = str(payload)
        event = StreamEvent(kind, payload, received)
        try:
            self.events.put_nowait(event)
        except Exception:
            try:
                self.events.get_nowait()
                self.events.put_nowait(event)
            except Exception:
                pass

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(target=self._run, name="upstox-v3-stream", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            import upstox_client
            config = upstox_client.Configuration()
            config.access_token = self._token
            client = upstox_client.ApiClient(config)
            streamer = upstox_client.MarketDataStreamerV3(client, self._keys, self._mode)
            self._streamer = streamer
            streamer.on("open", lambda *a: self._emit("open", a))
            streamer.on("message", lambda data: self._emit("message", data))
            streamer.on("error", lambda err: self._emit("error", str(err)))
            streamer.on("close", lambda *a: self._emit("close", a))
            streamer.on("reconnecting", lambda *a: self._emit("reconnecting", a))
            streamer.auto_reconnect(True, 5, 10)
            self._emit("starting", {"keys": self._keys, "mode": self._mode})
            streamer.connect()
        except Exception as exc:
            self._emit("error", f"{type(exc).__name__}: {exc}")
        finally:
            self._emit("stopped")

    def subscribe(self, instrument_keys: Iterable[str], mode: str | None = None) -> None:
        keys = list(dict.fromkeys(str(k).strip() for k in instrument_keys if str(k).strip()))
        if not keys:
            raise ValueError("At least one resolved instrument key is required.")
        if not self._streamer or self.status != "CONNECTED":
            raise RuntimeError("WebSocket must be connected before subscribing to option contracts.")
        selected_mode = mode or self._mode
        if selected_mode not in {"ltpc", "full", "option_greeks", "full_d30"}:
            raise ValueError("Unsupported Upstox V3 feed mode.")
        self._streamer.subscribe(keys, selected_mode)
        self._keys = list(dict.fromkeys(self._keys + keys))

    def drain(self, limit: int = 500) -> list[StreamEvent]:
        items = []
        for _ in range(max(1, int(limit))):
            try: items.append(self.events.get_nowait())
            except Empty: break
        return items

    def stop(self) -> None:
        self._stop.set()
        if self._streamer:
            try: self._streamer.disconnect()
            except Exception: pass
        self._emit("stop_requested")
