"""Windows UI Automation on a real Chrome instance with an intercepted Gmail fixture."""

import threading
import time

import uiautomation as auto
from playwright.sync_api import sync_playwright

from vision.mail import Gmail, walk

PAGE = """<title>VISION Mail Fixture</title><main role="main"></main>
<script>
const root=document.querySelector('main');
function show(){
 const second=location.hash.includes('/p2');
 const id=location.hash.split('/').pop();
 if (id.startsWith('msg')) {
   root.innerHTML='<article role="listitem">A complete message for '+id+' '+('word '.repeat(120))+' end of letter</article><button onclick="window.danger=true">Send</button>';
   return;
 }
 root.innerHTML='<span>1–10 of 13</span><div role="grid"></div>';
 for(let i=second?10:0;i<(second?13:10);i++){
    let row=document.createElement('div');
    row.setAttribute('role','row');row.tabIndex=0;
    row.setAttribute('aria-label','unread, Sender '+i+' hello');
    row.innerHTML='<span role="gridcell">Sender '+i+'</span>';
    row.onclick=()=>location.hash+='/msg00000'+i;
    row.onkeydown=e=>{if(e.key==='Enter')row.click()};
    root.querySelector('[role=grid]').append(row);
 }
 if(!second){
   let b=document.createElement('button');b.textContent='Older';
   b.onclick=()=>location.hash+='/p2';root.append(b);
 }
}
window.onhashchange=show;show();
</script>"""


def check():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=False, args=["--force-renderer-accessibility"]
        )
        try:
            page = browser.new_page()
            page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=PAGE))
            page.goto("https://mail.google.com/mail/u/0/#search/is%3Aunread")
            page.bring_to_front()
            time.sleep(2)
            with auto.UIAutomationInitializerInThread():
                window = next(
                    w
                    for w in auto.GetRootControl().GetChildren()
                    if "VISION Mail Fixture" in w.Name
                )
                window.SetActive()
                mailbox = Gmail(window, auto, threading.Event())
                messages = []

                def collect(title, body):
                    print("Read", title, len(body), flush=True)
                    assert body.endswith("end of letter") and len(body) > 520
                    messages.append(body)

                print(walk(mailbox, collect))
                assert len(set(messages)) == 13
                assert not page.evaluate("window.danger")
        finally:
            browser.close()


if __name__ == "__main__":
    check()
