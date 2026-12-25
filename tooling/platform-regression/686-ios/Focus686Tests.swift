// Native XCTest touches and real UIKit software keyboard. The Flutter app
// probe is observational, except for its explicit real TextInput.hide button.
import XCTest

final class Focus686Tests: XCTestCase {
    private struct State: Codable {
        let runId: Int64, serial: Int, mode: String, ready: Bool
        let focus: Bool, inset: Double, draft: String, touches: Int, hides: Int
        let pushed: Int, popped: Int, route: String, viewers: [String]
        let returnedFocusEver: Bool, returnedInsetMax: Double, ios: Bool
        let locale: String, backLabel: String, closeLabel: String
        let width: Double, height: Double
    }
    private enum Invalid: Error { case state, control }
    private let draft = "synthetic retained draft"

    @MainActor private func read(_ app: XCUIApplication) -> State? {
        let e = app.descendants(matching: .any).matching(identifier: "dsh686_probe").firstMatch
        guard e.exists, e.label.hasPrefix("DSH686 ") else { return nil }
        return try? JSONDecoder().decode(State.self, from: Data(e.label.dropFirst(7).utf8))
    }

    @MainActor private func wait(_ app: XCUIApplication, _ predicate: (State) -> Bool) throws -> State {
        let deadline = Date().addingTimeInterval(25)
        repeat {
            if let value = read(app), predicate(value) { return value }
            RunLoop.current.run(until: Date().addingTimeInterval(0.12))
        } while Date() < deadline
        XCTFail("DSH686 INCONCLUSIVE: missing/native state prerequisite not met")
        throw Invalid.state
    }

    @MainActor private func keyboard(_ app: XCUIApplication) -> Bool {
        let k = app.keyboards.firstMatch
        return k.exists && k.frame.height > 100
    }

    @MainActor private func tap(_ app: XCUIApplication, id: String) throws {
        let e = app.descendants(matching: .any).matching(identifier: id).firstMatch
        guard e.waitForExistence(timeout: 8), e.isHittable else {
            XCTFail("DSH686 INCONCLUSIVE: fixture control not hittable")
            throw Invalid.control
        }
        e.tap()
    }

    @MainActor private func editor(_ app: XCUIApplication) throws -> XCUIElement {
        let views = app.textViews.allElementsBoundByIndex.filter { $0.exists && $0.isHittable }
        let fields = app.textFields.allElementsBoundByIndex.filter { $0.exists && $0.isHittable }
        let candidates = views + fields
        guard candidates.count == 1 else {
            XCTFail("DSH686 INCONCLUSIVE: expected exactly one composer editor")
            throw Invalid.control
        }
        return candidates[0]
    }

