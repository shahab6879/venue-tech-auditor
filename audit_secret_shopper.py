import argparse
import re
import sys
import time
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import urljoin, urlparse

from signatures import ANALYTICS, CMS_SIGS, FLOOR_PLANNERS, GENERAL_CRM, WEDDING_CRM

import requests
from bs4 import BeautifulSoup
from openpyxl import load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

TIMEOUT = 12
WORKERS = 8
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
AUDIT_DATE = datetime.now().strftime("%Y-%m-%d")


NEW_COLS = [
    "HTTP_Status", "Final_URL", "CMS_Platform", "Detected_CRM_or_Booking",
    "CRM_Detection_Status", "Analytics_And_Pixels", "Lead_Capture_Type",
    "Booking_And_Portal_Findings", "Floor_Planning_Evidence",
    "Existing_Floor_Planner", "Tav_CRM_Opportunity_Tier",
    "Tav_Floor_Planner_Opportunity_Tier", "Tav_Overall_Verdict",
    "Qualification_Reason", "Evidence_URLs", "Detection_Confidence",
    "Duplicate_Or_Identity_Flag", "Audit_Date", "Audit_Error",
]

MANUAL_SOFTWARE = [
    ("HubSpot", r"hubspot", "crm"),
    ("HoneyBook", r"honeybook", "crm"),
    ("Store Vantage", r"store\s*-?\s*vantage", "crm"),
    ("vCita", r"v\s*cita", "crm"),
    ("Tripleseat", r"tripleseat", "crm"),
    ("Dubsado", r"dubsado", "crm"),
    ("EventPro", r"event\s*pro", "crm"),
    ("Perfect Venue", r"perfect\s*venue", "crm"),
    ("Tave", r"\btave\b", "crm"),
    ("iVvy", r"ivvy", "crm"),
    ("Event Temple", r"event\s*temple", "crm"),
    ("17hats", r"17hats", "crm"),
    ("Calendly", r"calendly", "crm"),
    ("Acuity", r"acuity", "crm"),
    ("FareHarbor", r"fareharbor", "crm"),
    ("GoHighLevel", r"go\s*high\s*level|gohighlevel|highlevel", "crm"),
    ("Salesforce", r"salesforce", "crm"),
    ("Zoho", r"zoho", "crm"),
    ("Pipedrive", r"pipedrive", "crm"),
    ("Keap", r"keap|infusionsoft", "crm"),
    ("VenueOps", r"venueops", "crm"),
    ("Social Tables", r"social\s*tables", "floor"),
    ("Planning Pod", r"planning\s*pod", "both"),
    ("Aisle Planner", r"aisle\s*planner", "floor"),
    ("Prismm / Allseated", r"prismm|allseated", "floor"),
    ("PerfectTablePlan", r"perfect\s*table\s*plan", "floor"),
    ("EventDraw", r"event\s*draw", "floor"),
]

AREA_WORDS = ["ballroom", "garden", "terrace", "pavilion", "hall", "barn",
              "lodge", "courtyard", "lawn", "chapel", "estate", "veranda",
              "porch", "tent", "studio", "loft", "rooftop", "poolside"]

PARKED_PHRASES = ["domain is for sale", "buy this domain", "godaddy",
                  "sedoparking", "hugedomains", "dan.com"]

LINK_RE = re.compile(r"inquir|enquir|contact|wedding|event|tour|floor|plan|package", re.I)

VERDICT_ORDER = [
    "Priority CRM Prospect",
    "Priority Floor Planner Prospect",
    "Potential Dual-Product Prospect",
    "CRM Conditional / Floor Planner Conditional",
    "Existing CRM — Floor Planner Only",
    "Established Software — Low Priority",
    "Not Suitable",
    "Needs Manual Verification",
    "Unreachable",
]

WEDDING_NAME_SET = {n for n, _ in WEDDING_CRM}
GENERAL_NAME_SET = {n for n, _ in GENERAL_CRM}
EXCLUDED_VERDICTS = ("disqualified", "exclude", "already handled")


def norm_url(u):
    u = (u or "").strip()
    if not u:
        return ""
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u


