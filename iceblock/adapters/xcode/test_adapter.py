"""Self-contained contract checks for Iceblock's Xcode adapter. Does not launch Xcode."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prepare
import native

URL = "test://com.apple.xcode/Example/CostTests/CostTests/testTwo"
UDID = "-".join(["A" * 8, "B" * 4, "C" * 4, "0" * 4, "1" * 12])


def sample(failure=False):
    result = "Failed" if failure else "Passed"
    device = dict(platform="macOS", deviceId="machine")
    plan = dict(configurationId="1", configurationName="Test Scheme Action")
    numbers = dict(
        passedTests=int(not failure), failedTests=int(failure), expectedFailures=0, skippedTests=0
    )
    config = dict(device=copy.deepcopy(device), testPlanConfiguration=copy.deepcopy(plan), **numbers)
    summary = dict(
        title="Test - Example",
        totalTestCount=1,
        result=result,
        startTime=110,
        finishTime=120,
        devicesAndConfigurations=[config],
        runtimeWarnings=[],
        testFailures=[dict(testIdentifierURL=URL)] if failure else [],
        **numbers,
    )
    case = dict(nodeType="Test Case", result=result, nodeIdentifierURL=URL)
    if failure:
        case["children"] = [dict(nodeType="Failure Message", name="Expected 7")]
    bundle = dict(nodeType="Unit test bundle", result=result, children=[case])
    tree = dict(
        devices=[device],
        testPlanConfigurations=[plan],
        testNodes=[dict(nodeType="Test Plan", result=result, children=[bundle])],
    )
    return summary, tree


class Evidence(unittest.TestCase):
    def evaluate(self, data, status=0, dest=native.MAC, expected=None):
        return native.interpret(
            *data, "Example", dest, [URL] if expected is None else expected, 100, 125, status
        )

    def test_accepts_exact_match(self):
        self.assertEqual(self.evaluate(sample()), dict(passed=1, failed=0, skipped=0))

    def test_consistent_failure_is_observable(self):
        self.assertEqual(self.evaluate(sample(True), 65), dict(passed=0, failed=1, skipped=0))

    def test_exit_disagreement(self):
        for data, exit in [(sample(), 65), (sample(), -9), (sample(True), 0), (sample(), False)]:
            with self.assertRaises(native.Gap):
                self.evaluate(data, exit)

    def test_bad_summary(self):
        for key, value in [
            ("passedTests", True),
            ("passedTests", 1.0),
            ("passedTests", -1),
            ("passedTests", "1"),
            ("expectedFailures", 1),
            ("failedTests", 1),
            ("skippedTests", 1),
            ("totalTestCount", 0),
            ("totalTestCount", True),
            ("totalTestCount", 2),
            ("result", "Cancelled"),
            ("title", "Test - Other"),
            ("runtimeWarnings", ["runtime warning"]),
            ("testFailures", [{"testIdentifierURL": URL}]),
            ("startTime", 1),
            ("startTime", 121),
            ("finishTime", 128),
            ("finishTime", float("inf")),
            ("devicesAndConfigurations", []),
        ]:
            with self.subTest(key=key, value=value):
                data = sample()
                data[0][key] = value
                with self.assertRaises(native.Gap):
                    self.evaluate(data)

    def test_exact_cases_only(self):
        for expected in [[], [URL + "Other"], [URL, URL], [URL, URL + "Extra"]]:
            with self.assertRaises(native.Gap):
                self.evaluate(sample(), expected=expected)

    def test_no_ambiguous_trees(self):
        for name in ["devices", "testPlanConfigurations", "testNodes"]:
            data = sample()
            data[1][name] *= 2
            with self.assertRaises(native.Gap):
                self.evaluate(data)
        for name, val in [
            ("result", "Skipped"),
            ("result", "Failed"),
            ("nodeType", "Test Case Run"),
            ("nodeIdentifierURL", URL + "Other"),
            ("children", [dict(nodeType="Failure Message")]),
        ]:
            data = sample()
            case = data[1]["testNodes"][0]["children"][0]["children"][0]
            case[name] = val
            with self.assertRaises(native.Gap):
                self.evaluate(data)

    def test_duplicate_leaf(self):
        data = sample()
        data[1]["testNodes"][0]["children"][0]["children"] *= 2
        with self.assertRaises(native.Gap):
            self.evaluate(data)

    def test_tree_disagrees_with_summary(self):
        data = sample()
        data[1]["devices"][0]["deviceId"] = "wrong"
        with self.assertRaises(native.Gap):
            self.evaluate(data)
        data = sample()
        data[0]["devicesAndConfigurations"][0]["passedTests"] = 3
        with self.assertRaises(native.Gap):
            self.evaluate(data)
        data = sample()
        data[1]["testPlanConfigurations"][0]["configurationId"] = "2"
        with self.assertRaises(native.Gap):
            self.evaluate(data)

    def test_simulator_uuid_matters(self):
        data = sample()
        for device in (data[0]["devicesAndConfigurations"][0]["device"], data[1]["devices"][0]):
            device.update(platform="iOS Simulator", deviceId=UDID)
        dest = "platform=iOS Simulator,id=" + UDID
        self.assertEqual(self.evaluate(data, dest=dest)["passed"], 1)
        for invalid in (native.MAC, dest.replace("A", "F"), "platform=iOS", "platform=iOS Simulator"):
            with self.assertRaises(native.Gap):
                self.evaluate(data, dest=invalid)

    def test_malformed_reports(self):
        for value in (b'{"x":1,"x":1}', b"[]{}", b'{"passed":NaN}', b'{"total":Infinity}', b""):
            with self.assertRaises(native.Gap):
                native.parse(value)
        for name in ("passedTests", "devicesAndConfigurations", "runtimeWarnings", "testFailures"):
            data = sample()
            del data[0][name]
            with self.assertRaises(native.ERRORS):
                self.evaluate(data)


class Applicability(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name).resolve()
        command = patch.object(
            native.subprocess, "run", side_effect=AssertionError("Unexpected process")
        )
        self.never = command.start()
        self.addCleanup(command.stop)
        self.data = json.loads((HERE / "estimate-plan.json").read_text())
        self.test = self.data["files"][-1]

    def put(self, name, contents):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
        return path

    def package(self):
        self.put(
            "Package.swift",
            "import PackageDescription\nlet p = Package(platforms: [.macOS(.v14)], "
            'targets: [.testTarget(name: "EstimateTests")])',
        )
        self.put(self.test, "import XCTest")
        self.put(self.data["files"][1], "func cost() {}")

    def preview(self, **changes):
        return prepare.draft(self.root, "shared-preview", dict(self.data, **changes), False)

    def test_other_software_is_not_a_candidate(self):
        for file in (
            "package.json",
            "main.py",
            "File.swift",
            ".xcode-version",
            "www/site.xcodeproj/readme",
        ):
            self.put(file, "irrelevant")
        self.assertEqual(prepare.probe(self.root, None)["action"], "skip")
        with self.assertRaises(native.ERRORS):
            self.preview()
        self.never.assert_not_called()

    def test_portable_package_not_inferred(self):
        for text in (
            "import PackageDescription\n.testTarget()",
            "import PackageDescription\n.macOS(.v14)",
            "import PackageDescription\n.testTarget()\n// .macOS(.v14)",
        ):
            self.put("Package.swift", text)
            self.assertFalse(prepare.probe(self.root, None)["candidates"])

    def test_probe_and_preview_do_not_run_or_write(self):
        self.package()
        files = set(self.root.rglob("*"))
        report = prepare.probe(self.root, None)
        self.assertFalse(report["ran"] or report["selected"])
        result = self.preview()
        self.assertFalse(result["approved"] or result["staged"] or result["ran"])
        self.assertEqual(result["spec"]["min_passed"], 3)
        self.assertEqual(files, set(self.root.rglob("*")))
        self.never.assert_not_called()

    def test_exact_feature_and_destination(self):
        self.package()
        for patch_data in [
            dict(feature="unrelated"),
            dict(destination="platform=iOS"),
            dict(destination="platform=iOS Simulator,id=" + UDID),
            dict(scheme="-list"),
            dict(scheme="wrong;echo 1"),
            dict(tests=[]),
            dict(tests=[URL, URL]),
            dict(tests=["testTwo"]),
            dict(files=self.data["files"][:2]),
        ]:
            with self.assertRaises(native.ERRORS):
                self.preview(**patch_data)

    def test_no_escapes_or_links(self):
        self.package()
        for name in [
            "../x",
            "-help",
            "/root",
            "a//b",
            "a/./b",
            ".git/config",
            "A/B:foo",
            "C\\D",
            "a/../b",
        ]:
            with self.assertRaises(native.Gap):
                native.relative(name)
        (self.root / "alias").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(native.Gap):
            prepare.probe(self.root, "alias/Package.swift")
        (self.root / "qa").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(native.Gap):
            self.preview()

    def test_draft_refuses_clobber_and_unlisted_matches(self):
        self.package()
        path = self.put("Tests/EstimateTests/OtherTests.swift", "import XCTest")
        with self.assertRaises(native.Gap):
            self.preview()
        path.unlink()
        old = self.put("qa/iceblock_xcode_shared-preview.py", "keep me")
        with self.assertRaises(native.Gap):
            self.preview()
        self.assertEqual(old.read_text(), "keep me")

    def test_no_xcode_for_missing_approval(self):
        self.package()
        with self.assertRaises(native.ERRORS):
            native.run(self.root, self.preview()["spec"]["args"])
        self.never.assert_not_called()

    def test_scheme_and_workspace_membership(self):
        files = [
            "Cost.xcodeproj/project.pbxproj",
            "Cost.xcodeproj/xcshareddata/xcschemes/Example.xcscheme",
            "Tests.swift",
            "App.xcworkspace/contents.xcworkspacedata",
        ]
        self.put(files[0], "PBXProject PBXNativeTarget com.apple.product-type.bundle.unit-test")
        scheme = (
            "<Scheme><TestAction><Testables><TestableReference>"
            '<BuildableReference ReferencedContainer="container:Cost.xcodeproj"/>'
            "</TestableReference></Testables></TestAction></Scheme>"
        )
        self.put(files[1], scheme)
        self.put(files[2], "import XCTest")
        self.put(files[3], '<Workspace><FileRef location="group:Cost.xcodeproj"/></Workspace>')

        def check(container="App.xcworkspace"):
            return native.plan_inputs(self.root, container, "Example", native.MAC, [URL], files)

        self.assertEqual(check(), "workspace")
        self.assertEqual(check("Cost.xcodeproj"), "project")
        for other in (
            "container:Other.xcodeproj",
            "absolute:/Cost.xcodeproj",
            "container:../Cost.xcodeproj",
        ):
            self.put(files[1], scheme.replace("container:Cost.xcodeproj", other))
            with self.assertRaises(native.Gap):
                check()
        self.put(files[1], scheme)
        self.put(files[3], '<Workspace><FileRef location="group:Other.xcodeproj"/></Workspace>')
        with self.assertRaises(native.Gap):
            check()

    def test_command_has_no_signing_or_automatic_update(self):
        for kind in ("package", "project", "workspace"):
            command = native.build_command(kind, "Foo", "Example", native.MAC, "derived", "bundle")
            self.assertEqual(command[:2], ["/usr/bin/xcodebuild", "test"])
            self.assertIn("-skipPackageUpdates", command)
            self.assertIn("-disableAutomaticPackageResolution", command)
            self.assertIn("CODE_SIGNING_ALLOWED=NO", command)
            self.assertNotIn("-allowProvisioningUpdates", command)
            self.assertEqual(command.count("Foo"), int(kind != "package"))


if __name__ == "__main__":
    unittest.main()