    @MainActor private func proof(_ mode: String, _ viewer: String, _ close: String) throws {
        continueAfterFailure = false
        let app = XCUIApplication(bundleIdentifier: "io.github.ccch1mneyyy.dshgo")
        app.launchEnvironment["DSH686_CASE"] = mode
        app.launch()
        defer { app.terminate() }
        let initial = try wait(app) { $0.ready && $0.mode == mode && $0.pushed == 0 && !$0.focus && $0.inset <= 2 && !self.keyboard(app) }
        XCTAssertTrue(initial.ios)
        XCTAssertEqual(initial.locale, "en")
        XCTAssertEqual(initial.backLabel, "Back")
        XCTAssertEqual(initial.closeLabel, "Close")
        XCTAssertLessThan(initial.width, 600)
        XCTAssertEqual(Double(app.frame.width), initial.width, accuracy: 2)
        XCTAssertEqual(initial.draft, "")
        let initialKeyboard = keyboard(app)
        XCTAssertFalse(initialKeyboard)
        let editor = try editor(app)
        editor.tap()
        _ = try wait(app) { $0.focus && $0.inset > 100 && self.keyboard(app) }
        XCTAssertTrue(keyboard(app), "Actual UIKit software keyboard required")
        editor.typeText(draft)
        let pre = try wait(app) { $0.focus && $0.inset > 100 && $0.draft == self.draft && self.keyboard(app) }
        let beforeKeyboard = keyboard(app)
        XCTAssertTrue(beforeKeyboard)
        XCTAssertGreaterThan(pre.touches, initial.touches)

        try tap(app, id: "dsh686_hide")
        let hidden = try wait(app) { $0.hides == 1 && $0.focus && $0.inset <= 2 && !self.keyboard(app) }
        let hiddenKeyboard = keyboard(app)
        XCTAssertFalse(hiddenKeyboard, "Actual keyboard must be hidden while the app still owns editor focus")
        XCTAssertGreaterThan(hidden.touches, pre.touches)
        XCTAssertEqual(hidden.draft, draft)

        try tap(app, id: "dsh686_open")
        let shown = try wait(app) { $0.pushed == 1 && $0.popped == 0 && !$0.focus && $0.inset <= 2 && $0.viewers.contains(viewer) && !self.keyboard(app) }
        let duringKeyboard = keyboard(app)
        XCTAssertFalse(duringKeyboard)
        XCTAssertGreaterThan(shown.touches, hidden.touches)
        XCTAssertEqual(shown.draft, draft)

        // Native tap of the viewer's real Back/Close button. Do not fake a pop
        // from inside Flutter and do not tap the editor while checking return.
        let back = app.buttons.matching(NSPredicate(format: "label == %@", close)).firstMatch
        guard back.waitForExistence(timeout: 8), back.isHittable else {
            XCTFail("DSH686 INCONCLUSIVE: actual viewer close button missing")
            throw Invalid.control
        }
        back.tap()
        _ = try wait(app) { $0.popped == 1 && $0.viewers.isEmpty }
        RunLoop.current.run(until: Date().addingTimeInterval(1.8))
        let returned = try wait(app) { $0.popped == 1 && $0.viewers.isEmpty }
        let returnedKeyboard = keyboard(app)
        XCTAssertGreaterThan(returned.touches, shown.touches)
        XCTAssertEqual(returned.draft, draft)
        let valid = !returned.focus && returned.inset <= 2 && !returnedKeyboard &&
            !returned.returnedFocusEver && returned.returnedInsetMax <= 2
        let red = returned.focus && returned.inset > 100 && returnedKeyboard &&
            returned.returnedFocusEver && returned.returnedInsetMax > 100

        // Explicit native tap must open the actual editor again. This rules
        // out a blanket keyboard suppression or disabled editor as a fix.
        try self.editor(app).tap()
        let retap = try wait(app) { $0.focus && $0.inset > 100 && $0.draft == self.draft && $0.touches > returned.touches && self.keyboard(app) }
        let retapKeyboard = keyboard(app)
        XCTAssertTrue(retapKeyboard)

        let states: [String: State] = ["initial": initial, "pre": pre, "hidden": hidden, "shown": shown, "returned": returned, "retap": retap]
        let stateData = try JSONEncoder().encode(states)
        let payload: [String: Any] = [
            "case": mode, "native": true, "valid": valid, "red": red, "viewer": viewer,
            "close": close, "states": try JSONSerialization.jsonObject(with: stateData),
            "keyboard": ["initial": initialKeyboard, "before": beforeKeyboard, "hidden": hiddenKeyboard, "during": duringKeyboard,
                         "returned": returnedKeyboard, "retap": retapKeyboard],
        ]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
        let attachment = XCTAttachment(data: data, uniformTypeIdentifier: "public.json")
        attachment.name = "DSH686-result-\(mode).json"
        attachment.lifetime = .keepAlways
        add(attachment)
        print("DSH686_RESULT " + String(decoding: data, as: UTF8.self))
        XCTAssertTrue(valid, "DSH686 native restored focused keyboard after preview (specificRed=\(red))")
    }

    @MainActor func testPluginPicture() throws { try proof("plugin", "MediaViewerPage", "Back") }
    @MainActor func testGeneratedImage() throws { try proof("generated", "MediaViewerPage", "Back") }
    @MainActor func testMarkdownToolImage() throws { try proof("markdown", "ImageViewerPage", "Back") }
    @MainActor func testArtifactImage() throws { try proof("artifact", "ArtifactPreviewPage", "Back") }
    @MainActor func testLegacySingle() throws { try proof("single", "ImageViewerPage", "Back") }
    @MainActor func testLegacyGallery() throws { try proof("gallery", "ImageViewerPage", "Back") }
    @MainActor func testOriginalAttachmentControl() throws { try proof("attachment", "ImagePager", "Close") }
}