def netloc_key(u):
    try:
        h = urlparse(u).netloc.lower()
    except Exception:
        return u.lower()
    return h[4:] if h.startswith("www.") else h


def merge_unique(*lists):
    out = []
    for lst in lists:
        for x in lst:
            if x and x not in out:
                out.append(x)
    return out


def fetch(session, url):
    last = "Connection failed"
    for attempt in (0, 1):
        try:
            return session.get(url, timeout=TIMEOUT, allow_redirects=True,
                               verify=False, headers={"User-Agent": UA})
        except requests.exceptions.Timeout:
            last = "Timeout"
        except Exception:
            last = "Connection failed"
        if attempt == 0:
            time.sleep(0.4)
    return last


def scan_site(url):
    url = norm_url(url)
    if not url:
        return {"url": "", "status": None, "final": "", "html": "",
                "blob": "", "pages": 0, "error": "No URL",
                "evidence": [], "parked": False}
    session = requests.Session()
    r = fetch(session, url)
    if isinstance(r, str):
        return {"url": url, "status": None, "final": "", "html": "",
                "blob": "", "pages": 0, "error": r,
                "evidence": [], "parked": False}

    html = r.text or ""
    final = r.url
    parts = [html]
    evidence = [final]
    pages = 1

    if r.status_code == 200 and html:
        try:
            soup = BeautifulSoup(html, "html.parser")
        except Exception:
            soup = None
        links, seen = [], set()
        if soup is not None:
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                    continue
                full = urljoin(final, href)
                p = urlparse(full)
                if p.scheme not in ("http", "https"):
                    continue
                if netloc_key(full) != netloc_key(final):
                    continue
                if not LINK_RE.search(p.path + "?" + p.query):
                    continue
                clean = full.split("#")[0]
                if clean in seen or clean.rstrip("/") == final.rstrip("/"):
                    continue
                seen.add(clean)
                links.append(clean)
                if len(links) >= 3:
                    break
        for link in links:
            r2 = fetch(session, link)
            if isinstance(r2, str) or r2 is None or r2.status_code >= 400:
                continue
            pages += 1
            parts.append(r2.text or "")
            evidence.append(r2.url)

    blob = "\n".join(parts)[:2000000]

    head = ""
    if html:
        try:
            hs = BeautifulSoup(html, "html.parser")
            bits = []
            if hs.title and hs.title.get_text():
                bits.append(hs.title.get_text())
            for h1 in hs.find_all("h1")[:3]:
                bits.append(h1.get_text())
            head = " ".join(bits).lower()
        except Exception:
            head = ""

    parked = False
    if r.status_code != 200:
        parked = True
    elif any(p in head for p in PARKED_PHRASES):
        parked = True

    error = ""
    if r.status_code >= 400:
        error = "HTTP %s" % r.status_code
    elif parked:
        error = "Inactive/parked content"

    return {"url": url, "status": r.status_code, "final": final,
            "html": html[:500000], "blob": blob, "pages": pages,
            "error": error, "evidence": evidence, "parked": parked}


_CACHE = {}
_LOCK = None


def get_scan(url):
    key = netloc_key(norm_url(url))
    if not key:
        return scan_site("")
    import threading
    global _LOCK
    if _LOCK is None:
        _LOCK = threading.Lock()
    with _LOCK:
        cached = _CACHE.get(key)
    if cached is not None:
        return cached
    res = scan_site(url)
    with _LOCK:
        _CACHE[key] = res
    return res


def detect_one(text, sigs):
    for name, pat in sigs:
        if re.search(pat, text, re.I):
            return name
    return ""


def detect_all(text, sigs):
    return [name for name, pat in sigs if re.search(pat, text, re.I)]


def manual_detections(text):
    crm, floor = [], []
    if not text:
        return crm, floor
    t = str(text)
    for name, pat, kind in MANUAL_SOFTWARE:
        if re.search(pat, t, re.I):
            if kind in ("crm", "both"):
                crm.append(name)
            if kind in ("floor", "both"):
                floor.append(name)
    return crm, floor


