"""Unit tests for MultiAccountRTgCalls."""

from __future__ import annotations

import unittest

from rtgcalls import MockTelegramAdapter, MockTransport, MultiAccountRTgCalls


class TestMultiAccount(unittest.IsolatedAsyncioTestCase):
    async def test_least_loaded_assignment_and_health_recovery(self) -> None:
        manager = MultiAccountRTgCalls(health_check_interval_seconds=60.0)
        a1 = MockTelegramAdapter()
        a2 = MockTelegramAdapter()
        manager.add_account("acc1", a1, transport=MockTransport())
        manager.add_account("acc2", a2, transport=MockTransport())

        await manager.start()
        try:
            assigned_1 = await manager.join_group_call(-1001)
            assigned_2 = await manager.join_group_call(-1002)
            self.assertNotEqual(assigned_1, assigned_2)
            self.assertEqual(set(manager.account_ids), {"acc1", "acc2"})

            # Simulate transient disconnect on a1 and verify health check recovers it
            a1._connected = False
            health = await manager.check_health()
            self.assertEqual(health, {"acc1": True, "acc2": True})

            await manager.leave_call(-1001)
            await manager.leave_call(-1002)
        finally:
            await manager.stop()


if __name__ == "__main__":
    unittest.main()
