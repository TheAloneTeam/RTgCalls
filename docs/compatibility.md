# Compatibility Matrix

| Component | Status | Notes |
| --- | --- | --- |
| Python 3.10 – 3.12 | Supported | Tested on Python 3.11.2 locally; 3.10–3.12 in CI |
| Linux (x86_64) | Tested | Wheel, sdist, C++17 `RTgCore`, and FFmpeg verified |
| Windows / macOS | CI Configured | Workflows provided; not locally tested on those OSes |
| Pyrogram (`>=2.0`) | Signaling Tested | Verified against `Pyrogram 2.0.106` TL objects |
| Telethon (`>=1.30`) | Signaling Tested | Verified against `Telethon 1.41.2` TL objects |
| Hydrogram | Experimental | Shares Pyrogram adapter path; not tested against live Hydrogram |
| Live WebRTC SFU Audio/Video | External Boundary | Requires binding a DTLS-SRTP/WebRTC peer to `MediaTransportProtocol` |