def assess(scan, venue, location, findings, manual_verdict):
    blob = (scan.get("blob") or "")
    lower = blob.lower()
    html = (scan.get("html") or "").lower()
    status = scan.get("status")
    evidence = list(scan.get("evidence") or [scan.get("final") or scan.get("url")])

    manual_crm, manual_floor = manual_detections(findings)

    cms = detect_one(lower, CMS_SIGS)
    if not cms:
        if "__next_data__" in lower or "/_next/static" in lower:
            cms = "Next.js"
        elif "data-reactroot" in lower or "reactdom" in lower:
            cms = "React"
        elif html.strip():
            cms = "Custom / Other"
        else:
            cms = "Unknown"

    wedding = merge_unique([m for m in manual_crm if m in WEDDING_NAME_SET],
                           detect_all(lower, WEDDING_CRM))
    general = merge_unique([m for m in manual_crm if m in GENERAL_NAME_SET],
                           detect_all(lower, GENERAL_CRM))
    analytics = detect_all(lower, ANALYTICS)
    planners = merge_unique(manual_floor, detect_all(lower, FLOOR_PLANNERS))

    if wedding:
        crm_status = "Wedding/Event CRM detected"
        crm_primary = wedding[0]
    elif general:
        crm_status = "General CRM or scheduler detected"
        crm_primary = general[0]
    else:
        crm_status = "No CRM detected"
        crm_primary = ""

    lead = []
    if "<form" in lower:
        lead.append("Web form")
    if "mailto:" in lower:
        lead.append("Email link")
    if re.search(r"tel:[\+\d]", lower):
        lead.append("Click-to-call")
    elif re.search(r"\(?\d{3}\)?[\s\.\-]?\d{3}[\s\.\-]?\d{4}", blob):
        lead.append("Phone listed")
    has_lead = bool(lead)

    booking = []
    if crm_primary:
        booking.append(crm_primary)
    if planners:
        booking.append("Floor planner: " + ", ".join(planners))

    area_hits = sorted({w for w in AREA_WORDS if w in lower})
    complexity = 0
    reasons = []
    if len(area_hits) >= 2:
        complexity += 1
        reasons.append("%d distinct spaces" % len(area_hits))
    indoor = any(w in lower for w in ("indoor", "ballroom", "hall", "inside"))
    outdoor = any(w in lower for w in ("outdoor", "garden", "lawn", "terrace", "courtyard"))
    if indoor and outdoor:
        complexity += 1
        reasons.append("indoor + outdoor")
    if any(w in lower for w in ("diy", "byo", "bring your own")):
        complexity += 1
        reasons.append("DIY/BYO")
    if any(w in lower for w in ("flexible", "movable", "rearrange")):
        complexity += 1
        reasons.append("flexible furniture")
    if ".pdf" in lower and any(w in lower for w in ("floor", "layout", "seating", "plan")):
        complexity += 1
        reasons.append("floor plan PDF")
    if "rain plan" in lower or "seating chart" in lower:
        complexity += 1
        reasons.append("rain plan / seating chart")

    if planners:
        floor_tier = "Low"
    elif complexity >= 2:
        floor_tier = "High"
    elif complexity == 1:
        floor_tier = "Medium"
    else:
        floor_tier = "Low"

    if wedding:
        crm_tier = "Low"
    elif general:
        crm_tier = "Medium"
    elif has_lead:
        crm_tier = "High"
    else:
        crm_tier = "Medium"

    unreachable = (not scan.get("url")) or status is None or status in (403, 520)
    if unreachable:
        crm_tier = "Unreachable"
        floor_tier = "Unreachable"

    manual_v = str(manual_verdict or "").strip()
    excluded = manual_v.lower() in EXCLUDED_VERDICTS

    if unreachable:
        verdict = "Unreachable"
    elif excluded:
        verdict = manual_v
    elif status in (404, 410) or scan.get("parked"):
        verdict = "Not Suitable"
    elif status != 200:
        verdict = "Needs Manual Verification"
    elif not blob.strip():
        verdict = "Needs Manual Verification"
    elif wedding and floor_tier != "Low":
        verdict = "Existing CRM — Floor Planner Only"
    elif crm_tier == "High" and floor_tier == "High":
        verdict = "Potential Dual-Product Prospect"
    elif crm_tier == "High":
        verdict = "Priority CRM Prospect"
    elif floor_tier == "High":
        verdict = "Priority Floor Planner Prospect"
    elif crm_tier == "Medium" or floor_tier == "Medium":
        verdict = "CRM Conditional / Floor Planner Conditional"
    else:
        verdict = "Established Software — Low Priority"

    reasons_txt = "; ".join(reasons) if reasons else "minimal floor-plan complexity"
    qreason = ("CRM: %s (%s). Floor plan: %s (%s)." %
               (crm_tier, crm_primary or "none", floor_tier, reasons_txt))

    conf = "High" if (scan.get("pages", 0) >= 2 and status == 200) \
        else ("Medium" if status == 200 else "Low")

    if status is None:
        status_label = scan.get("error") or ""
    elif status >= 400:
        status_label = "HTTP %s" % status
    else:
        status_label = status

    return {
        "HTTP_Status": status_label,
        "Final_URL": scan.get("final") or "",
        "CMS_Platform": cms,
        "Detected_CRM_or_Booking": ", ".join(merge_unique(wedding, general, manual_crm)) or "None detected",
        "CRM_Detection_Status": crm_status,
        "Analytics_And_Pixels": ", ".join(analytics) or "None detected",
        "Lead_Capture_Type": ", ".join(lead) or "None detected",
        "Booking_And_Portal_Findings": "; ".join(booking) or "None detected",
        "Floor_Planning_Evidence": reasons_txt,
        "Existing_Floor_Planner": ", ".join(planners) or "None detected",
        "Tav_CRM_Opportunity_Tier": crm_tier,
        "Tav_Floor_Planner_Opportunity_Tier": floor_tier,
        "Tav_Overall_Verdict": verdict,
        "Qualification_Reason": qreason,
        "Evidence_URLs": " | ".join([u for u in evidence if u]),
        "Detection_Confidence": conf,
        "Audit_Date": AUDIT_DATE,
        "Audit_Error": scan.get("error") or "",
    }


