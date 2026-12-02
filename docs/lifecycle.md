# Call Lifecycle

Every active chat has an isolated `CallStateMachine`. Invalid operations raise `InvalidStateError`.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> JOINING: join_group_call()
    JOINING --> JOINED: signaling ok
    JOINING --> ERROR: join failed
    JOINED --> PLAYING: play()
    PLAYING --> PAUSED: pause()
    PAUSED --> PLAYING: resume()
    PLAYING --> JOINED: playback_ended / stop_playback()
    PLAYING --> RECONNECTING: stream error
    RECONNECTING --> PLAYING: reconnect ok
    RECONNECTING --> ERROR: max attempts exceeded
    JOINED --> LEAVING: leave_call()
    PLAYING --> LEAVING: leave_call()
    PAUSED --> LEAVING: leave_call()
    LEAVING --> ENDED
    ENDED --> [*]
```
