"""Multi-account assistant manager for RTgCalls."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
import logging
from typing import Any

from rtgcalls.client import RTgCalls
from rtgcalls.config import RTgCallsConfig
from rtgcalls.engine.base import MediaTransportProtocol
from rtgcalls.exceptions import CallNotFoundError, InvalidArgumentError, RTgCallsError

logger = logging.getLogger("rtgcalls.multi_account")


@dataclass
class AccountEntry:
    """Represents one assistant account managed by MultiAccountRTgCalls."""

    account_id: str
    calls: RTgCalls
    healthy: bool = True
    assigned_chats: set[int] = field(default_factory=set)


class MultiAccountRTgCalls:
    """Manages multiple independent RTgCalls assistant instances."""

    def __init__(
        self,
        *,
        config: RTgCallsConfig | None = None,
        health_check_interval_seconds: float = 30.0,
    ) -> None:
        if health_check_interval_seconds <= 0:
            raise InvalidArgumentError("health_check_interval_seconds must be > 0.")
        self._default_config = config or RTgCallsConfig()
        self._health_interval = health_check_interval_seconds
        self._accounts: dict[str, AccountEntry] = {}
        self._chat_assignments: dict[int, str] = {}
        self._health_task: asyncio.Task[None] | None = None
        self._started = False

    @property
    def account_ids(self) -> tuple[str, ...]:
        return tuple(self._accounts.keys())

    def add_account(
        self,
        account_id: str,
        client: Any,
        *,
        config: RTgCallsConfig | None = None,
        transport: MediaTransportProtocol | None = None,
    ) -> RTgCalls:
        """Register an assistant client under a non-secret `account_id`."""
        if not account_id or not isinstance(account_id, str):
            raise InvalidArgumentError("account_id must be a non-empty string.")
        if account_id in self._accounts:
            raise InvalidArgumentError(f"Account {account_id!r} is already registered.")
        instance = RTgCalls(client, config=config or self._default_config, transport=transport)
        self._accounts[account_id] = AccountEntry(account_id=account_id, calls=instance)
        return instance

    def get_account(self, account_id: str) -> RTgCalls:
        entry = self._accounts.get(account_id)
        if entry is None:
            raise InvalidArgumentError(f"Unknown account_id {account_id!r}.")
        return entry.calls

    def get_account_for_chat(self, chat_id: int) -> RTgCalls:
        account_id = self._chat_assignments.get(chat_id)
        if account_id is None:
            raise CallNotFoundError(f"No assistant account assigned to chat_id={chat_id}.")
        return self._accounts[account_id].calls

    async def start(self) -> None:
        """Start all registered assistant accounts and start health monitoring."""
        if self._started:
            return
        if not self._accounts:
            raise RTgCallsError("Cannot start MultiAccountRTgCalls with zero registered accounts.")
        for entry in self._accounts.values():
            await entry.calls.start()
            entry.healthy = True
        self._started = True
        self._health_task = asyncio.create_task(
            self._health_monitor_loop(),
            name="rtgcalls-multi-health",
        )

    async def stop(self) -> None:
        """Stop health monitoring and gracefully shut down all accounts."""
        self._started = False
        if self._health_task is not None and not self._health_task.done():
            self._health_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._health_task
        self._health_task = None

        for entry in self._accounts.values():
            with contextlib.suppress(Exception):
                await entry.calls.stop()
            entry.assigned_chats.clear()
        self._chat_assignments.clear()

    def _select_account(self, preferred_account_id: str | None = None) -> AccountEntry:
        if preferred_account_id is not None:
            entry = self._accounts.get(preferred_account_id)
            if entry is None:
                raise InvalidArgumentError(f"Unknown account_id {preferred_account_id!r}.")
            if not entry.healthy:
                raise RTgCallsError(f"Account {preferred_account_id!r} is currently unhealthy.")
            return entry

        healthy = [e for e in self._accounts.values() if e.healthy]
        if not healthy:
            raise RTgCallsError("No healthy assistant accounts available.")
        return min(healthy, key=lambda e: len(e.assigned_chats))

    async def join_group_call(
        self,
        chat_id: int,
        *,
        account_id: str | None = None,
        **kwargs: Any,
    ) -> str:
        """Assign an account (least-loaded by default) and join the group call."""
        if chat_id in self._chat_assignments:
            assigned = self._chat_assignments[chat_id]
            await self._accounts[assigned].calls.join_group_call(chat_id, **kwargs)
            return assigned

        entry = self._select_account(account_id)
        await entry.calls.join_group_call(chat_id, **kwargs)
        entry.assigned_chats.add(chat_id)
        self._chat_assignments[chat_id] = entry.account_id
        return entry.account_id

    async def play(self, chat_id: int, source: str, **kwargs: Any) -> None:
        calls = self.get_account_for_chat(chat_id)
        await calls.play(chat_id, source, **kwargs)

    async def pause(self, chat_id: int) -> None:
        await self.get_account_for_chat(chat_id).pause(chat_id)

    async def resume(self, chat_id: int) -> None:
        await self.get_account_for_chat(chat_id).resume(chat_id)

    async def set_volume(self, chat_id: int, volume: int) -> None:
        await self.get_account_for_chat(chat_id).set_volume(chat_id, volume)

    async def seek(self, chat_id: int, position_seconds: float) -> None:
        await self.get_account_for_chat(chat_id).seek(chat_id, position_seconds)

    async def leave_call(self, chat_id: int) -> None:
        account_id = self._chat_assignments.pop(chat_id, None)
        if account_id is None:
            raise CallNotFoundError(f"No assistant account assigned to chat_id={chat_id}.")
        entry = self._accounts[account_id]
        entry.assigned_chats.discard(chat_id)
        await entry.calls.leave_call(chat_id)

    async def check_health(self) -> dict[str, bool]:
        """Run a single health check pass across all accounts and attempt recovery."""
        results: dict[str, bool] = {}
        for account_id, entry in self._accounts.items():
            healthy = await entry.calls._adapter.is_healthy()
            if not healthy and self._started:
                logger.warning("Assistant account %s unhealthy; attempting reconnect", account_id)
                try:
                    await entry.calls._adapter.start()
                    healthy = await entry.calls._adapter.is_healthy()
                except Exception:
                    logger.exception("Reconnect failed for assistant account %s", account_id)
                    healthy = False
            entry.healthy = healthy
            results[account_id] = healthy
        return results

    async def _health_monitor_loop(self) -> None:
        try:
            while self._started:
                await asyncio.sleep(self._health_interval)
                await self.check_health()
        except asyncio.CancelledError:
            raise