def main():
    t0 = time.time()
    parser = argparse.ArgumentParser(description="Audit the Secret Shopper worksheet.")
    parser.add_argument("input", help="Source workbook")
    parser.add_argument("output", help="Path for the audited copy")
    args = parser.parse_args()
    from pathlib import Path

    if Path(args.output).exists():
        parser.error("Choose a new output filename.")
    wb = load_workbook(args.input)
    ws = wb["Secret Shopper"]
    print("Sheet: %s | rows=%d cols=%d" % (ws.title, ws.max_row, ws.max_column))

    headers = {}
    for c in range(1, ws.max_column + 1):
        v = ws.cell(row=1, column=c).value
        if isinstance(v, str):
            headers[v.strip()] = c
    for required in ("Venue Name", "website"):
        if required not in headers:
            raise ValueError("Secret Shopper is missing the %r column" % required)

    def value(row, name):
        column = headers.get(name)
        return ws.cell(row=row, column=column).value if column is not None else None

    first_new = ws.max_column + 1
    for i, name in enumerate(NEW_COLS):
        cell = ws.cell(row=1, column=first_new + i, value=name)
        cell.font = Font(bold=True)
    new_idx = {name: first_new + i for i, name in enumerate(NEW_COLS)}

    rows = []
    for r in range(2, ws.max_row + 1):
        if not (value(r, "Venue Name") or value(r, "website")):
            continue
        rows.append((r,
                     value(r, "Venue Name"),
                     value(r, "Location"),
                     value(r, "website"),
                     value(r, "CRM"),
                     value(r, "Verdict")))
    print("Auditing %d venues with %d workers..." % (len(rows), WORKERS))

    dom_counter = Counter()
    name_counter = Counter()
    for _, name, loc, url, _f, _v in rows:
        k = netloc_key(norm_url(url))
        if k:
            dom_counter[k] += 1
        if name:
            name_counter[(str(name).strip().lower(), str(loc or "").strip().lower())] += 1

    def work(item):
        r, name, loc, url, findings, mverdict = item
        try:
            scan = get_scan(url)
            res = assess(scan, name, loc, findings, mverdict)
            flags = []
            k = netloc_key(norm_url(url))
            if k and dom_counter[k] > 1:
                flags.append("Duplicate domain")
            if name and loc and name_counter[(str(name).strip().lower(),
                                      str(loc or "").strip().lower())] > 1:
                flags.append("Duplicate name+location")
            if res["Audit_Error"] == "Inactive/parked content":
                flags.append("Inactive/parked")
            if str(mverdict or "").strip().lower() in EXCLUDED_VERDICTS:
                flags.append("Manual verdict: %s" % str(mverdict).strip())
            res["Duplicate_Or_Identity_Flag"] = "; ".join(merge_unique(flags)) or ""
            return r, res
        except Exception as e:
            return r, {"Audit_Error": "Exception: %s" % e,
                       "Audit_Date": AUDIT_DATE}

    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for r, res in ex.map(work, rows):
            for name, val in res.items():
                if name in new_idx:
                    ws.cell(row=r, column=new_idx[name], value=val)
            done += 1
            if done % 25 == 0:
                print("  ...%d/%d" % (done, len(rows)))

    for name in NEW_COLS:
        ws.column_dimensions[get_column_letter(new_idx[name])].width = \
            22 if name not in ("Qualification_Reason", "Evidence_URLs") else 45

    wb.save(args.output)
    summarize(rows, ws, new_idx)
    print("\nSaved: %s" % args.output)
    print("Elapsed: %.1fs" % (time.time() - t0))


