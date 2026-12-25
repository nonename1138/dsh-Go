// Native XCTest input, not WidgetTester, fake viewInsets, or injected text.
// The software keyboard must exist in UIKit AND change FlutterView insets.
import XCTest

final class Composer3653Tests: XCTestCase {
    private struct State: Codable {
        let ready: Bool, runId: Int64, mode: String
        let ios: Bool, width: Double, height: Double, dpr: Double
        let fieldLeft: Double, fieldTop: Double, fieldRight: Double, fieldBottom: Double, fieldWidth: Double
        let composerHeight: Double, plusTop: Double, plusBottom: Double
        let hasFocus: Bool, draft: String, keyboardInset: Double
        let footer: Bool, modelWidgets: Int
        let taps: Int, endedTaps: Int, insideField: Bool, touch: Bool, releaseCount: Int, sentCount: Int
    }
    private struct Evidence: Codable {
        let mode: String, native: Bool, softwareKey: String
        let keyboardObserved: Bool, keyboardGone: Bool, keyWasHittable: Bool
        let resting: State, typed: State, closed: State
        let widened: Bool, twoRows: Bool, valid: Bool
    }
    private enum Invalid: Error { case state }

    @MainActor private func read(_ app: XCUIApplication) -> State? {
        let element = app.descendants(matching: .any).matching(identifier: "dsh3653_probe").firstMatch
        guard element.exists, element.label.hasPrefix("DSH3653 ") else { return nil }
        return try? JSONDecoder().decode(State.self, from: Data(element.label.dropFirst(8).utf8))
    }

    @MainActor private func awaitState(_ app: XCUIApplication, _ predicate: (State) -> Bool) throws -> State {
        let deadline = Date().addingTimeInterval(30)
        repeat {
            if let state = read(app), predicate(state) { return state }
            RunLoop.current.run(until: Date().addingTimeInterval(0.15))
        } while Date() < deadline
        XCTFail("DSH3653 INCONCLUSIVE: native keyboard/fixture did not reach required state")
        throw Invalid.state
    }

