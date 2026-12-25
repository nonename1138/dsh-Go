#!/usr/bin/env python3
"""Validate Xcode's generated manifest and real built artifacts, without editing it."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
import sys


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read_plist(path):
    with path.open("rb") as f:
        return plistlib.load(f)


def targets(data):
    version = data.get("__xctestrun_metadata__", {}).get("FormatVersion", 1)
    if version == 1:
        rows = [(k, v) for k, v in data.items() if not k.startswith("__")]
    elif version == 2:
        configs = [c for c in data["TestConfigurations"] if c.get("IsEnabled", True)]
        require(len(configs) == 1, "ambiguous enabled test configurations")
        rows = [(v.get("BlueprintName", v.get("ProductModuleName")), v)
                for v in configs[0]["TestTargets"] if v.get("IsEnabled", True)]
    else:
        raise ValueError("unsupported generated xctestrun FormatVersion")
    require(len(rows) == 1 and isinstance(rows[0][1], dict), "expected one enabled isolated native target")
    return version, rows[0]


def checked_path(value, testroot, products, host=None):
    require(isinstance(value, str) and value, "missing generated product path")
    value = value.replace("__TESTROOT__", str(testroot))
    if host is not None:
        value = value.replace("__TESTHOST__", str(host))
    require("__" not in value, "unknown xctestrun path placeholder")
    path = Path(value)
    if not path.is_absolute():
        path = testroot / path
    path = path.resolve()
    require(path.is_relative_to(products) and path.exists(), "product outside/missing in exact derived data")
    return path


def executable(bundle):
    info = read_plist(bundle / "Info.plist")
    name = info.get("CFBundleExecutable")
    require(isinstance(name, str) and name and "/" not in name, "invalid product executable name")
    binary = (bundle / name).resolve()
    require(binary.is_relative_to(bundle) and binary.is_file(), "missing/outside product executable")
    return info, binary


def inspect(products, target, app_identifier, arch, archs):
    products = products.resolve()
    manifests = sorted(products.rglob("*.xctestrun"))
    require(len(manifests) == 1, "expected exactly one generated xctestrun manifest")
    manifest = manifests[0].resolve()
    require(manifest.is_relative_to(products), "manifest symlink escaped products")
    version, (name, data) = targets(read_plist(manifest))
    require(name == target or data.get("BlueprintName") == target, "unexpected test target")
    require(data.get("UseDestinationArtifacts", False) is False, "manifest requests preinstalled destination artifacts")
    if "ProductModuleName" in data:
        require(data["ProductModuleName"] == target, "wrong test module")
    if "IsUITestBundle" in data:
        require(data["IsUITestBundle"] is True, "not native UI test")
    host = checked_path(data["TestHostPath"], manifest.parent, products)
    app = checked_path(data["UITargetAppPath"], manifest.parent, products)
    bundle = checked_path(data["TestBundlePath"], manifest.parent, products, host)
    require(host.name == target + "-Runner.app", "unexpected generated UI test runner")
    require(app.name == "Runner.app" and host != app, "wrong app under test")
    require(bundle.name == target + ".xctest" and bundle.is_relative_to(host), "wrong generated XCTest bundle")
    app_info, app_binary = executable(app)
    test_info, test_binary = executable(bundle)
    host_info, host_binary = executable(host)
    require(app_info.get("CFBundleIdentifier") == app_identifier, "wrong actual app identifier")
    require(test_info.get("CFBundleExecutable") == target, "wrong actual UI test executable")
    require(test_info.get("CFBundleIdentifier") == app_identifier+"."+target, "wrong test bundle ID")
    require(archs(app_binary) == [arch], "actual app CPU architecture mismatch")
    require(archs(test_binary) == [arch], "actual UI test CPU architecture mismatch")
    host_archs = archs(host_binary)
    require(arch in host_archs, "actual test runner cannot run on selected architecture")
    return manifest, {
        "manifestFormat": version, "manifestRelative": str(manifest.relative_to(products)),
        "manifestSHA256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "target": target, "appIdentifier": app_identifier, "appArch": arch, "testBundleArch": arch,
        "usesDestinationArtifacts": False,
        "hostArchs": host_archs, "appRelative": str(app.relative_to(products)),
        "testRelative": str(bundle.relative_to(products)), "hostRelative": str(host.relative_to(products)),
    }


def actual_archs(binary):
    return subprocess.check_output(["xcrun", "lipo", "-archs", str(binary)], text=True, timeout=20).strip().split()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("products", type=Path)
    p.add_argument("target")
    p.add_argument("app_identifier")
    p.add_argument("arch")
    p.add_argument("receipt", type=Path)
    a = p.parse_args()
    try:
        manifest, record = inspect(a.products, a.target, a.app_identifier, a.arch, actual_archs)
        a.receipt.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        # Only the absolute path to the existing Xcode-generated file is printed.
        print(manifest)
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as e:
        raise SystemExit("INCONCLUSIVE: " + str(e)) from e


if __name__ == "__main__":
    main()
