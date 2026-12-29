"""Black-box tests for a release-signed APK on a clean Android emulator."""

import re
import subprocess
import sys
import time
from pathlib import Path
from xml.etree import ElementTree

PACKAGE = "com.shipittoworld.vision"
OUT = Path("android-evidence")
OUT.mkdir(exist_ok=True)


def adb(*args):
    return subprocess.check_output(["adb", *args], timeout=80)


def shell(*args):
    return adb("shell", *args).decode(errors="replace")


def launch():
    shell("am", "force-stop", PACKAGE)
    print(shell("am", "start", "-W", "-n", PACKAGE + "/.MainActivity"), flush=True)
    time.sleep(9)


def capture(name):
    (OUT / f"{name}.png").write_bytes(adb("exec-out", "screencap", "-p"))


def elements():
    shell("uiautomator", "dump", "/sdcard/window.xml")
    xml = adb("exec-out", "cat", "/sdcard/window.xml")
    root = ElementTree.fromstring(xml)
    for n in root.iter("node"):
        labels = [n.get("content-desc", ""), n.get("text", "")]
        if n.get("class") == "android.widget.EditText":
            labels.append(
                "key-field" if n.get("password") == "true" or "AI key" in labels else "editable"
            )
        x, y, r, b = map(int, re.findall(r"-?\d+", n.get("bounds")))
        if r > x and b > y:
            for label in labels:
                if label:
                    yield label.strip(), (x + r) // 2, (y + b) // 2


def find(label, tap=True, scroll=False):
    print("Looking for", label, flush=True)
    for attempt in range(9):
        try:
            nodes = list(elements())
        except (subprocess.CalledProcessError, ElementTree.ParseError):
            if attempt == 8:
                raise
            time.sleep(3)
            continue
        if label == "AI and keys" and attempt in (1, 3):
            for name, x, y in nodes:
                if (
                    name == "Settings"
                    and any(t == "Chat and activity" for t, _, _ in nodes)
                    and not any(t.startswith("AI and keys") for t, _, _ in nodes)
                ):
                    print("Retry Settings", x, y, flush=True)
                    shell("input", "tap", str(x), str(y))
                    time.sleep(2)
                    break
        if any("Pixel Launcher isn't responding" in t for t, _, _ in nodes):
            for label_text, x0, y0 in nodes:
                if label_text == "Close app":
                    # Only dismiss the unresponsive emulator launcher, never the app under test.
                    print("Dismissing stalled Pixel Launcher", flush=True)
                    shell("input", "tap", str(x0), str(y0))
                    break
            time.sleep(4)
            continue
        if label == "key-field":
            fields = [(x1, y1) for t, x1, y1 in nodes if t in ("key-field", "editable")]
            if len(fields) > 1:
                shell("input", "tap", *map(str, fields[-1]))
                time.sleep(1)
                return
        for text, x, y in nodes:
            if (
                text == label
                or text.startswith(label + " ")
                or text.startswith(label + ",")
                or text.startswith(label + "\n")
            ):
                if tap:
                    print("Tap", label, x, y, flush=True)
                    shell("input", "tap", str(x), str(y))
                    time.sleep(2)
                return
        if scroll and attempt > 0:
            shell("input", "swipe", "465", "1620", "465", "770", "400")
        time.sleep(1)
    print("Visible elements", [n[0][:72] for n in nodes][:38])
    raise AssertionError(label)


def run(apk):
    print("Supported ABIs", shell("getprop", "ro.product.cpu.abilist"))
    time.sleep(35)  # allow WebView and the default launcher to finish first boot
    print(adb("install", "-r", apk))
    package = shell("dumpsys", "package", PACKAGE)
    assert "versionName=0.6.0" in package and "PilotService" in package
    launch()
    capture("onboarding")
    find("AI key")
    find("DeepSeek", scroll=True)
    find("key-field", scroll=True)
    shell("input", "text", "sk-visiontestfixture00001234567890")
    shell("input", "keyevent", "66")
    time.sleep(2)
    find("Keep it off", scroll=True)
    capture("no-billing")
    launch()
    find("Settings")
    capture("settings")
    find("AI and keys")
    find("Use DeepSeek", tap=False, scroll=True)
    capture("saved-provider")
    print("UI setup, paid opt-out, relaunch and key persistence passed.", flush=True)
    launch()
    find("editable")
    shell("input", "text", "what%sis%smy%sbattery")
    shell("input", "keyevent", "66")
    find("Your battery is at", tap=False)
    capture("battery")
    launch()
    find("Settings")
    find("AI and keys", tap=False)
    find("Voice and language", scroll=True)
    find("Hands-free", tap=False, scroll=True)
    capture("hands-free")
    print("Native command returned a battery reading with paid inference off.", flush=True)
    print(adb("uninstall", PACKAGE))
    print(adb("install", "previous.apk"))
    print(adb("install", "-r", apk))
    launch()
    assert "versionName=0.6.0" in shell("dumpsys", "package", PACKAGE)
    find("AI key", tap=False)
    capture("upgrade")
    print("Upgrade from signed 0.5.0 passed.", flush=True)


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except Exception:
        capture("failure")
        print(shell("logcat", "-d", "-t", "500", "AndroidRuntime:E", "chromium:E", "*:S")[-1800:])
        raise
