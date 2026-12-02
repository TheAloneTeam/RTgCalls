# RTgCalls Documentation

**Real-Time Power. Developer Freedom.**

RTgCalls (`import rtgcalls`) is an independent asynchronous Python library for Telegram group voice chat signaling, bounded-memory audio/video streaming, and multi-account call management, backed by the optional C++17 **RTgCore** engine.

## High-Level Architecture

```mermaid
flowchart TD
    UserApp["User Async Application"] --> API["Python SDK (RTgCalls)"]
    API --> SM["CallStateMachine & EventDispatcher"]
    API --> Adapter["TelegramAdapter (Pyrogram / Telethon / Mock)"]
    API --> Stream["CallStreamController & MediaQueue"]
    Stream --> FFmpeg["FFmpeg AudioStream / VideoStream"]
    Stream --> Engine["MediaEngine (RTgCore C++17 / Python Fallback)"]
    Stream --> Transport["MediaTransportProtocol (Loopback / External WebRTC)"]
```

## Quick Links

- [Getting Started](getting-started.md)
- [API Reference](api-reference.md)
- [Architecture](architecture.md)
- [Compatibility Matrix](compatibility.md)
