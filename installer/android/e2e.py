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
    time.sleep(5)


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
    for attempt in range(6):
        nodes = list(elements())
        for text, x, y in nodes:
            if (
                text == label
                or text.startswith(label + " ")
                or text.startswith(label + ",")
                or text.startswith(label + "\n")
            ):
                if tap:
                    shell("input", "tap", str(x), str(y))
                    time.sleep(1)
                return
        if scroll and attempt > 0:
            shell("input", "swipe", "465", "1620", "465", "770", "400")
        time.sleep(1)
    print("Visible elements", [n[0][:72] for n in nodes][:38])
    raise AssertionError(label)


def run(apk):
    print("Supported ABIs", shell("getprop", "ro.product.cpu.abilist"))
    print(adb("install", "-r", apk))
    package = shell("dumpsys", "package", PACKAGE)
    assert "versionName=0.3.0" in package and "PilotService" in package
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
    find("AI and keys")
    find("Use DeepSeek", tap=False, scroll=True)
    capture("saved-provider")
    print("UI setup, paid opt-out, relaunch and key persistence passed.", flush=True)
    print(adb("uninstall", PACKAGE))
    print(adb("install", "previous.apk"))
    print(adb("install", "-r", apk))
    launch()
    assert "versionName=0.3.0" in shell("dumpsys", "package", PACKAGE)
    find("AI key", tap=False)
    capture("upgrade")
    print("Upgrade from signed 0.2.0 passed.", flush=True)


if __name__ == "__main__":
    try:
        run(sys.argv[1])
    except Exception:
        capture("failure")
        print(shell("logcat", "-d", "-t", "500", "AndroidRuntime:E", "chromium:E", "*:S")[-1800:])
        raise
