// Native XCTest input, not WidgetTester/TestGesture or Flutter pointer synthesis.
import XCTest

final class Gesture2046Tests: XCTestCase {
    private struct State: Decodable {
        let content: String, ready: Bool, candidates: Int
        let offset: Double, maximum: Double, drawer: Bool, panel: Bool
        let drawerEver: Bool, panelEver: Bool, gesture: Int, endedGesture: Int
        let touch: Bool, startInside: Bool, lastDx: Double, windowSamples: Int
        let slop: Double, width: Double, height: Double
        let left: Double, top: Double, right: Double, bottom: Double
        let ios: Bool, dpr: Double
    }
    private enum Invalid: Error { case state, gesture }

    @MainActor private func read(_ app: XCUIApplication) -> State? {
        let element = app.descendants(matching: .any).matching(identifier: "dsh2046_probe").firstMatch
        guard element.exists else { return nil }
        let label = element.label
        guard label.hasPrefix("DSH2046 ") else { return nil }
        return try? JSONDecoder().decode(State.self, from: Data(label.dropFirst(8).utf8))
    }

    @MainActor private func awaitState(_ app: XCUIApplication, _ predicate: (State) -> Bool) throws -> State {
        let deadline = Date().addingTimeInterval(25)
        repeat {
            if let value = read(app), predicate(value) { return value }
            RunLoop.current.run(until: Date().addingTimeInterval(0.12))
        } while Date() < deadline
        XCTFail("DSH2046 INCONCLUSIVE: missing or non-matching native fixture state")
        throw Invalid.state
    }

    @MainActor private func launch(_ content: String) throws -> (XCUIApplication, State) {
        continueAfterFailure = false
        let app = XCUIApplication(bundleIdentifier: "io.github.ccch1mneyyy.dshgo")
        // No account, endpoint, model, or credentials supplied. The app is the
        // alternate test-only Dart entry, with all DSH data synthetic.
        app.launchEnvironment["DSH2046_CONTENT"] = content
        app.launch()
        let state = try awaitState(app) { $0.ready && $0.content == content }
        XCTAssertTrue(state.ios)
        XCTAssertGreaterThan(state.dpr, 1)
        XCTAssertEqual(Double(app.frame.width), state.width, accuracy: 2, "Native/Flutter coordinate width mismatch")
        XCTAssertEqual(Double(app.frame.height), state.height, accuracy: 2, "Native/Flutter coordinate height mismatch")
        XCTAssertLessThan(state.width, 600, "This must be the compact phone layout, not a tablet.")
        XCTAssertFalse(state.drawer)
        XCTAssertFalse(state.panel)
        return (app, state)
    }

    @MainActor private func drag(_ app: XCUIApplication, _ state: State, from: CGPoint, to: CGPoint) throws -> State {
        let start = app.coordinate(withNormalizedOffset: CGVector(dx: from.x / CGFloat(state.width), dy: from.y / CGFloat(state.height)))
        let end = app.coordinate(withNormalizedOffset: CGVector(dx: to.x / CGFloat(state.width), dy: to.y / CGFloat(state.height)))
        // Tiny movement packets are essential. Actual packet widths are
        // checked below, so a large/coalesced simulated drag cannot count as a reproduction.
        start.press(forDuration: 0.06, thenDragTo: end, withVelocity: XCUIGestureVelocity(rawValue: 100), thenHoldForDuration: 0.20)
        _ = try awaitState(app) { $0.endedGesture == state.gesture + 1 }
        RunLoop.current.run(until: Date().addingTimeInterval(0.65))
        let result = try awaitState(app) { $0.endedGesture == state.gesture + 1 }
        XCTAssertTrue(result.touch, "Actual iOS touch event required")
        return result
    }

