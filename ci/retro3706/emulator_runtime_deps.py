#!/usr/bin/env python3
"""Inspect exact official emulator host ELF dependencies; never boot or install."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import stat
import subprocess
import sys

MANIFEST = pathlib.Path(__file__).with_name("emulator-37.3.10-runtime.json")
# Ubuntu 24.04 amd64 package names for measured external DT_NEEDED entries
# and common X11 transitive entries. No packages are requested unless the
# actual verified loader trace on the runner says that SONAME is missing.
PACKAGES = {
    "libpulse.so.0": "libpulse0",
    "libX11.so.6": "libx11-6",
    "libXext.so.6": "libxext6",
    "libXi.so.6": "libxi6",
    "libxcb.so.1": "libxcb1",
    "libXau.so.6": "libxau6",
    "libXdmcp.so.6": "libxdmcp6",
    "libbsd.so.0": "libbsd0",
    "libmd.so.0": "libmd0",
    "libdbus-1.so.3": "libdbus-1-3",
    "libdrm.so.2": "libdrm2",
    "libexpat.so.1": "libexpat1",
    "libnspr4.so": "libnspr4",
    "libplc4.so": "libnspr4",
    "libplds4.so": "libnspr4",
    "libnss3.so": "libnss3",
    "libnssutil3.so": "libnss3",
    "libsmime3.so": "libnss3",
    "libpng16.so.16": "libpng16-16t64",
    "libuuid.so.1": "libuuid1",
    "libxkbfile.so.1": "libxkbfile1",
    "libz.so.1": "zlib1g",
}
# Missing glibc/loader/compiler runtime or an ABI version mismatch indicates
# a broken host; never replace the system loader or guess packages.

MISSING = re.compile(r"^\s*([A-Za-z0-9_.+-]+)\s+=>\s+not found\s*$")
RESOLVED = re.compile(r"^\s*(?:\S+\s+=>\s+)?(/[^\n]+?)\s+\(0x[0-9a-fA-F]+\)\s*$")

class Blocked(RuntimeError):
    pass

def inside(root, rel):
    sub = pathlib.PurePosixPath(rel)
    if sub.is_absolute() or ".." in sub.parts:
        raise Blocked("invalid relative manifest path")
    path = root / sub
    actual = path.resolve(strict=True)
    if not actual.is_relative_to(root):
        raise Blocked(f"SDK file escaped verified root: {rel}")
    return path, actual

def verify_manifest(root, manifest):
    root = root.resolve(strict=True)
    _, props = inside(root, "source.properties")
    metadata = dict(line.split("=",1) for line in props.read_text().splitlines() if "=" in line)
    if metadata.get("Pkg.Revision") != manifest["sdk_revision"] or metadata.get("Pkg.BuildId") != manifest["build_id"]:
        raise Blocked("SDK emulator revision/build differs from verified official archive")
    files = manifest["files"]
    verified = set()
    for rel, receipt in files.items():
        path, actual = inside(root, rel)
        # Official ZIP contains ordinary files (no setuid or setgid tools).
        bits = actual.stat().st_mode
        if not stat.S_ISREG(bits) or bits & (stat.S_ISUID | stat.S_ISGID):
            raise Blocked(f"unexpected SDK file type/mode: {rel}")
        if actual.stat().st_size != receipt["size"]:
            raise Blocked(f"SDK file size mismatch: {rel}")
        with actual.open("rb") as fd:
            digest = hashlib.file_digest(fd, "sha256").hexdigest()
        if digest != receipt["sha256"]:
            raise Blocked(f"SDK file hash mismatch: {rel}")
        verified.add(actual)
    dirs = []
    for rel in manifest["diagnostic_library_dirs"]:
        path, actual = inside(root, rel)
        if not actual.is_dir():
            raise Blocked(f"SDK diagnostic library directory absent: {rel}")
        # No unverified loader candidates in the selected search directories.
        for child in actual.iterdir():
            if child.is_file():
                _, target = inside(root, str(child.relative_to(root)))
                with target.open("rb") as fd:
                    elf = fd.read(4) == b"\x7fELF"
                if elf and target not in verified:
                    raise Blocked(f"unverified SDK loader candidate: {child.relative_to(root)}")
        dirs.append(str(actual))
    roots = []
    for rel in manifest["trace_roots"]:
        _, actual = inside(root, rel)
        if rel not in files or actual not in verified:
            raise Blocked(f"unverified SDK trace root: {rel}")
        with actual.open("rb") as fd:
            if fd.read(4) != b"\x7fELF":
                raise Blocked(f"non-ELF trace root: {rel}")
        roots.append((rel, actual))
    return root, verified, dirs, roots

def parse_trace(output, returncode):
    missing, paths, errors = set(), set(), []
    for line in output.splitlines():
        if "not found" in line:
            match = MISSING.fullmatch(line)
            if match:
                missing.add(match.group(1))
            else:
                errors.append(line.strip())
        elif ("error while loading shared libraries" in line or "wrong ELF class" in line
              or "not a dynamic executable" in line or "statically linked" in line):
            errors.append(line.strip())
        match = RESOLVED.fullmatch(line)
        if match:
            paths.add(match.group(1))
    if returncode:
        errors.append(f"ldd returned {returncode}")
    if not missing and not paths:
        errors.append("no native loader dependency resolution")
    return sorted(missing), sorted(paths), errors

def package_plan(missing):
    unknown = sorted(set(missing)-PACKAGES.keys())
    if unknown:
        raise Blocked("unknown or core host SONAME; no package guessed: "+", ".join(unknown))
    return sorted({PACKAGES[x] for x in missing})

def approved_candidate(policy):
    """Return the exact candidate version only from the selected signed Noble indexes."""
    match=re.search(r"(?m)^\s*Candidate:\s+(\S+)\s*$",policy)
    if not match or not re.fullmatch(r"[A-Za-z0-9.+:~_-]+",match.group(1)):
        raise Blocked("no valid official Ubuntu package candidate")
    candidate=match.group(1)
    selected=False
    origins=[]
    version_row=re.compile(r"^\s*(?:\*\*\*\s+)?(\S+)\s+(-?\d+)\s*$")
    repository_row=re.compile(r"^\s*\d+\s+(.+?)\s*$")
    official=re.compile(r"https://(?:archive|security)\.ubuntu\.com/ubuntu\s+noble(?:-updates|-security)?/(?:main|universe)\s+amd64\s+Packages")
    for line in policy.splitlines():
        row=version_row.fullmatch(line)
        if row:
            selected=row.group(1)==candidate
            continue
        if selected:
            repo=repository_row.fullmatch(line)
            if repo:
                origins.append(repo.group(1))
    if not origins or any(not official.fullmatch(origin) for origin in origins):
        raise Blocked("candidate not exclusively from approved Ubuntu Noble repository")
    return candidate

def trace_dependencies(root, manifest):
    root, verified, dirs, roots = verify_manifest(root, manifest)
    report = {"revision":manifest["sdk_revision"],"build_id":manifest["build_id"],
              "archive_sha256":manifest["archive_sha256"],"verified_files":len(verified),"traces":[]}
    missing, failures = set(), []
    # Stock launcher supplies its bundled library search paths for re-exec.
    # This narrowly scoped environment is **only** for the glibc loader trace,
    # never exported to the actual emulator, adb, app, or build environment.
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C","LD_LIBRARY_PATH":":".join(dirs)}
    for rel, path in roots:
        try:
            p=subprocess.run(["/usr/bin/ldd",str(path)],env=env,text=True,
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
        except subprocess.SubprocessError as exc:
            raise Blocked(f"loader trace failed: {rel}: {type(exc).__name__}") from exc
        absent, paths, errors=parse_trace(p.stdout,p.returncode)
        for item in paths:
            real=pathlib.Path(item).resolve(strict=True)
            if real.is_relative_to(root):
                if real not in verified:
                    errors.append("unverified bundled loader result: "+item)
            elif not any(real.is_relative_to(pathlib.Path(prefix)) for prefix in ("/usr/lib","/usr/lib64","/lib","/lib64")):
                errors.append("unexpected non-system loader result: "+item)
        report["traces"].append({"binary":rel,"exit_code":p.returncode,"missing":absent,
                                  "errors":errors,"loader_output":p.stdout})
        missing.update(absent)
        failures.extend(f"{rel}: {err}" for err in errors)
    report["missing_sonames"]=sorted(missing)
    report["errors"]=failures
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-root",type=pathlib.Path)
    parser.add_argument("--report",type=pathlib.Path)
    parser.add_argument("--plan",type=pathlib.Path)
    parser.add_argument("--check-policy",action="store_true")
    parser.add_argument("--require-complete",action="store_true")
    a=parser.parse_args()
    if a.check_policy:
        try:
            print(approved_candidate(sys.stdin.read()))
            return 0
        except Blocked as exc:
            print("BLOCKED:",str(exc),file=sys.stderr)
            return 1
    if not (a.sdk_root and a.report and a.plan):
        parser.error("--sdk-root, --report and --plan required for loader trace")
    a.plan.write_text("")
    report={}
    try:
        manifest=json.loads(MANIFEST.read_text())
        sdk=a.sdk_root.resolve(strict=True)
        root=(sdk/"emulator").resolve(strict=True)
        if not root.is_relative_to(sdk):
            raise Blocked("emulator package outside selected SDK")
        report=trace_dependencies(root,manifest)
        if report["errors"]:
            raise Blocked("ABI/loader trace error; no package guessed")
        packages=package_plan(report["missing_sonames"])
        report["requested_ubuntu_packages"]=packages
        if a.require_complete and packages:
            raise Blocked("host libraries still missing after one permitted package transaction")
        a.plan.write_text("".join(p+"\n" for p in packages))
        report["status"]="missing_installable" if packages else "loader_dependencies_verified"
        return 0
    except (Blocked,OSError,ValueError,KeyError) as exc:
        report["status"]="blocked"
        report["reason"]=str(exc)
        print("BLOCKED:",str(exc))
        return 1
    finally:
        a.report.write_text(json.dumps(report,indent=2)+"\n")
        print("ELF dependency preflight:",report.get("status"),"missing=",report.get("missing_sonames",[]))

if __name__=="__main__":
    raise SystemExit(main())
