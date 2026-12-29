"""A local, single-posting application workflow for the Windows tray."""

import asyncio
import re
from urllib.parse import parse_qs, urlsplit

from .actions import command
from .browser import NotDispatched
from .chrome import address, chrome_process, documents, matching_page
from .providers import Problem
from .quick import JOBS, chrome

APPLY = {
    "apply",
    "apply now",
    "apply for this job",
    "apply for this role",
    "start application",
    "apply for this position",
    "apply to this job",
    "application",
}
NEXT = {"next", "next step", "continue", "review", "review application", "save and continue"}
SUBMIT = {
    "submit",
    "submit application",
    "submit your application",
    "submit my application",
    "send application",
}
RECEIPT = re.compile(
    r"\b(?:your application (?:has been |was |is )?(?:successfully )?(?:submitted|received)|"
    r"application submitted(?: successfully)?|thank(?:s| you) for (?:applying|your application)|"
    r"we(?:'ve| have) received your application)\b",
    re.I,
)


def posting(url):
    """Recognize a single job, never a company's list or a truncated embed."""
    try:
        p = urlsplit(url)
        if p.scheme != "https" or p.netloc not in JOBS or re.search(r"[\s\\]", url):
            return False
        if p.hostname.endswith(".greenhouse.io"):
            if p.path.rstrip("/") == "/embed/job_app":
                query = parse_qs(p.query)
                return (
                    len(query.get("for", [])) == len(query.get("token", [])) == 1
                    and query["token"][0].isdigit()
                )
            return bool(re.fullmatch(r"/[\w.-]+/jobs/\d+/?", p.path))
        return bool(re.fullmatch(r"/[\w.-]+/[\w-]+(?:/apply|/application)?/?", p.path))
    except ValueError:
        return False


def foreground_job():
    """Only inspect the active Chrome document URL. Leave other tabs untouched."""
    from .engines.openultron import desktop  # noqa: I001

    import uiautomation as auto

    try:
        with auto.UIAutomationInitializerInThread():
            hwnd = desktop._user32.GetForegroundWindow()
            window = auto.ControlFromHandle(hwnd)
            if (
                window
                and window.ClassName == "Chrome_WidgetWin_1"
                and chrome_process(window.ProcessId, chrome())
            ):
                # Chrome also exposes addressless documents for its own UI.
                urls = [url for doc in documents(window, auto) if (url := address(doc))]
                if (
                    len(urls) == 1
                    and posting(urls[0])
                    and desktop._user32.GetForegroundWindow() == hwnd
                ):
                    return urls[0]
    except Exception:
        pass
    return ""


def classify(labels):
    """Return exactly one recognized action plus all unanswered required fields."""
    choices = []
    missing = []
    form = False
    for index, raw in enumerate(labels, 1):
        kind, _, name = raw.partition(" ")
        label = name.removesuffix(" [focused]").strip().casefold()
        if kind in {"Edit", "CheckBox", "ComboBox", "RadioButton"}:
            form = True
            if " [filled]" not in name and re.search(r"\*|\(required\)|\[required\]", name, re.I):
                missing.append(name.split(" [")[0].strip(" *")[:60])
        elif kind in {"Button", "Hyperlink", "TabItem"}:
            if label in APPLY:
                choices.append(("apply", index))
            elif label in NEXT and kind == "Button":
                choices.append(("next", index))
            elif label in SUBMIT and kind == "Button":
                choices.append(("submit", index))
    if form or any(kind != "apply" for kind, _ in choices):
        choices = [c for c in choices if c[0] != "apply"]
    return (choices[0] if len(choices) == 1 else ("manual", None)), missing


async def drive_application(target, job, event, confirm):
    status = "failed"
    try:
        event("running", "Opening the posting in the selected Chrome profile")
        await target.start()
        last = None
        idle = 0
        checked = set()
        attachment_checked = False
        for _ in range(50):
            try:
                obs = await target.observe()
            except NotDispatched:
                await asyncio.sleep(0.5)
                continue
            if not matching_page(obs.url, target.target):
                raise Problem(
                    "This tab left the selected posting. Finish on the new page in Chrome."
                )
            action, missing = classify(obs.labels)
            kind, index = action
            shape = (obs.url, tuple(s.replace(" [focused]", "") for s in obs.labels))
            # A redraw after a click must expose a different step before another click.
            if shape == last or kind == "manual":
                if idle < 5:
                    idle += 1
                    await asyncio.sleep(0.65)
                    continue
                reason = "Choose the next step in Chrome. I couldn't verify a new button."
            else:
                reason = ""
            idle = 0
            if kind in ("submit", "next") and shape not in checked:
                if missing:
                    reason = (
                        "Check the required fields together. "
                        + ", ".join(dict.fromkeys(missing))[:300]
                    )
                if not attachment_checked and (
                    target.resume or any("manually" in note for note in target.notes)
                ):
                    reason += " Check the résumé attachment in Chrome."
            if reason:
                await confirm(
                    job,
                    "Complete this in Chrome, then continue.\n" + reason.strip(),
                    None,
                    handoff=True,
                )
                event("running", "Checking the form again")
                checked.add(shape)
                if kind in ("submit", "next"):
                    attachment_checked = True
                    # Handing the file to the user ends automatic attachment.
                    target.resume = ""
                continue
            if kind == "submit":
                await confirm(
                    job,
                    "Review this application in Chrome. Submit it once to this posting?\n"
                    + "\n".join(target.notes),
                    None,
                    submit=True,
                )
                event("running", "Sending this application once")
                # From here on, observations are read-only even if the site redraws the form.
                target.contact = {}
                target.resume = ""
                try:
                    await target.execute(command(f"click #{index}", obs), obs)
                    job["steps"] += 1
                    for _ in range(12):
                        await asyncio.sleep(0.65)
                        try:
                            after = await target.observe()
                        except NotDispatched:
                            continue
                        if (
                            urlsplit(after.url).netloc == urlsplit(target.target).netloc
                            and classify(after.labels)[0][0] != "submit"
                            and any(
                                RECEIPT.search(line) and line not in obs.text.splitlines()
                                for line in after.text.splitlines()
                            )
                        ):
                            status = "done"
                            return "The employer’s page confirmed your application."
                except NotDispatched:
                    raise Problem(
                        "Chrome changed before submission. Review the open form. I did not click Submit."
                    ) from None
                except Exception:
                    pass
                raise Problem(
                    "Submission is unconfirmed. Check Chrome and your email before trying again. I won't resend it."
                )
            event("running", "Opening the form" if kind == "apply" else "Moving to the next step")
            await target.execute(command(f"click #{index}", obs), obs)
            last = shape
            job["steps"] += 1
        raise Problem("I couldn't verify the next step. The form is open in Chrome.")
    except asyncio.CancelledError:
        status = "interrupted"
        raise
    finally:
        await target.close(status)


