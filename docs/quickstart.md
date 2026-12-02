# Quick Start

See [examples/basic_playback.py](../examples/basic_playback.py) and [examples/event_handlers.py](../examples/event_handlers.py) for runnable scripts.

```python
import asyncio
from rtgcalls import MockTelegramAdapter, MockTransport, RTgCalls

async def main() -> None:
    calls = RTgCalls(MockTelegramAdapter(), transport=MockTransport())
    await calls.start()
    await calls.join_group_call(-100123456)
    await calls.play(-100123456, "sample.mp3")
    await calls.pause(-100123456)
    await calls.resume(-100123456)
    await calls.set_volume(-100123456, 75)
    await calls.seek(-100123456, 10)
    await calls.leave_call(-100123456)
    await calls.stop()

asyncio.run(main())
```
