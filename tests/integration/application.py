"""Drive a multi-page synthetic application using actual Chrome accessibility."""

import time

from playwright.sync_api import sync_playwright

from vision.actions import command
from vision.chrome_task import ChromeTask
from vision.quick import plan
from vision.tasks import Contact, Request


def run():
    from vision.engines.openultron import desktop  # noqa: I001

    import uiautomation as auto

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=False, args=["--force-renderer-accessibility"]
        )
        page = browser.new_page()
        url = "https://jobs.lever.co/example/12345"
        page.route(
            "**/*",
            lambda route: route.fulfill(
                content_type="text/html",
                body="""<title>Vision demo job</title>
        <button onclick="this.remove(); document.querySelector('main').hidden=false">Apply for this job</button>
        <main hidden><label>First Name<input id=first></label><label>Role<input id=role></label>
        <button onclick="document.querySelector('main').hidden=true;document.querySelector('aside').hidden=false">Next</button></main>
        <aside hidden>Application review<button>Submit application</button></aside>""",
            ),
        )
        page.goto(url)
        page.bring_to_front()
        time.sleep(1.5)
        req = Request(mode="auto", prompt="apply to this job " + url, contact=Contact(first="Jade"))
        agent = ChromeTask(plan("auto", req.prompt), req)
        with auto.UIAutomationInitializerInThread():
            w = next(w for w in auto.GetRootControl().GetChildren() if "Vision demo job" in w.Name)
            agent.handle, agent.pid, agent.driver = w.NativeWindowHandle, w.ProcessId, desktop
            from vision.quick import chrome

            agent.binary = chrome()
            print("Verified top window", agent.pid, agent.handle, agent.target)
            print("Snapshot", agent.snapshot(auto)[2])
        for label, verb in [
            ("Apply for this job", "click"),
            ("Role", "fill"),
            ("Next", "click"),
            ("Submit application", "stop"),
        ]:
            obs = agent._read()
            print("Page controls:", obs.labels, flush=True)
            idx = next(i for i, n in enumerate(obs.labels, 1) if label in n)
            if verb == "stop":
                from vision.approval import routine

                assert not routine("browser", command(f"click #{idx}", obs), obs)
                break
            agent._apply(command(f"{verb} #{idx}" + (' "Engineer"' if verb == "fill" else ""), obs))
            page.wait_for_timeout(650)
        assert page.locator("#first").input_value() == "Jade"
        assert page.locator("#role").input_value() == "Engineer"
        browser.close()
        print("Verified Apply, prefill, fill, Next and review in Chrome.")


if __name__ == "__main__":
    run()
