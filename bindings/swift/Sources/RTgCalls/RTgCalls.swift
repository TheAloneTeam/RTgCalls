import CRTgCore
import Foundation

public enum RTgCoreError: Error {
    case invalidCapacity
    case allocationFailed
}

public final class RingBuffer {
    private var handle: OpaquePointer?

    public static func version() -> String {
        String(cString: rtgcore_version())
    }

    public static func abiVersion() -> UInt32 {
        rtgcore_abi_version()
    }

    public init(capacity: Int) throws {
        guard capacity > 0 else {
            throw RTgCoreError.invalidCapacity
        }
        guard let h = rtgcore_ring_buffer_create(capacity) else {
            throw RTgCoreError.allocationFailed
        }
        self.handle = h
    }

    deinit {
        if let h = handle {
            rtgcore_ring_buffer_destroy(h)
            handle = nil
        }
    }

    public func write(_ data: [UInt8]) -> Int {
        guard let h = handle, !data.isEmpty else { return 0 }
        return data.withUnsafeBufferPointer { buf in
            rtgcore_ring_buffer_write(h, buf.baseAddress, buf.count)
        }
    }

    public func read(maxLen: Int) -> [UInt8] {
        guard let h = handle, maxLen > 0 else { return [] }
        var out = [UInt8](repeating: 0, count: maxLen)
        let n = out.withUnsafeMutableBufferPointer { buf in
            rtgcore_ring_buffer_read(h, buf.baseAddress, maxLen)
        }
        return Array(out.prefix(n))
    }

    public var size: Int {
        guard let h = handle else { return 0 }
        return rtgcore_ring_buffer_size(h)
    }

    public static func scalePcm16Volume(_ input: [Int16], volumePercent: Int32) -> [Int16] {
        guard !input.isEmpty else { return [] }
        var out = [Int16](repeating: 0, count: input.count)
        input.withUnsafeBufferPointer { inBuf in
            out.withUnsafeMutableBufferPointer { outBuf in
                rtgcore_scale_pcm16_volume(inBuf.baseAddress, outBuf.baseAddress, input.count, volumePercent)
            }
        }
        return out
    }

    public static func computeRmsLevel(_ input: [Int16]) -> Double {
        guard !input.isEmpty else { return 0.0 }
        return input.withUnsafeBufferPointer { buf in
            rtgcore_compute_rms_level(buf.baseAddress, input.count)
        }
    }
}
