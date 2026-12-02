import XCTest
@testable import RTgCalls

final class RTgCallsTests: XCTestCase {
    func testRTgCoreSwiftBinding() throws {
        XCTAssertEqual(RingBuffer.version(), "0.1.0")
        XCTAssertEqual(RingBuffer.abiVersion(), 1)

        XCTAssertThrowsError(try RingBuffer(capacity: 0))

        let rb = try RingBuffer(capacity: 32)
        let msg = Array("hello-swift".utf8)
        XCTAssertEqual(rb.write(msg), msg.count)
        XCTAssertEqual(rb.size, msg.count)
        XCTAssertEqual(rb.read(maxLen: msg.count), msg)

        let scaled = RingBuffer.scalePcm16Volume([1000, -1000], volumePercent: 50)
        XCTAssertEqual(scaled, [500, -500])
        XCTAssertGreaterThan(RingBuffer.computeRmsLevel([1000, -1000]), 0.0)
    }
}
