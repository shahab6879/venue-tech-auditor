# Venue Tech Auditor

Give the detector a website URL and it looks for CMS, CRM, booking, analytics, floor-planning, and infrastructure signals. Each finding includes the matching signal and where it appeared.

## Setup

Install Python 3.10 or newer, open a terminal in this folder, and install the dependencies.

```powershell
python -m pip install -r requirements.txt
```

## Scan one website

```powershell
python detect_stack.py scan https://example.com
```

## Scan a workbook

Place website URLs in a column titled `website` on the first row of your Excel tab. Use `--column` for a different header. The CSV includes the source row number, HTTP status, detections, evidence, and any errors.

```powershell
python detect_stack.py batch "input.xlsx" "results.csv" --sheet "Secret Shopper"
```

## Run the Secret Shopper audit

The venue audit uses the same signature definitions and adds qualification rules for evaluating CRM and floor-planning opportunities for TavEvent. It reads the `Secret Shopper` tab, requires `Venue Name` and `website`, and uses existing `CRM` notes when available. It writes a separate copy of your workbook.

```powershell
python audit_secret_shopper.py "input.xlsx" "secret-shopper-audited.xlsx"
```

### Opportunity tiers

| Tier | CRM | Floor planning |
| --- | --- | --- |
| High | The site shows a way to inquire and the audit finds no recognized CRM or scheduler. | The audit finds at least two layout complexity signals and no recognized floor planner. |
| Medium | The audit finds a general CRM or scheduler, or it finds neither a CRM nor a way to inquire. | The audit finds one layout complexity signal and no recognized floor planner. |
| Low | The audit finds a wedding or event CRM. | The audit finds an existing floor planner or finds no layout complexity signals. |
| Unreachable | The audit has no URL or HTTP status, or the site returns HTTP 403 or 520. | Same as CRM. |

### Worked example and local demo

**Willow Courtyard** is a fictional venue. Its sample page links to HoneyBook and describes an indoor ballroom, an outdoor courtyard, and flexible furniture. The HoneyBook link yields a **Low** CRM tier. The layout signals and absence of a recognized floor planner yield a **High** floor-planning tier. The overall verdict is **Existing CRM — Floor Planner Only**.

After installing the dependencies, paste this into PowerShell. The demo uses synthetic HTML to run the detector and qualification rules locally without a workbook or network request.

```powershell
@'
from audit_secret_shopper import assess
from detect_stack import detect

html = """
<a href="https://example.honeybook.com/inquiry">Inquire</a>
<p>Indoor ballroom and outdoor courtyard with flexible furniture.</p>
"""
url = "https://willow-courtyard.example"
scan = {"url": url, "final": url, "status": 200, "html": html, "blob": html}
for match in detect(html, {}):
    print(f'{match["technology"]} ({match["source"]})')
result = assess(scan, "Willow Courtyard", "", "", "")
print(result["Tav_CRM_Opportunity_Tier"])
print(result["Tav_Floor_Planner_Opportunity_Tier"])
print(result["Tav_Overall_Verdict"])
'@ | python -
```

Expected output

```text
HoneyBook (Page link)
Low
High
Existing CRM — Floor Planner Only
```

## Interpreting results

A match is evidence of a technology reference. An external link may refer to a service the site does not actively use. The detector reads the initial HTTP response and HTML without running JavaScript, so client-side and private integrations may be missed. You can extend the patterns in `signatures.py`.

`No CRM detected` means the audit found no matching CRM signal in the pages and notes it checked. Confirm the venue's setup before relying on that result for outreach.
