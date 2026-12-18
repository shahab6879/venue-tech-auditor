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

To see how the signatures work with synthetic HTML, run:

```powershell
python -c "from detect_stack import detect; print(detect('<script src=/wp-includes/example.js></script><a href=https://example.honeybook.com/inquiry>Inquire</a>', {}))"
```

## Scan a workbook

Place website URLs in a column titled `website` on the first row of your Excel tab. Use `--column` for a different header. The CSV includes the source row number, HTTP status, detections, evidence, and any errors.

```powershell
python detect_stack.py batch "input.xlsx" "results.csv" --sheet "Secret Shopper"
```

## Run the Secret Shopper audit

The venue audit uses the same signature definitions and adds Tavevent-specific qualification rules. It reads the `Secret Shopper` tab, requires `Venue Name` and `website`, and uses existing `CRM` notes when available. It writes a separate copy of your workbook.

```powershell
python audit_secret_shopper.py "input.xlsx" "secret-shopper-audited.xlsx"
```

## Interpreting results

A match is evidence of a technology reference. An external link may refer to a service the site does not actively use. The detector reads the initial HTTP response and HTML without running JavaScript, so client-side and private integrations may be missed. You can extend the patterns in `signatures.py`.
