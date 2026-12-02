import { EventEmitter } from "node:events";

export function version(): string;
export function abiVersion(): number;
export function scalePcm16Volume(pcm16: Buffer, volumePercent: number): Buffer;
export function computeRmsLevel(pcm16: Buffer): number;

export class RingBuffer {
  readonly capacity: number;
  constructor(capacity: number);
  write(buf: Buffer): number;
  read(maxLen: number): Buffer;
  get size(): number;
}

export interface CreateRoomOptions {
  ownerId?: string;
  roomId?: string | null;
  visibility?: "public" | "private";
  accessCode?: string | null;
  maxParticipants?: number;
}

export interface JoinRoomOptions {
  participantId?: string;
  accessCode?: string | null;
}

export interface RoomParticipant {
  participantId: string;
  role: string;
  connected: boolean;
}

export class RoomManager extends EventEmitter {
  createRoom(options?: CreateRoomOptions): unknown;
  joinRoom(roomId: string, options?: JoinRoomOptions): RoomParticipant;
  leaveRoom(roomId: string, participantId?: string): RoomParticipant;
  closeRoom(roomId: string, requesterId?: string): unknown;
}