def summarize(rows, ws, idx):
    def getval(r, name):
        return ws.cell(row=r, column=idx[name]).value or ""

    http = Counter()
    cms = Counter()
    crm = Counter()
    ctier = Counter()
    ftier = Counter()
    overall = Counter()
    dup = 0
    manual = []
    crm_leads = []
    floor_leads = []
    for r, name, loc, url, _f, _v in rows:
        st = getval(r, "HTTP_Status")
        http[str(st) if st != "" else "ERR"] += 1
        cms[getval(r, "CMS_Platform")] += 1
        crm[getval(r, "Detected_CRM_or_Booking")] += 1
        ct = getval(r, "Tav_CRM_Opportunity_Tier")
        ft = getval(r, "Tav_Floor_Planner_Opportunity_Tier")
        ov = getval(r, "Tav_Overall_Verdict")
        ctier[ct] += 1
        ftier[ft] += 1
        overall[ov] += 1
        if getval(r, "Duplicate_Or_Identity_Flag"):
            dup += 1
        if str(getval(r, "Audit_Error")).startswith(("Manual", "HTTP", "Exception")) \
                or getval(r, "HTTP_Status") not in (200, 201, ""):
            manual.append((name, getval(r, "HTTP_Status"), getval(r, "Audit_Error")))
        if ct == "High":
            crm_leads.append((name, getval(r, "Detected_CRM_or_Booking")))
        if ft == "High":
            floor_leads.append((name, getval(r, "Floor_Planning_Evidence")))

    def table(title, counter):
        print("\n== %s ==" % title)
        for k, v in counter.most_common():
            print("  %-45s %d" % (str(k)[:45], v))

    table("HTTP Status", http)
    table("CMS Platform", cms)
    table("CRM / Booking", crm)
    table("CRM Opportunity Tier", ctier)
    table("Floor Planner Opportunity Tier", ftier)

    print("\n== Overall Verdict ==")
    for k in VERDICT_ORDER:
        print("  %-45s %d" % (k, overall.pop(k, 0)))
    for k, v in overall.most_common():
        print("  %-45s %d [manual]" % (str(k)[:45], v))

    print("\n== Duplicate/identity flags: %d ==" % dup)
    print("\n== Top CRM prospects ==")
    for n, c in crm_leads[:20]:
        print("  %-40s %s" % (str(n)[:40], c))
    print("\n== Top floor-planner prospects ==")
    for n, e in floor_leads[:20]:
        print("  %-40s %s" % (str(n)[:40], e))
    print("\n== Manual verification (%d) ==" % len(manual))
    for n, s, e in manual[:40]:
        print("  %-35s status=%s %s" % (str(n)[:35], s, e))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("FATAL: %s" % e)
        sys.exit(1)
