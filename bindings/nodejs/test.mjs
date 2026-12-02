import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const rtg = require("./index.js");

assert.equal(rtg.version(), "0.1.0");
assert.equal(rtg.abiVersion(), 1);

// Native RingBuffer test
const rb = new rtg.RingBuffer(32);
assert.equal(rb.capacity, 32);
assert.equal(rb.write(Buffer.from("hello-rtgcore")), 13);
assert.equal(rb.size, 13);
assert.equal(rb.read(13).toString(), "hello-rtgcore");
assert.equal(rb.size, 0);

// Native PCM16 volume scaling & RMS
const pcm = Buffer.alloc(4);
pcm.writeInt16LE(1000, 0);
pcm.writeInt16LE(-1000, 2);
const scaled = rtg.scalePcm16Volume(pcm, 50);
assert.equal(scaled.readInt16LE(0), 500);
assert.equal(scaled.readInt16LE(2), -500);
assert.ok(rtg.computeRmsLevel(pcm) > 0);

// RoomManager test
const rooms = new rtg.RoomManager();
const room = rooms.createRoom({ ownerId: "alice", visibility: "private", accessCode: "xyz", maxParticipants: 2 });
assert.throws(() => rooms.joinRoom(room.roomId, { participantId: "eve", accessCode: "bad" }));
const bob = rooms.joinRoom(room.roomId, { participantId: "bob", accessCode: "xyz" });
assert.equal(bob.participantId, "bob");
rooms.leaveRoom(room.roomId, "bob");
rooms.closeRoom(room.roomId, "alice");

console.log("All Node.js N-API & RoomManager tests passed.");
