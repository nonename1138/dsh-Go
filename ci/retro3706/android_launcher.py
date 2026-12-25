"""Test-only stock Android launcher identity from compiled APK and PM output."""
import argparse
import pathlib
import re

PACKAGE = "io.github.ccch1mneyyy.dsh_app"
ACTIVITY = PACKAGE + ".LauncherMist"
TARGET = PACKAGE + ".MainActivity"
ANDROID = "http://schemas.android.com/apk/res/android:"
MAIN = "android.intent.action.MAIN"
LAUNCHER = "android.intent.category.LAUNCHER"
NAME = re.compile(r"[A-Za-z_.$][A-Za-z0-9_.$]*")
WATCHED = {"package", *(ANDROID + key for key in ("name", "enabled", "exported", "targetActivity"))}


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Node:
    def __init__(self, tag):
        self.tag, self.attrs, self.children = tag, {}, []


def xmltree(text):
    """Read the official AAPT2 37.0.0 dump-xmltree indentation/attributes.

    Only element hierarchy and relevant compiled manifest attributes matter;
    arbitrary resource/theme/permission values and unselected nodes do not.
    """
    roots, stack = [], []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"( *)E: (\S+) \(line=\d+\)", line)
        if match:
            indent, tag = len(match[1]), match[2]
            while stack and stack[-1][0] >= indent:
                stack.pop()
            node = Node(tag)
            (stack[-1][1].children if stack else roots).append(node)
            stack.append((indent, node))
            continue
        match = re.fullmatch(r"( *)A: ([^=]+)=(.*)", line)
        if match:
            require(stack and len(match[1]) > stack[-1][0], "attribute outside element")
            key = re.sub(r"\(0x[0-9a-fA-F]+\)$", "", match[2])
            if key in WATCHED:
                attrs = stack[-1][1].attrs
                require(key not in attrs, "duplicate manifest attribute")
                attrs[key] = match[3]
            continue
        require(re.match(r"^ *(?:N:|T:)", line), "unrecognized compiled XML tree line")
    require(len(roots) == 1 and roots[0].tag == "manifest", "missing/ambiguous compiled manifest root")
    return roots[0]


def string(node, key):
    raw = node.attrs.get(key)
    match = re.fullmatch(r'"([A-Za-z0-9_.$]+)"(?: \(Raw: "([A-Za-z0-9_.$]+)"\))?', raw or "")
    require(match is not None and (match[2] is None or match[1] == match[2]), "missing/ambiguous compiled attribute " + key)
    return match[1]


def boolean(node, key, default):
    raw = node.attrs.get(ANDROID + key)
    if raw is None:
        return default
    require(raw in ("true", "false"), "unresolved compiled boolean " + key)
    return raw == "true"


def class_name(package, name):
    require(NAME.fullmatch(name) is not None, "malformed component class")
    return package + name if name.startswith(".") else name if "." in name else package + "." + name


def component_name(package, value):
    prefix, sep, name = value.partition("/")
    require(sep and prefix == package and "/" not in name, "component outside exact APK package")
    return prefix + "/" + class_name(package, name)


def filter_contains(nodes, expected):
    # An unrelated intent-filter may contain arbitrary Android action names
    # (including hyphens) or compiled resource references. Do not use the
    # class-name grammar for them. An unresolved name is only relevant when
    # the other half of this same filter could actually match the launcher.
    literals, unresolved = set(), False
    for node in nodes:
        raw = node.attrs.get(ANDROID + "name", "")
        match = re.fullmatch(r'"([^"]*)"(?: \(Raw: "([^"]*)"\))?', raw)
        if match is None or (match[2] is not None and match[1] != match[2]):
            unresolved = True
        else:
            literals.add(match[1])
    return True if expected in literals else None if unresolved else False


def includes_launcher(node):
    for f in node.children:
        if f.tag != "intent-filter":
            continue
        if any(c.tag == "data" for c in f.children):
            continue  # not a bare MAIN/LAUNCHER intent
        action = filter_contains((c for c in f.children if c.tag == "action"), MAIN)
        category = filter_contains((c for c in f.children if c.tag == "category"), LAUNCHER)
        if action is False or category is False:
            continue
        require(action is True and category is True, "unresolved potential launcher filter")
        return True
    return False


