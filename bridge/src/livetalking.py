"""livetalking.py -- LiveTalking (self-hosted renderer) driver client.

Design (2026-12-01, see ~/workspace/self-render/PLAN.md):
  - Vidu route: bridge synthesizes TTS audio and pumps it to Vidu cloud
    rendering (billed per second).
  - LiveTalking route: bridge delivers TEXT only; LiveTalking does
    TTS + lip-sync + streaming locally. Danmaku orchestration, persona,
    DeepSeek and the anti-fabrication discipline stay in the bridge.

API surface (LiveTalking docs/api.md, default http://127.0.0.1:8010):
  - POST /human          {sessionid, text, type:"echo", interrupt, tts:{voice}}
  - POST /humanaudio     multipart(sessionid, file) -- phase 2: OmniVoice audio
  - POST /interrupt_talk {sessionid}
  - GET  /api/admin/sessions -- auto-discover the live session (the operator
    clicks Connect on the LiveTalking web page; the bridge finds the id here)

Config (new section in config.json; absent = disabled):
  "livetalking": {
    "base": "http://127.0.0.1:8010",
    "sessionid": "",        // empty = auto-discover first active session
    "voice": ""             // empty = LiveTalking server default voice
  }

This module only delivers speech; it does not own the stage connection
state machine. Engine-side mode switching (renderer.mode) is a separate
integration step.
"""
from __future__ import annotations

import logging

import httpx

log = logging.getLogger("bridge.livetalking")


class LiveTalkingError(RuntimeError):
    pass


class LiveTalkingClient:
    def __init__(self, base: str = "http://127.0.0.1:8010",
                 sessionid: str = "", voice: str = "",
                 timeout: float = 10.0):
        self.base = base.rstrip("/")
        self.sessionid = sessionid or ""
        self.voice = voice or ""
        self._http = httpx.AsyncClient(timeout=timeout, trust_env=False)

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------ session
    async def discover_session(self) -> str:
        """Return the first active session id from the admin API."""
        r = await self._http.get(f"{self.base}/api/admin/sessions")
        r.raise_for_status()
        data = r.json()
        sessions = (data.get("data") or {}).get("sessions") or data.get("sessions") or []
        for s in sessions:
            sid = s.get("sessionid") if isinstance(s, dict) else ""
            if sid:
                self.sessionid = sid
                return sid
        raise LiveTalkingError(
            "no active LiveTalking session (open its web page and connect first)")

    async def ensure_session(self) -> str:
        if not self.sessionid:
            await self.discover_session()
        return self.sessionid

    # ------------------------------------------------------------ driving
    async def _post_ok(self, path: str, payload: dict) -> dict:
        r = await self._http.post(f"{self.base}{path}", json=payload)
        r.raise_for_status()
        data = r.json()
        if data.get("code", 0) != 0:
            raise LiveTalkingError(f"{path} failed: {data.get('msg') or data}")
        return data

    async def speak(self, text: str, interrupt: bool = False) -> dict:
        """Hand one final answer text to the avatar (echo mode)."""
        text = (text or "").strip()
        if not text:
            return {"code": 0, "msg": "empty skipped"}
        sid = await self.ensure_session()
        payload: dict = {"sessionid": sid, "text": text,
                         "type": "echo", "interrupt": bool(interrupt)}
        if self.voice:
            payload["tts"] = {"voice": self.voice}
        return await self._post_ok("/human", payload)

    async def speak_audio(self, file_bytes: bytes,
                          filename: str = "speech.wav") -> dict:
        """Phase 2: feed an OmniVoice-synthesized audio file directly."""
        sid = await self.ensure_session()
        r = await self._http.post(
            f"{self.base}/humanaudio",
            data={"sessionid": sid},
            files={"file": (filename, file_bytes)},
        )
        r.raise_for_status()
        data = r.json()
        if data.get("code", 0) != 0:
            raise LiveTalkingError(f"/humanaudio failed: {data.get('msg') or data}")
        return data

    async def interrupt(self) -> dict:
        sid = await self.ensure_session()
        return await self._post_ok("/interrupt_talk", {"sessionid": sid})


def client_from_config(conf: dict) -> LiveTalkingClient | None:
    """Build a client from config.json's livetalking section, else None."""
    lt = (conf or {}).get("livetalking") or {}
    if not lt.get("base"):
        return None
    return LiveTalkingClient(
        base=str(lt["base"]),
        sessionid=str(lt.get("sessionid") or ""),
        voice=str(lt.get("voice") or ""),
    )