    @MainActor private func proof(_ mode: String) throws {
        continueAfterFailure = false
        let app = XCUIApplication(bundleIdentifier: "io.github.ccch1mneyyy.dshgo")
        app.launchArguments += ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launchEnvironment["DSH3653_MODE"] = mode
        app.launch()
        defer { app.terminate() }
        let keyboard = app.keyboards.firstMatch
        let initial = try awaitState(app) { $0.mode == mode && $0.ready && !$0.hasFocus && $0.keyboardInset < 1 }
        XCTAssertTrue(initial.ios)
        XCTAssertGreaterThan(initial.dpr, 1)
        XCTAssertLessThan(initial.width, 600)
        XCTAssertGreaterThan(initial.height, 650)
        XCTAssertEqual(Double(app.frame.width), initial.width, accuracy: 2)
        XCTAssertEqual(Double(app.frame.height), initial.height, accuracy: 2)
        XCTAssertFalse(keyboard.exists)
        XCTAssertEqual(initial.draft, "")
        XCTAssertEqual(initial.sentCount, 0)
        XCTAssertEqual(initial.footer, mode == "parent")
        XCTAssertFalse(initial.fieldBottom <= initial.plusTop + 2, "Initial rows must be collapsed")
        let x = (initial.fieldLeft + initial.fieldRight) / (2 * initial.width)
        let y = (initial.fieldTop + initial.fieldBottom) / (2 * initial.height)
        app.coordinate(withNormalizedOffset: CGVector(dx: CGFloat(x), dy: CGFloat(y))).tap()
        XCTAssertTrue(keyboard.waitForExistence(timeout: 15), "Actual iOS software keyboard required; hardware keyboard mode is inconclusive")
        let focused = try awaitState(app) { $0.hasFocus && $0.keyboardInset > 80 && $0.endedTaps > initial.endedTaps }
        XCTAssertTrue(focused.touch && focused.insideField, "Real native touch inside actual TextField required")
        // Tap a visible UIKit key (case can depend on keyboard auto-capitalization).
        // No app.typeText or controller assignment is used.
        let key = keyboard.keys.matching(NSPredicate(format: "label ==[c] %@", "a")).firstMatch
        XCTAssertTrue(key.waitForExistence(timeout: 10) && key.isHittable, "Actual alphabetic soft-key is required")
        let keyLabel = key.label
        let keyWasHittable = key.isHittable
        key.tap()
        _ = try awaitState(app) { $0.draft.lowercased() == "a" && $0.hasFocus && $0.keyboardInset > 80 }
        RunLoop.current.run(until: Date().addingTimeInterval(0.9))
        let typed = try awaitState(app) { $0.draft.lowercased() == "a" && $0.hasFocus && $0.keyboardInset > 80 }
        XCTAssertEqual(typed.runId, initial.runId)
        XCTAssertTrue(keyboard.exists)
        XCTAssertEqual(typed.sentCount, 0)
        XCTAssertEqual(typed.footer, mode == "parent")
        if mode == "child" {
            XCTAssertEqual(typed.modelWidgets, 0, "Child must not gain model picker")
        } else {
            XCTAssertGreaterThan(typed.modelWidgets, 0, "Ordinary parent retains model picker")
        }
        let widened = typed.fieldWidth - initial.fieldWidth > 20
        let twoRows = typed.fieldBottom <= typed.plusTop + 2

        // This explicit test-only control relinquishes editor focus through the
        // actual app input path; it is not a claim about a production hide gesture.
        let release = app.descendants(matching: .any).matching(identifier: "dsh3653_release").firstMatch
        XCTAssertTrue(release.waitForExistence(timeout: 10) && release.isHittable)
        release.tap()
        _ = try awaitState(app) { $0.releaseCount == initial.releaseCount + 1 && !$0.hasFocus && $0.keyboardInset < 1 }
        let deadline = Date().addingTimeInterval(15)
        while keyboard.exists && Date() < deadline {
            RunLoop.current.run(until: Date().addingTimeInterval(0.15))
        }
        XCTAssertFalse(keyboard.exists, "Real UIKit keyboard did not dismiss")
        RunLoop.current.run(until: Date().addingTimeInterval(0.9))
        let closed = try awaitState(app) { $0.releaseCount == initial.releaseCount + 1 && !$0.hasFocus && $0.keyboardInset < 1 }
        XCTAssertEqual(closed.runId, initial.runId)
        XCTAssertEqual(closed.draft, typed.draft)
        XCTAssertEqual(closed.sentCount, 0)
        XCTAssertEqual(closed.fieldWidth, initial.fieldWidth, accuracy: 3, "Short draft collapses after focus is relinquished")
        XCTAssertFalse(closed.fieldBottom <= closed.plusTop + 2)
        let valid = widened && twoRows && typed.composerHeight > initial.composerHeight + 15
        let evidence = Evidence(mode: mode, native: true, softwareKey: keyLabel,
            keyboardObserved: true, keyboardGone: true, keyWasHittable: keyWasHittable,
            resting: initial, typed: typed, closed: closed,
            widened: widened, twoRows: twoRows, valid: valid)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        let encoded = try encoder.encode(evidence)
        let attachment = XCTAttachment(data: encoded, uniformTypeIdentifier: "public.json")
        attachment.name = "DSH3653-result-\(mode).json"
        attachment.lifetime = .keepAlways
        add(attachment)
        print("DSH3653_RESULT " + String(decoding: encoded, as: UTF8.self))
        XCTAssertTrue(valid, "DSH3653 actual short draft focused on native keyboard: widened=\(widened), twoRows=\(twoRows)")
    }

    @MainActor func testChildNativeShortDraftOpens() throws { try proof("child") }
    @MainActor func testOrdinaryParentNativeShortDraftOpensAndCollapses() throws { try proof("parent") }
}
