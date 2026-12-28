"""Chrome accessibility on Windows. All pages are intercepted synthetic fixtures."""

import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from vision.chrome import (
    address,
    attach_file,
    chrome,
    chrome_process,
    documents,
    fill_contact,
    read_tree,
)


def check():
    import uiautomation as auto

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=False, args=["--force-renderer-accessibility"]
        )
        try:
            page = browser.new_page()
            url = "https://job-boards.greenhouse.io/embed/job_app?for=test&token=123"
            markup = """<title>Fixture VISION Application</title>
            <label>First Name *<input id="first"></label>
            <label>Last Name<input id="last" value="Original"></label>
            <label>Email<input id="email" type=email></label>
            <label>Password<input id="secret" type=password></label>
            <label>Resume<input aria-label="Resume" id="resume" type="file"></label>
            <button>Submit application</button>
            <div role="row" aria-label="Demo sender, demo subject, 4:25 PM"><span>Subject</span></div>"""
            page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=markup))
            page.goto(url)
            time.sleep(2)
            with auto.UIAutomationInitializerInThread():
                window = next(
                    w
                    for w in auto.GetRootControl().GetChildren()
                    if "Fixture VISION Application" in w.Name
                )
                docs = list(documents(window, auto))
                print("Documents", [(d.Name, address(d)) for d in docs])
                doc = next(d for d in docs if address(d) == url)
                assert chrome_process(window.ProcessId, chrome())
                attachments = []
                rows, fields = read_tree(doc, auto, attachments=attachments)
                print("Rows", rows, "Fields", [k for k, v in fields])
                contact = dict(first="Jane", last="Doe", email="test@example.org")
                assert not fill_contact(doc, url + "1", fields, contact, threading.Event())
                written = fill_contact(doc, url, fields, contact, threading.Event())
                print("Changed fields", written)
                assert set(written) == {"first", "email"}
                assert page.locator("#first").input_value() == "Jane"
                assert page.locator("#last").input_value() == "Original"
                assert page.locator("#email").input_value() == "test@example.org"
                assert not page.locator("#secret").input_value()
                assert any("Demo sender" in row for row in rows)
                print("Signed-in window adapter fixture passed.")
                print("Resume buttons", [b.Name for b in attachments])
                with TemporaryDirectory() as folder:
                    path = Path(folder) / "Resume Test.pdf"
                    path.write_bytes(b"%PDF-1.4 fake upload fixture")
                    ok = attach_file(window, doc, url, attachments, path, threading.Event())
                    print("Chose file", ok)
                    assert ok
                    page.wait_for_timeout(600)
                    assert page.locator("#resume").evaluate("el=>el.files[0].name") == path.name
                    print("Native file selection passed.")
        finally:
            browser.close()


if __name__ == "__main__":
    check()
