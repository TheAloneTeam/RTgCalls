"""Main asynchronous RTgCalls client and call session lifecycle manager."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass, field
from typing import Any

from rtgcalls.adapters import (
    GroupCallInfo,
    ParticipantInfo,
    TelegramAdapter,
    detect_adapter,
)
from rtgcalls.config import AudioConfig, RTgCallsConfig, VideoConfig
from rtgcalls.engine import (
    AiortcWebRTCTransport,
    ExternalWebRTCTransport,
    MediaEngineProtocol,
    MediaTransportProtocol,
    create_media_engine,
    is_webrtc_available,
)
from rtgcalls.events import EventCallback, EventDispatcher, EventType
from rtgcalls.exceptions import (
    CallAlreadyExistsError,
    CallNotFoundError,
    ClientNotStartedError,
    GroupCallNotFoundError,
    InvalidArgumentError,
    InvalidStateError,
    TransportError,
)
from rtgcalls.rooms import (
    PlaybackSyncState,
    Room,
    RoomManager,
    RoomParticipant,
    RoomPermission,
    RoomRole,
    RoomState,
    RoomVisibility,
)
from rtgcalls.state import CallState, CallStateMachine
from rtgcalls.stream import CallStreamController, MediaQueue, MediaTrack
from rtgcalls.utils.logging import configure_logging
from rtgcalls.utils.media_probe import validate_source

logger = logging.getLogger("rtgcalls.client")


@dataclass
class _CallSession:
    """Internal state for a single active group call."""

    chat_id: int
    state_machine: CallStateMachine
    queue: MediaQueue
    controller: CallStreamController
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    call_info: GroupCallInfo | None = None
    reconnect_attempts: int = 0
    has_video: bool = False
    video_stopped: bool = True
    muted: bool = False


def _validate_chat_id(chat_id: Any) -> int:
    if isinstance(chat_id, bool) or not isinstance(chat_id, int) or chat_id == 0:
        raise InvalidArgumentError(f"chat_id must be a non-zero integer, got {chat_id!r}.")
    return chat_id


class RTgCalls:
    """Asynchronous Telegram group voice chat & media streaming client."""

    def __init__(
        self,
        client: Any,
        config: RTgCallsConfig | None = None,
        *,
        transport: MediaTransportProtocol | None = None,
        engine: MediaEngineProtocol | None = None,
    ) -> None:
        self._config = config or RTgCallsConfig()
        configure_logging()
        self._adapter: TelegramAdapter = detect_adapter(client)
        self._engine: MediaEngineProtocol = engine or create_media_engine(
            prefer_native=self._config.prefer_native
        )
        self._transport: MediaTransportProtocol
        if transport is not None:
            self._transport = transport
        elif is_webrtc_available():
            self._transport = AiortcWebRTCTransport(
                max_audio_frames=self._config.buffer.max_audio_frames,
                max_video_frames=self._config.buffer.max_video_frames,
                operation_timeout_seconds=self._config.operation_timeout_seconds,
                on_connection_state_change=self._on_transport_connection_state,
            )
        else:
            self._transport = ExternalWebRTCTransport()
        self._events = EventDispatcher()
        self._rooms = RoomManager()
        self._sessions: dict[int, _CallSession] = {}
        self._call_id_to_chat_id: dict[int, int] = {}
        self._started = False
        self._global_lock = asyncio.Lock()

        self._adapter.set_participant_callback(self._on_adapter_participant_update)

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def config(self) -> RTgCallsConfig:
        return self._config

    @property
    def engine_backend(self) -> str:
        return self._engine.backend_name

    @property
    def active_calls(self) -> tuple[int, ...]:
        return tuple(
            cid for cid, sess in self._sessions.items() if sess.state_machine.is_active
        )

    def get_state(self, chat_id: int) -> CallState:
        """Return the current CallState for `chat_id` (or IDLE if not joined)."""
        cid = _validate_chat_id(chat_id)
        sess = self._sessions.get(cid)
        return sess.state_machine.state if sess is not None else CallState.IDLE

    def get_stats(self, chat_id: int) -> dict[str, Any]:
        """Return diagnostic stats for an active call."""
        cid = _validate_chat_id(chat_id)
        sess = self._require_session(cid)
        stats: dict[str, Any] = dict(sess.controller.stats)
        stats["state"] = sess.state_machine.state.value
        stats["muted"] = sess.muted
        stats["queued_tracks"] = len(sess.queue)
        stats["reconnect_attempts"] = sess.reconnect_attempts
        transport_stats_fn = getattr(self._transport, "get_session_stats", None)
        if callable(transport_stats_fn):
            t_stats = transport_stats_fn(cid)
            if isinstance(t_stats, dict) and t_stats:
                stats["transport"] = t_stats
        return stats

    def diagnose_audio_path(
        self, chat_id: int, *, remote_confirmed: bool = False
    ) -> dict[str, Any]:
        """Classify the current audio pipeline stage to pinpoint silent-audio causes."""
        stats = self.get_stats(chat_id)
        transport = stats.get("transport") if isinstance(stats.get("transport"), dict) else {}
        produced = int(stats.get("audio_frames_produced", 0) or 0)
        sent = int(stats.get("audio_frames_sent", 0) or 0)
        transmitted = int(
            transport.get("audio_frames_transmitted", transport.get("audio_frames_sent", sent))
            or 0
        )
        conn_state = str(transport.get("connection_state", "unknown"))
        last_error = stats.get("last_error") or transport.get("last_transport_error")

        if remote_confirmed and transmitted > 0:
            stage = "remote_playback_confirmed"
        elif stats.get("muted"):
            stage = "muted_in_call"
        elif conn_state in {"failed", "closed", "disconnected"}:
            stage = "transport_disconnected"
        elif produced == 0:
            stage = "joined_no_frames_produced"
        elif produced > 0 and sent == 0:
            stage = "frames_produced_encoding_or_engine_failed"
        elif sent > 0 and transmitted == 0:
            stage = "frames_accepted_not_transmitted"
        else:
            stage = "outgoing_media_observed_remote_unverified"

        return {
            "chat_id": chat_id,
            "stage": stage,
            "call_state": stats.get("state"),
            "muted": stats.get("muted", False),
            "audio_frames_produced": produced,
            "audio_frames_sent": sent,
            "audio_frames_transmitted": transmitted,
            "connection_state": conn_state,
            "ice_connection_state": transport.get("ice_connection_state", "unknown"),
            "dtls_state": transport.get("dtls_state", "unknown"),
            "last_error": last_error,
        }

    def get_queue(self, chat_id: int) -> tuple[MediaTrack, ...]:
        """Return queued tracks for `chat_id`."""
        cid = _validate_chat_id(chat_id)
        sess = self._require_session(cid)
        return sess.queue.items

    def clear_queue(self, chat_id: int) -> None:
        """Clear queued tracks for `chat_id`."""
        cid = _validate_chat_id(chat_id)
        sess = self._require_session(cid)
        sess.queue.clear()

    # ------------------------------------------------------------------
    # Event registration decorators
    # ------------------------------------------------------------------

    def on_call_started(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.CALL_STARTED, callback)

    def on_call_joined(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.CALL_JOINED, callback)

    def on_call_left(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.CALL_LEFT, callback)

    def on_playback_started(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PLAYBACK_STARTED, callback)

    def on_playback_paused(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PLAYBACK_PAUSED, callback)

    def on_playback_resumed(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PLAYBACK_RESUMED, callback)

    def on_playback_ended(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PLAYBACK_ENDED, callback)

    def on_stream_replaced(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.STREAM_REPLACED, callback)

    def on_stream_error(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.STREAM_ERROR, callback)

    def on_transport_disconnected(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.TRANSPORT_DISCONNECTED, callback)

    def on_reconnecting(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.RECONNECTING, callback)

    def on_reconnection_succeeded(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.RECONNECTION_SUCCEEDED, callback)

    def on_participant_updated(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PARTICIPANT_UPDATED, callback)

    def on_video_state_changed(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.VIDEO_STATE_CHANGED, callback)

    def on_fatal_error(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.FATAL_ERROR, callback)

    def on_room_created(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.ROOM_CREATED, callback)

    def on_participant_joined(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PARTICIPANT_JOINED, callback)

    def on_participant_left(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.PARTICIPANT_LEFT, callback)

    def on_room_state_changed(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.ROOM_STATE_CHANGED, callback)

    def on_room_closed(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.ROOM_CLOSED, callback)

    def on_track_changed(self, callback: EventCallback | None = None) -> EventCallback:
        return self._events.on(EventType.TRACK_CHANGED, callback)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the underlying Telegram adapter and prepare RTgCalls."""
        async with self._global_lock:
            if self._started:
                return
            await asyncio.wait_for(
                self._adapter.start(),
                timeout=self._config.operation_timeout_seconds,
            )
            self._started = True
            logger.info(
                "RTgCalls started (adapter=%s, engine=%s)",
                self._adapter.name,
                self._engine.backend_name,
            )

    async def stop(self) -> None:
        """Leave all active calls, stop streams, and shut down cleanly."""
        async with self._global_lock:
            if not self._started:
                return
            for chat_id in list(self._sessions):
                with contextlib.suppress(Exception):
                    await self.leave_call(chat_id)
            await self._transport.close_all()
            await self._rooms.close_all()
            with contextlib.suppress(Exception):
                await self._adapter.stop()
            self._sessions.clear()
            self._call_id_to_chat_id.clear()
            self._started = False
            logger.info("RTgCalls stopped")

    async def _create_transport_offer(
        self, chat_id: int, video_config: VideoConfig | None
    ) -> str:
        if video_config is not None and video_config.enabled:
            try:
                return await self._transport.create_offer(
                    chat_id, self._config.audio, video_config=video_config
                )
            except TypeError:
                return await self._transport.create_offer(chat_id, self._config.audio)
        return await self._transport.create_offer(chat_id, self._config.audio)

    async def join_group_call(
        self,
        chat_id: int,
        *,
        join_as: int | str | None = None,
        muted: bool = False,
        video_stopped: bool = True,
        video_config: VideoConfig | None = None,
        create_if_missing: bool = True,
        title: str | None = None,
    ) -> GroupCallInfo:
        """Join an existing group call (or create one if `create_if_missing` is True)."""
        self._require_started()
        cid = _validate_chat_id(chat_id)

        existing = self._sessions.get(cid)
        if existing is not None and existing.state_machine.is_active:
            raise CallAlreadyExistsError(f"Already in an active call for chat_id={cid}.")

        sm = CallStateMachine(CallState.IDLE)
        sm.transition(CallState.JOINING, reason="join_group_call")
        controller = CallStreamController(
            cid,
            self._engine,
            self._transport,
            self._config.buffer,
            ffmpeg_path=self._config.ffmpeg_path,
            on_track_ended=self._handle_track_ended,
            on_stream_error=self._handle_stream_error,
            on_video_state=self._handle_video_state,
        )
        effective_video = (
            video_config if video_config is not None else (self._config.video if not video_stopped else None)
        )
        session = _CallSession(
            chat_id=cid,
            state_machine=sm,
            queue=MediaQueue(max_size=self._config.queue_max_size),
            controller=controller,
            has_video=effective_video is not None and effective_video.enabled,
            video_stopped=video_stopped,
            muted=muted,
        )
        self._sessions[cid] = session

        try:
            call_info = await asyncio.wait_for(
                self._adapter.get_group_call(cid),
                timeout=self._config.operation_timeout_seconds,
            )
            if call_info is None:
                if not create_if_missing:
                    raise GroupCallNotFoundError(f"No active group call in chat_id={cid}.")
                call_info = await asyncio.wait_for(
                    self._adapter.create_group_call(cid, title=title),
                    timeout=self._config.operation_timeout_seconds,
                )
                await self._events.emit(EventType.CALL_STARTED, self, cid)

            offer_json = await self._create_transport_offer(cid, effective_video)
            answer_json = await asyncio.wait_for(
                self._adapter.join_group_call(
                    cid,
                    call_info,
                    offer_json,
                    join_as=join_as,
                    muted=muted,
                    video_stopped=video_stopped,
                ),
                timeout=self._config.operation_timeout_seconds,
            )
            await self._transport.set_answer(cid, answer_json)
            wait_fn = getattr(self._transport, "wait_connected", None)
            if callable(wait_fn):
                connected = await wait_fn(
                    cid, timeout=min(self._config.operation_timeout_seconds, 10.0)
                )
                if not connected:
                    stats_fn = getattr(self._transport, "get_session_stats", None)
                    stats = stats_fn(cid) if callable(stats_fn) else {}
                    conn_state = stats.get("connection_state", "unknown")
                    if conn_state == "failed":
                        raise TransportError(
                            f"WebRTC ICE/DTLS connection failed for chat_id={cid}."
                        )
                    logger.warning(
                        "WebRTC connection for chat_id=%s did not reach 'connected' within timeout "
                        "(state=%s); continuing.",
                        cid,
                        conn_state,
                    )

            session.call_info = call_info
            self._call_id_to_chat_id[call_info.call_id] = cid
            sm.transition(CallState.JOINED, reason="joined")
            await self._events.emit(EventType.CALL_JOINED, self, cid)
            return call_info
        except Exception:
            if sm.can_transition_to(CallState.ERROR):
                sm.transition(CallState.ERROR, reason="join_failed")
            await self._cleanup_session(cid)
            raise

    async def leave_call(self, chat_id: int) -> None:
        """Stop playback, leave the Telegram group call, and clean up resources."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)

        async with session.lock:
            if not session.state_machine.can_leave:
                raise InvalidStateError(
                    f"Cannot leave call in state {session.state_machine.state.value!r}.",
                    current_state=session.state_machine.state.value,
                )
            session.state_machine.transition(CallState.LEAVING, reason="leave_call")
            try:
                await session.controller.stop()
                session.queue.clear()
                if session.call_info is not None:
                    ssrc_fn = getattr(self._transport, "get_session_ssrc", None)
                    source = int(ssrc_fn(cid)) if callable(ssrc_fn) else 0
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(
                            self._adapter.leave_group_call(
                                cid, session.call_info, source=source
                            ),
                            timeout=self._config.operation_timeout_seconds,
                        )
                    self._call_id_to_chat_id.pop(session.call_info.call_id, None)
                await self._transport.close_session(cid)
                session.state_machine.transition(CallState.ENDED, reason="left")
            finally:
                self._sessions.pop(cid, None)
            await self._events.emit(EventType.CALL_LEFT, self, cid)

    async def play(
        self,
        chat_id: int,
        source: str,
        *,
        audio_config: AudioConfig | None = None,
        video_config: VideoConfig | None = None,
        volume: int | None = None,
        speed: float = 1.0,
        seek_seconds: float = 0.0,
        include_video: bool = False,
        auto_join: bool = True,
        create_if_missing: bool = False,
        join_as: int | str | None = None,
        muted: bool = False,
    ) -> None:
        """Start or replace playback in a group call (auto-joining if `auto_join` is True)."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        validated_source = validate_source(source)
        vol = self._config.default_volume if volume is None else volume
        if not 0 <= vol <= 200:
            raise InvalidArgumentError(f"volume must be between 0 and 200, got {vol}.")
        if not 0.25 <= speed <= 4.0:
            raise InvalidArgumentError(f"speed must be between 0.25 and 4.0, got {speed}.")
        if seek_seconds < 0:
            raise InvalidArgumentError(f"seek_seconds must be >= 0, got {seek_seconds}.")

        effective_video_cfg = (video_config or self._config.video) if include_video else None
        if cid not in self._sessions and auto_join:
            await self.join_group_call(
                cid,
                join_as=join_as,
                muted=muted,
                video_stopped=not include_video,
                video_config=effective_video_cfg,
                create_if_missing=create_if_missing,
            )

        session = self._require_session(cid)
        async with session.lock:
            if not session.state_machine.can_play:
                raise InvalidStateError(
                    f"Cannot start playback while call is in state {session.state_machine.state.value!r}.",
                    current_state=session.state_machine.state.value,
                )
            await self._sync_session_video_state(
                session,
                effective_video_cfg,
                include_video=include_video,
                join_as=join_as,
                muted=muted,
            )
            if not muted and session.muted and session.call_info is not None:
                await self._adapter.set_self_muted(cid, session.call_info, muted=False)
                session.muted = False

            track = MediaTrack(
                source=validated_source,
                audio_config=audio_config or self._config.audio,
                video_config=effective_video_cfg,
                volume=vol,
                speed=speed,
                seek_seconds=seek_seconds,
                include_video=include_video,
            )
            was_playing = session.state_machine.state in {CallState.PLAYING, CallState.PAUSED}
            await session.controller.start_track(track)
            session.reconnect_attempts = 0
            session.state_machine.transition(CallState.PLAYING, reason="play")
            if was_playing:
                await self._events.emit(EventType.STREAM_REPLACED, self, cid, track)
                await self._events.emit(EventType.TRACK_CHANGED, self, cid, track)
            await self._events.emit(EventType.PLAYBACK_STARTED, self, cid, track)

    async def enqueue(
        self,
        chat_id: int,
        source: str,
        *,
        audio_config: AudioConfig | None = None,
        video_config: VideoConfig | None = None,
        volume: int | None = None,
        speed: float = 1.0,
        include_video: bool = False,
    ) -> int:
        """Enqueue a track, or start playing immediately if the call is idle (JOINED)."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        validated_source = validate_source(source)
        session = self._require_session(cid)

        if session.state_machine.state == CallState.JOINED:
            await self.play(
                cid,
                validated_source,
                audio_config=audio_config,
                video_config=video_config,
                volume=volume,
                speed=speed,
                include_video=include_video,
            )
            return 0

        vol = self._config.default_volume if volume is None else volume
        track = MediaTrack(
            source=validated_source,
            audio_config=audio_config or self._config.audio,
            video_config=(video_config or self._config.video) if include_video else None,
            volume=vol,
            speed=speed,
            include_video=include_video,
        )
        return session.queue.enqueue(track)

    async def skip(self, chat_id: int) -> bool:
        """Skip to the next queued track, or stop playback if queue is empty."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)
        next_track = session.queue.pop_next()
        if next_track is None:
            await self.stop_playback(cid)
            return False
        await self.play(
            cid,
            next_track.source,
            audio_config=next_track.audio_config,
            video_config=next_track.video_config,
            volume=next_track.volume,
            speed=next_track.speed,
            include_video=next_track.include_video,
        )
        return True

    async def stop_playback(self, chat_id: int) -> None:
        """Stop current playback while remaining in the group call."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)
        async with session.lock:
            await session.controller.stop()
            if session.call_info is not None and not session.video_stopped:
                with contextlib.suppress(Exception):
                    await self._adapter.set_self_video_stopped(
                        cid, session.call_info, video_stopped=True
                    )
                session.video_stopped = True
            if session.state_machine.state in {CallState.PLAYING, CallState.PAUSED}:
                session.state_machine.transition(CallState.JOINED, reason="stop_playback")

    async def pause(self, chat_id: int) -> None:
        """Pause active playback."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)
        async with session.lock:
            if not session.state_machine.can_pause:
                raise InvalidStateError(
                    f"Cannot pause while call is in state {session.state_machine.state.value!r}.",
                    current_state=session.state_machine.state.value,
                )
            await session.controller.pause()
            session.state_machine.transition(CallState.PAUSED, reason="pause")
            await self._events.emit(EventType.PLAYBACK_PAUSED, self, cid)

    async def resume(self, chat_id: int) -> None:
        """Resume paused playback."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)
        async with session.lock:
            if not session.state_machine.can_resume:
                raise InvalidStateError(
                    f"Cannot resume while call is in state {session.state_machine.state.value!r}.",
                    current_state=session.state_machine.state.value,
                )
            await session.controller.resume()
            session.state_machine.transition(CallState.PLAYING, reason="resume")
            await self._events.emit(EventType.PLAYBACK_RESUMED, self, cid)

    async def set_volume(self, chat_id: int, volume: int) -> None:
        """Set playback volume (0 to 200 percent)."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        if isinstance(volume, bool) or not isinstance(volume, int) or not 0 <= volume <= 200:
            raise InvalidArgumentError(f"volume must be an integer between 0 and 200, got {volume!r}.")
        session = self._require_session(cid)
        session.controller.set_volume(volume)

    async def mute(self, chat_id: int) -> None:
        """Mute self in the active Telegram group call."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)
        if session.call_info is None:
            raise CallNotFoundError(f"No active group call info for chat_id={cid}.")
        await self._adapter.set_self_muted(cid, session.call_info, muted=True)
        session.muted = True

    async def unmute(self, chat_id: int) -> None:
        """Unmute self in the active Telegram group call."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        session = self._require_session(cid)
        if session.call_info is None:
            raise CallNotFoundError(f"No active group call info for chat_id={cid}.")
        await self._adapter.set_self_muted(cid, session.call_info, muted=False)
        session.muted = False

    async def seek(self, chat_id: int, position_seconds: float) -> None:
        """Seek the current track to `position_seconds`."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        if isinstance(position_seconds, bool) or not isinstance(position_seconds, (int, float)):
            raise InvalidArgumentError("position_seconds must be a number.")
        if position_seconds < 0:
            raise InvalidArgumentError(f"position_seconds must be >= 0, got {position_seconds}.")
        session = self._require_session(cid)
        async with session.lock:
            if not session.state_machine.can_seek:
                raise InvalidStateError(
                    f"Cannot seek while call is in state {session.state_machine.state.value!r}.",
                    current_state=session.state_machine.state.value,
                )
            await session.controller.seek(float(position_seconds))

    async def set_speed(self, chat_id: int, speed: float) -> None:
        """Adjust playback speed (0.25x to 4.0x)."""
        self._require_started()
        cid = _validate_chat_id(chat_id)
        if not 0.25 <= speed <= 4.0:
            raise InvalidArgumentError(f"speed must be between 0.25 and 4.0, got {speed}.")
        session = self._require_session(cid)
        async with session.lock:
            if not session.state_machine.can_seek:
                raise InvalidStateError(
                    f"Cannot set speed while call is in state {session.state_machine.state.value!r}.",
                    current_state=session.state_machine.state.value,
                )
            await session.controller.set_speed(float(speed))

    # ------------------------------------------------------------------
    # Room Management & Synchronized Playback State
    # ------------------------------------------------------------------

    async def create_room(
        self,
        owner_id: str = "default",
        *,
        room_id: str | None = None,
        visibility: RoomVisibility = RoomVisibility.PUBLIC,
        access_code: str | None = None,
        max_participants: int = 100,
        chat_id: int | None = None,
    ) -> Room:
        """Create an in-memory RTgCalls room with a unique shareable room_id."""
        self._require_started()
        if chat_id is not None:
            _validate_chat_id(chat_id)
        room = await self._rooms.create_room(
            owner_id=owner_id,
            room_id=room_id,
            visibility=visibility,
            access_code=access_code,
            max_participants=max_participants,
            chat_id=chat_id,
        )
        await self._events.emit(EventType.ROOM_CREATED, self, room)
        return room

    def get_room(self, room_id: str) -> Room:
        """Return an existing room by room_id."""
        self._require_started()
        return self._rooms.get_room(room_id)

    def list_rooms(self, *, include_closed: bool = False) -> tuple[Room, ...]:
        """List rooms managed by this client."""
        self._require_started()
        return self._rooms.list_rooms(include_closed=include_closed)

    async def join_room(
        self,
        room_id: str,
        participant_id: str = "default",
        *,
        access_code: str | None = None,
        role: RoomRole = RoomRole.LISTENER,
    ) -> RoomParticipant:
        """Join an existing room by room_id."""
        self._require_started()
        room = self._rooms.get_room(room_id)
        prev_state = room.state
        participant = await self._rooms.join_room(
            room_id,
            participant_id=participant_id,
            access_code=access_code,
            role=role,
        )
        await self._events.emit(EventType.PARTICIPANT_JOINED, self, room_id, participant)
        if room.state != prev_state:
            await self._events.emit(EventType.ROOM_STATE_CHANGED, self, room, room.state)
        return participant

    async def leave_room(self, room_id: str, participant_id: str = "default") -> RoomParticipant:
        """Leave a room safely."""
        self._require_started()
        participant = await self._rooms.leave_room(room_id, participant_id=participant_id)
        await self._events.emit(EventType.PARTICIPANT_LEFT, self, room_id, participant)
        return participant

    async def close_room(self, room_id: str, *, requester_id: str = "default") -> Room:
        """Close a room (requires owner or CLOSE_ROOM permission)."""
        self._require_started()
        room = await self._rooms.close_room(room_id, requester_id=requester_id)
        await self._events.emit(EventType.ROOM_STATE_CHANGED, self, room, RoomState.CLOSED)
        await self._events.emit(EventType.ROOM_CLOSED, self, room)
        return room

    async def set_room_participant_role(
        self,
        room_id: str,
        participant_id: str,
        role: RoomRole,
        *,
        requester_id: str = "default",
    ) -> RoomParticipant:
        """Update a room participant's role and default permissions."""
        self._require_started()
        return await self._rooms.set_participant_role(
            room_id,
            participant_id,
            role,
            requester_id=requester_id,
        )

    async def grant_room_permission(
        self,
        room_id: str,
        participant_id: str,
        permission: RoomPermission,
        *,
        requester_id: str = "default",
    ) -> RoomParticipant:
        """Grant a permission to a room participant."""
        self._require_started()
        return await self._rooms.grant_permission(
            room_id,
            participant_id,
            permission,
            requester_id=requester_id,
        )

    async def revoke_room_permission(
        self,
        room_id: str,
        participant_id: str,
        permission: RoomPermission,
        *,
        requester_id: str = "default",
    ) -> RoomParticipant:
        """Revoke a permission from a room participant."""
        self._require_started()
        return await self._rooms.revoke_permission(
            room_id,
            participant_id,
            permission,
            requester_id=requester_id,
        )

    async def sync_room_playback(
        self,
        room_id: str,
        *,
        requester_id: str = "default",
        track_source: str | None = None,
        is_playing: bool = True,
        position_seconds: float = 0.0,
        speed: float = 1.0,
    ) -> PlaybackSyncState:
        """Update synchronized playback state for a room and emit room sync events."""
        self._require_started()
        room = self._rooms.get_room(room_id)
        prev_track = room.playback_sync.track_source
        prev_state = room.state
        sync_state = await self._rooms.update_playback_sync(
            room_id,
            requester_id=requester_id,
            track_source=track_source,
            is_playing=is_playing,
            position_seconds=position_seconds,
            speed=speed,
        )
        if track_source is not None and track_source != prev_track:
            await self._events.emit(EventType.TRACK_CHANGED, self, room_id, sync_state)
        if room.state != prev_state:
            await self._events.emit(EventType.ROOM_STATE_CHANGED, self, room, room.state)
        return sync_state

    async def pause_room_playback(
        self,
        room_id: str,
        *,
        requester_id: str = "default",
    ) -> PlaybackSyncState:
        """Pause synchronized room playback while preserving monotonic elapsed position."""
        self._require_started()
        room = self._rooms.get_room(room_id)
        prev_state = room.state
        sync_state = await self._rooms.pause_playback_sync(room_id, requester_id=requester_id)
        if room.state != prev_state:
            await self._events.emit(EventType.ROOM_STATE_CHANGED, self, room, room.state)
        return sync_state

    async def resume_room_playback(
        self,
        room_id: str,
        *,
        requester_id: str = "default",
    ) -> PlaybackSyncState:
        """Resume synchronized room playback from its paused position."""
        self._require_started()
        room = self._rooms.get_room(room_id)
        prev_state = room.state
        sync_state = await self._rooms.resume_playback_sync(room_id, requester_id=requester_id)
        if room.state != prev_state:
            await self._events.emit(EventType.ROOM_STATE_CHANGED, self, room, room.state)
        return sync_state

    def get_room_playback_sync(self, room_id: str) -> dict[str, object]:
        """Return a serializable synchronized playback snapshot for late joiners."""
        self._require_started()
        return self._rooms.get_room(room_id).playback_sync.snapshot()

    # ------------------------------------------------------------------
    # Internal callbacks & recovery
    # ------------------------------------------------------------------

    def _require_started(self) -> None:
        if not self._started:
            raise ClientNotStartedError("RTgCalls.start() must be called before using this method.")

    def _require_session(self, chat_id: int) -> _CallSession:
        sess = self._sessions.get(chat_id)
        if sess is None or not sess.state_machine.is_active:
            raise CallNotFoundError(f"No active call found for chat_id={chat_id}.")
        return sess

    async def _cleanup_session(self, chat_id: int) -> None:
        session = self._sessions.pop(chat_id, None)
        if session is not None:
            with contextlib.suppress(Exception):
                await session.controller.stop()
            if session.call_info is not None:
                self._call_id_to_chat_id.pop(session.call_info.call_id, None)
        with contextlib.suppress(Exception):
            await self._transport.close_session(chat_id)

    async def _handle_track_ended(self, chat_id: int, track: MediaTrack) -> None:
        session = self._sessions.get(chat_id)
        if session is None or not session.state_machine.is_active:
            return

        await self._events.emit(EventType.PLAYBACK_ENDED, self, chat_id)

        next_track = session.queue.pop_next()
        if next_track is not None:
            try:
                await self._sync_session_video_state(
                    session,
                    next_track.video_config,
                    include_video=next_track.include_video,
                )
                await session.controller.start_track(next_track)
                await self._events.emit(EventType.PLAYBACK_STARTED, self, chat_id, next_track)
                return
            except Exception as exc:
                await self._handle_stream_error(chat_id, exc)
                return

        if session.state_machine.can_transition_to(CallState.JOINED):
            session.state_machine.transition(CallState.JOINED, reason="playback_ended")

    async def _handle_stream_error(self, chat_id: int, exc: Exception) -> None:
        session = self._sessions.get(chat_id)
        if session is None:
            return

        await self._events.emit(EventType.STREAM_ERROR, self, chat_id, exc)
        rc = self._config.reconnect
        current_track = session.controller.current_track
        if rc.enabled and current_track is not None and session.reconnect_attempts < rc.max_attempts:
            session.reconnect_attempts += 1
            delay = rc.delay_for_attempt(session.reconnect_attempts)
            if session.state_machine.can_transition_to(CallState.RECONNECTING):
                session.state_machine.transition(
                    CallState.RECONNECTING,
                    reason=f"retry_{session.reconnect_attempts}",
                )
            await self._events.emit(
                EventType.RECONNECTING, self, chat_id, session.reconnect_attempts
            )
            await asyncio.sleep(delay)
            if chat_id in self._sessions and session.state_machine.state == CallState.RECONNECTING:
                try:
                    await session.controller.start_track(current_track)
                    session.state_machine.transition(CallState.PLAYING, reason="reconnected")
                    await self._events.emit(
                        EventType.RECONNECTION_SUCCEEDED, self, chat_id, session.reconnect_attempts
                    )
                    return
                except Exception as retry_exc:
                    logger.warning(
                        "Reconnect attempt %d failed for chat_id=%s: %s",
                        session.reconnect_attempts,
                        chat_id,
                        retry_exc,
                    )
                    await self._handle_stream_error(chat_id, retry_exc)
                    return

        if session.state_machine.can_transition_to(CallState.ERROR):
            session.state_machine.transition(CallState.ERROR, reason="stream_failed")
        await self._events.emit(EventType.FATAL_ERROR, self, chat_id, exc)

    async def _sync_session_video_state(
        self,
        session: _CallSession,
        video_config: VideoConfig | None,
        *,
        include_video: bool,
        join_as: int | str | None = None,
        muted: bool = False,
    ) -> None:
        """Negotiate video m-line or toggle video_stopped to match `include_video`."""
        cid = session.chat_id
        if include_video and not session.has_video and session.call_info is not None:
            await session.controller.stop()
            offer_json = await self._create_transport_offer(cid, video_config)
            answer_json = await asyncio.wait_for(
                self._adapter.join_group_call(
                    cid,
                    session.call_info,
                    offer_json,
                    join_as=join_as,
                    muted=muted,
                    video_stopped=False,
                ),
                timeout=self._config.operation_timeout_seconds,
            )
            await self._transport.set_answer(cid, answer_json)
            wait_fn = getattr(self._transport, "wait_connected", None)
            if callable(wait_fn):
                connected = await wait_fn(
                    cid, timeout=min(self._config.operation_timeout_seconds, 10.0)
                )
                if not connected:
                    stats_fn = getattr(self._transport, "get_session_stats", None)
                    stats = stats_fn(cid) if callable(stats_fn) else {}
                    conn_state = stats.get("connection_state", "unknown")
                    if conn_state == "failed":
                        raise TransportError(
                            f"WebRTC ICE/DTLS connection failed for chat_id={cid}."
                        )
                    logger.warning(
                        "WebRTC connection for chat_id=%s did not reach 'connected' within timeout "
                        "(state=%s); continuing.",
                        cid,
                        conn_state,
                    )
            session.has_video = True
            session.video_stopped = False
        elif session.call_info is not None and session.video_stopped == include_video:
            await self._adapter.set_self_video_stopped(
                cid, session.call_info, video_stopped=not include_video
            )
            session.video_stopped = not include_video

    async def _on_transport_connection_state(self, chat_id: int, state: str) -> None:
        session = self._sessions.get(chat_id)
        if session is None or not session.state_machine.is_active:
            return
        if state in {"failed", "disconnected", "closed"}:
            await self._events.emit(EventType.TRANSPORT_DISCONNECTED, self, chat_id, state)

    async def _handle_video_state(self, chat_id: int, active: bool) -> None:
        await self._events.emit(EventType.VIDEO_STATE_CHANGED, self, chat_id, active)

    async def _on_adapter_participant_update(self, info: ParticipantInfo) -> None:
        resolved_chat = self._call_id_to_chat_id.get(info.chat_id, info.chat_id)
        await self._events.emit(EventType.PARTICIPANT_UPDATED, self, resolved_chat, info)