def manifest_identity(text, expected_package=PACKAGE, *, historical=True):
    manifest = xmltree(text)
    package = string(manifest, "package")
    require(package == expected_package, "wrong compiled APK package")
    apps = [n for n in manifest.children if n.tag == "application"]
    require(len(apps) == 1 and boolean(apps[0], "enabled", True), "application absent/disabled")
    nodes = {}
    for n in apps[0].children:
        if n.tag not in ("activity", "activity-alias"):
            continue
        name = class_name(package, string(n, ANDROID + "name"))
        require(name not in nodes, "duplicate activity/alias declaration")
        nodes[name] = n
    candidates = [(name, n) for name, n in nodes.items()
                  if includes_launcher(n) and boolean(n, "enabled", True)]
    require(len(candidates) == 1, "expected exactly one enabled bare MAIN/LAUNCHER entry")
    activity, entry = candidates[0]
    require(boolean(entry, "exported", False), "launcher not explicitly exported")
    target = (class_name(package, string(entry, ANDROID + "targetActivity"))
              if entry.tag == "activity-alias" else activity)
    target_node = nodes.get(target)
    require(target_node is not None and target_node.tag == "activity" and
            boolean(target_node, "enabled", True), "launcher target absent/disabled/non-activity")
    if historical:
        require(package == PACKAGE and activity == ACTIVITY and target == TARGET and
                entry.tag == "activity-alias" and boolean(target_node, "exported", False),
                "not the exact historical enabled launcher alias and exported MainActivity")
    return dict(package=package, activity=activity, target=target,
                kind=entry.tag, component=package + "/" + activity)


def fields(text):
    result = {}
    for line in text.strip().splitlines():
        key, sep, value = line.partition("=")
        require(sep and key and value and key not in result, "malformed/duplicate launcher receipt")
        result[key] = value
    return result


def installed_identity(apk, resolution, packages):
    package = apk["package"]
    # resolve-activity --brief emits a resolver metadata line followed by the
    # actual component, abbreviated or fully qualified. Refuse ambiguity.
    candidates = re.findall(r"(?m)^([A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+)\s*$", resolution)
    require("No activity found" not in resolution and len(candidates) == 1, "installed MAIN/LAUNCHER did not resolve uniquely")
    resolved = component_name(package, candidates[0])
    require(resolved == apk["component"], "installed resolver differs from packaged enabled alias")
    matches = re.findall(r"(?m)^package:" + re.escape(package) + r"\s+uid:(\d+)\s*$", packages)
    require(len(matches) == 1 and int(matches[0]) >= 10000, "installed exact APK UID not verified")
    return dict(package=package, activity=apk["activity"], target=apk["target"],
                component=resolved, uid=matches[0])


def launch_identity(apk, output):
    # am start -W with the actual alias and standard MAIN/LAUNCHER intent;
    # Activity can report either the alias or its resolved real Activity.
    require(re.findall(r"(?m)^Status: (\S+)\s*$", output) == ["ok"], "native am start did not succeed")
    require([line.strip() for line in output.splitlines() if line.strip() == "Complete"] == ["Complete"], "native wait-for-launch receipt incomplete")
    require(not re.search(r"(?mi)^(?:Error|Exception|Warning: Activity not started)", output), "am start error / stale activity")
    starts = re.findall(r"(?m)^Starting: Intent \{([^\r\n]*)\}\s*$", output)
    require(len(starts) == 1, "missing/ambiguous native launcher Starting intent")
    start = starts[0]
    require(re.search(r"(?:^|\s)act=" + re.escape(MAIN) + r"(?:\s|$)", start) and
            re.search(r"(?:^|\s)cat=\[" + re.escape(LAUNCHER) + r"\](?:\s|$)", start),
            "native launch not a normal MAIN/LAUNCHER intent")
    comps = re.findall(r"\bcmp=([A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+)", start)
    require(len(comps) == 1 and component_name(apk["package"], comps[0]) == apk["component"],
            "native launch did not request the verified alias")
    actual = re.findall(r"(?m)^Activity: ([A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+)\s*$", output)
    require(len(actual) == 1, "missing/ambiguous started Activity")
    observed = component_name(apk["package"], actual[0])
    require(observed in (apk["component"], apk["package"] + "/" + apk["target"]),
            "started Activity not the installed alias or its actual target")
    return observed


def foreground_identity(apk, value):
    observed = component_name(apk["package"], value.strip())
    require(observed in (apk["component"], apk["package"] + "/" + apk["target"]),
            "foreground is not verified alias/target")
    return observed


def print_fields(data):
    for key, value in data.items():
        print(f"{key}={value}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="mode", required=True)
    m = sub.add_parser("manifest")
    m.add_argument("xmltree", type=pathlib.Path)
    i = sub.add_parser("installed")
    i.add_argument("apk", type=pathlib.Path)
    i.add_argument("resolution", type=pathlib.Path)
    i.add_argument("uids", type=pathlib.Path)
    a = p.parse_args()
    try:
        if a.mode == "manifest":
            print_fields(manifest_identity(a.xmltree.read_text(encoding="utf8")))
        else:
            print_fields(installed_identity(fields(a.apk.read_text(encoding="utf8")),
                                            a.resolution.read_text(encoding="utf8"),
                                            a.uids.read_text(encoding="utf8")))
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit("BLOCKED: " + str(exc)) from exc


if __name__ == "__main__":
    main()
