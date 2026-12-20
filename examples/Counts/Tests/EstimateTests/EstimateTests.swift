import XCTest
import Estimate

final class EstimateTests: XCTestCase {
    func testSinglePrompt() {
        XCTAssertEqual(cost(for: 1), 4)
    }

    func testSharedPreview() {
        XCTAssertEqual(cost(for: 2), 7)
    }

    func testUpperBoundary() {
        XCTAssertEqual(cost(for: 20), 61)
    }
}