# This script is constant. Arguments and personal data pass through stdin as JSON.
JOB_FORM = r"""
if($job.op -eq 'application'){
  $data=$job.text
  $form.Text='VISION - Job application'
  $form.ClientSize=[Drawing.Size]::new(624,576)
  $form.AutoScroll=$true
  $form.MaximizeBox=$true
  $form.FormBorderStyle='Sizable'
  $form.AcceptButton=$null
  $head.Text='VISION    /    JOB APPLICATION'
  $inputBox.SetBounds(22,69,580,30)
  $inputBox.Font=$form.Font
  $inputBox.Name='Posting'
  $inputBox.Text=$data.url
  function Caption($name,$x,$y) {
    $caption=New-Object Windows.Forms.Label
    $caption.SetBounds($x,$y,280,23)
    $caption.Text=$name
    $form.Controls.Add($caption)
  }
  function Picker($name,$x,$y) {
    Caption $name $x $y
    $picker=New-Object Windows.Forms.ComboBox
    $picker.SetBounds($x,($y+24),280,30)
    $picker.Name=$name
    $picker.DropDownStyle='DropDownList'
    $picker.DropDownWidth=450
    $form.Controls.Add($picker)
    return $picker
  }
  Caption 'Posting URL' 22 45
  $profile=Picker 'Chrome profile' 22 108
  $files=Picker 'Resume from Downloads' 322 108
  [void]$files.Items.Add('No file selected')
  foreach($file in $data.resumes){[void]$files.Items.Add($file)}
  $files.SelectedIndex=0
  $ids=@()
  foreach($entry in $data.profiles.psobject.Properties){
    $ids+=$entry.Name
    $i=$profile.Items.Add("$($entry.Value)  /  $($entry.Name)")
    if($entry.Name -eq $data.selected){$profile.SelectedIndex=$i}
  }
  $fields=[ordered]@{first='First name';last='Last name';email='Email';phone='Phone';linkedin='LinkedIn URL';portfolio='Portfolio URL';company='Current company';location='Current location'}
  $edits=@{}
  $n=0
  foreach($key in $fields.Keys){
    $x=22+300*($n%2)
    $y=173+62*[Math]::Floor($n/2)
    Caption $fields[$key] $x $y
    $box=New-Object Windows.Forms.TextBox
    $box.Name=$key
    $box.SetBounds($x,($y+24),280,28)
    $box.MaxLength=180
    $box.Text=$data.contact.$key
    $edits[$key]=$box
    $form.Controls.Add($box)
    $n++
  }
  $remember=New-Object Windows.Forms.CheckBox
  $remember.SetBounds(22,419,570,28)
  $remember.Text='Remember contact details in memory until I quit VISION'
  $remember.Checked=[bool]$data.remember
  $form.Controls.Add($remember)
  $note.SetBounds(22,454,580,55)
  $note.Text='The site can receive your details and file as soon as I fill them. Review the form in Chrome before the final Submit click.'
  if($data.invalid){
    $note.ForeColor=[Drawing.Color]::Salmon
    $note.Text='Paste a single Greenhouse, Lever or Ashby job URL. A Greenhouse embed needs the company (for) and job ID (token).'
  }
  $alt.SetBounds(266,514,130,40)
  $alt.Text='Cancel'
  $alt.DialogResult='Cancel'
  $form.CancelButton=$alt
  $ok.SetBounds(410,514,192,40)
  $ok.Text='Start application'
  $ok.DialogResult='None'
  $ok.Add_Click({
    if($profile.SelectedIndex -lt 0 -or $inputBox.Text.Trim() -notmatch '^https://\S+$'){
      $note.Text='Choose a Chrome profile and paste the complete HTTPS job posting URL.'
      return
    }
    $form.DialogResult='OK'
  })
  $form.Add_Shown({$form.Activate(); $inputBox.Focus() | Out-Null})
  if($form.ShowDialog() -eq 'OK'){
    $person=@{}
    foreach($key in $fields.Keys){$person[$key]=$edits[$key].Text}
    $resume=''
    if($files.SelectedIndex -gt 0){$resume=$files.SelectedItem}
    $answer=@{target=$inputBox.Text;profile=$ids[$profile.SelectedIndex];contact=$person;resume=$resume;remember=$remember.Checked}
    [Console]::Write(($answer | ConvertTo-Json -Depth 4 -Compress))
  }
  $form.Dispose()
  exit 0
}
"""