    @MainActor private func proof(_ mode: String) throws {
        let (app, initial) = try launch(mode)
        defer { app.terminate() }
        XCTAssertEqual(initial.candidates, 1)
        XCTAssertGreaterThan(initial.maximum, 160)
        let y = (initial.top + initial.bottom) / 2
        let w = initial.right - initial.left
        let warm = try drag(app, initial,
            from: CGPoint(x: initial.left + w * 0.80, y: y),
            to: CGPoint(x: initial.left + w * 0.20, y: y))
        XCTAssertTrue(warm.startInside)
        XCTAssertGreaterThan(warm.offset - initial.offset, 60, "Warm-up must first scroll the real inner content")
        XCTAssertFalse(warm.drawerEver)
        XCTAssertFalse(warm.panelEver)
        XCTAssertFalse(warm.drawer)
        XCTAssertFalse(warm.panel)
        let before = warm.offset
        let x = warm.left + (warm.right - warm.left) * 0.25
        let reverse = try drag(app, warm,
            from: CGPoint(x: x, y: (warm.top + warm.bottom) / 2),
            to: CGPoint(x: x + (warm.right - warm.left) * 0.46, y: (warm.top + warm.bottom) / 2))
        XCTAssertTrue(reverse.startInside)
        XCTAssertGreaterThan(reverse.slop, 8)
        XCTAssertGreaterThan(reverse.windowSamples, 0, "DSH2046 INCONCLUSIVE: no native sample in [8, device slop]")
        XCTAssertGreaterThan(reverse.lastDx, 50)
        let moved = before - reverse.offset > 30
        let valid = moved && !reverse.drawerEver && !reverse.panelEver && !reverse.drawer && !reverse.panel
        let payload: [String: Any] = [
            "case": mode, "valid": valid, "moved": moved, "before": before, "after": reverse.offset,
            "drawerEver": reverse.drawerEver, "panelEver": reverse.panelEver,
            "drawer": reverse.drawer, "panel": reverse.panel,
            "windowSamples": reverse.windowSamples, "slop": reverse.slop, "touch": reverse.touch,
            "startInside": reverse.startInside, "native": true,
        ]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
        let attachment = XCTAttachment(data: data, uniformTypeIdentifier: "public.json")
        attachment.name = "DSH2046-result-\(mode).json"
        attachment.lifetime = .keepAlways
        add(attachment)
        print("DSH2046_RESULT " + String(decoding: data, as: UTF8.self))
        XCTAssertTrue(valid, "DSH2046 native right swipe moved=\(moved), drawerEver=\(reverse.drawerEver), panelEver=\(reverse.panelEver)")
    }

    @MainActor func testCodeNativeRightwardAfterSeparateLeftwardSwipe() throws { try proof("code") }
    @MainActor func testTableNativeRightwardAfterSeparateLeftwardSwipe() throws { try proof("table") }

    @MainActor func testOrdinaryEdgeOpensAndClosesAndVerticalDoesNotOpen() throws {
        let (app, initial) = try launch("plain")
        defer { app.terminate() }
        XCTAssertEqual(initial.candidates, 0)
        let vertical = try drag(app, initial,
            from: CGPoint(x: initial.width * 0.50, y: initial.height * 0.60),
            to: CGPoint(x: initial.width * 0.50, y: initial.height * 0.40))
        XCTAssertFalse(vertical.drawerEver)
        XCTAssertFalse(vertical.panelEver)
        let open = try drag(app, vertical,
            from: CGPoint(x: initial.width * 0.03, y: initial.height * 0.50),
            to: CGPoint(x: initial.width * 0.87, y: initial.height * 0.50))
        XCTAssertTrue(open.drawer)
        XCTAssertFalse(open.panel)
        let closed = try drag(app, open,
            from: CGPoint(x: initial.width * 0.79, y: initial.height * 0.50),
            to: CGPoint(x: initial.width * 0.10, y: initial.height * 0.50))
        XCTAssertFalse(closed.drawer)
        XCTAssertFalse(closed.panel)
        print("DSH2046_CONTROL native vertical / drawer-open / drawer-close passed")
    }
}
