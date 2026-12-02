"use strict";

const crypto = require("node:crypto");
const path = require("node:path");
const { EventEmitter } = require("node:events");

const native = require(path.join(__dirname, "build", "rtgcore.node"));

class RingBuffer {
  constructor(capacity) {
    this._handle = native.ringBufferCreate(capacity);
    this.capacity = capacity;
  }

  write(buf) {
    return native.ringBufferWrite(this._handle, buf);
  }

  read(maxLen) {
    return native.ringBufferRead(this._handle, maxLen);
  }

  get size() {
    return native.ringBufferSize(this._handle);
  }
}

class RoomManager extends EventEmitter {
  constructor() {
    super();
    this._rooms = new Map();
  }

  createRoom({ ownerId = "default", roomId = null, visibility = "public", accessCode = null, maxParticipants = 100 } = {}) {
    if (visibility === "private" && (!accessCode || !String(accessCode).trim())) {
      throw new Error("Private rooms require a non-empty accessCode.");
    }
    const rid = roomId || crypto.randomBytes(6).toString("base64url");
    if (this._rooms.has(rid)) {
      throw new Error(`Room ${rid} already exists.`);
    }
    const digest = accessCode ? crypto.createHash("sha256").update(String(accessCode)).digest("hex") : null;
    const room = {
      roomId: rid,
      ownerId,
      visibility,
      maxParticipants,
      state: "created",
      participants: new Map([[ownerId, { participantId: ownerId, role: "owner", connected: true }]]),
      playbackSync: { trackSource: null, isPlaying: false, positionSeconds: 0, syncMs: performance.now(), speed: 1.0 },
      _digest: digest,
    };
    this._rooms.set(rid, room);
    this.emit("roomCreated", { roomId: rid, ownerId, visibility });
    return room;
  }

  joinRoom(roomId, { participantId = "default", accessCode = null } = {}) {
    const room = this._rooms.get(roomId);
    if (!room) throw new Error(`Room ${roomId} not found.`);
    if (room.state === "closed") throw new Error(`Room ${roomId} is closed.`);
    if (room.participants.has(participantId)) throw new Error(`Participant ${participantId} already in room.`);
    if (room.participants.size >= room.maxParticipants) throw new Error(`Room ${roomId} is full.`);
    if (room._digest) {
      const candidate = crypto.createHash("sha256").update(String(accessCode || "")).digest("hex");
      if (!crypto.timingSafeEqual(Buffer.from(room._digest), Buffer.from(candidate))) {
        throw new Error(`Invalid accessCode for room ${roomId}.`);
      }
    }
    const participant = { participantId, role: "listener", connected: true };
    room.participants.set(participantId, participant);
    if (room.state === "created") room.state = "active";
    this.emit("participantJoined", { roomId, participant });
    return participant;
  }

  leaveRoom(roomId, participantId = "default") {
    const room = this._rooms.get(roomId);
    if (!room) throw new Error(`Room ${roomId} not found.`);
    if (room.state === "closed") throw new Error(`Room ${roomId} is closed.`);
    const p = room.participants.get(participantId);
    if (!p) throw new Error(`Participant ${participantId} not in room.`);
    room.participants.delete(participantId);
    p.connected = false;
    this.emit("participantLeft", { roomId, participant: p });
    return p;
  }

  closeRoom(roomId, requesterId = "default") {
    const room = this._rooms.get(roomId);
    if (!room) throw new Error(`Room ${roomId} not found.`);
    if (requesterId !== room.ownerId) throw new Error(`Only owner can close room ${roomId}.`);
    room.state = "closed";
    room.playbackSync.isPlaying = false;
    room.participants.clear();
    this.emit("roomClosed", { roomId });
    return room;
  }
}

module.exports = {
  version: native.version,
  abiVersion: native.abiVersion,
  scalePcm16Volume: native.scalePcm16Volume,
  computeRmsLevel: native.computeRmsLevel,
  RingBuffer,
  RoomManager,
};
