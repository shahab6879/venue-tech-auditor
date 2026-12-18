import argparse
import csv
import json
import re
import sys
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from openpyxl import load_workbook

from signatures import ANALYTICS, CMS_SIGS, FLOOR_PLANNERS, GENERAL_CRM, WEDDING_CRM


SIGNATURE_GROUPS = {
    "CMS": CMS_SIGS,
    "CRM or booking": WEDDING_CRM + GENERAL_CRM,
    "Analytics": ANALYTICS,
    "Floor planning": FLOOR_PLANNERS,
    "Infrastructure": [
        ("Cloudflare", r"^cf-ray:|^server: cloudflare$"),
        ("Vercel", r"^x-vercel-id:|^server: vercel$"),
        ("nginx", r"^server: nginx\b"),
        ("Apache", r"^server: apache\b"),
    ],
}


def detect(html, headers):
    soup = BeautifulSoup(html, "html.parser")
    sources = [
        ("Response header", "\n".join(f"{key}: {value}" for key, value in headers.items())),
        ("Generator meta tag", "\n".join(
            tag.get("content", "") for tag in soup.find_all("meta", attrs={"name": "generator"})
        )),
        ("Page resource", "\n".join(
            tag.get("src") or tag.get("href") or ""
            for tag in soup.find_all(["script", "iframe", "link", "img"])
        )),
        ("Page link", "\n".join(tag.get("href", "") for tag in soup.find_all("a", href=True))),
        ("HTML", html),
    ]
    findings = []
    for category, signatures in SIGNATURE_GROUPS.items():
        for name, pattern in signatures:
            for source, value in sources:
                if category == "CMS" and source == "Generator meta tag":
                    pattern_to_use = f"(?:{pattern})|(?:{re.escape(name)})"
                else:
                    pattern_to_use = pattern
                match = re.search(pattern_to_use, value, re.IGNORECASE | re.MULTILINE)
                if match:
                    findings.append({
                        "technology": name,
                        "category": category,
                        "source": source,
                        "signal": match.group(0)[:120],
                    })
                    break
    return findings


def scan(url):
    result = {"url": url, "final_url": None, "http_status": None, "detections": [], "error": None}
    try:
        normalized = url if "://" in url else "https://" + url
        parsed = urlsplit(normalized)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
            raise ValueError("Enter an HTTP or HTTPS website URL without credentials.")
        with requests.get(
            normalized, timeout=(5, 12), stream=True, headers={"User-Agent": "VenueTechAuditor/1.0"}
        ) as response:
            result.update(final_url=response.url, http_status=response.status_code)
            response.raise_for_status()
            limit = 2_000_000
            content = bytearray()
            if "html" in response.headers.get("Content-Type", "text/html").lower():
                for chunk in response.iter_content(chunk_size=65536):
                    content.extend(chunk[:limit - len(content)])
                    if len(content) >= limit:
                        break
            html = content.decode(response.encoding or "utf-8", errors="replace")
            result["detections"] = detect(html, response.headers)
    except (requests.RequestException, ValueError, LookupError) as error:
        result["error"] = str(error)
    return result


def batch(args):
    workbook = load_workbook(args.workbook, read_only=True, data_only=True)
    try:
        sheet = workbook[args.sheet] if args.sheet else workbook.active
        rows = sheet.iter_rows(values_only=True)
        headers = [str(value or "").strip().casefold() for value in next(rows, ())]
        column = args.column.strip().casefold()
        if headers.count(column) != 1:
            raise ValueError(f"Expected one {args.column!r} column on {sheet.title!r}.")
        index = headers.index(column)
        cache = {}
        with open(args.output, "x", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["Sheet row", "Website", "Final URL", "HTTP status", "Technologies", "Evidence (JSON)", "Error"])
            for row_number, row in enumerate(rows, start=2):
                url = str(row[index] or "").strip()
                if not url:
                    continue
                if url not in cache:
                    cache[url] = scan(url)
                result = cache[url]
                names = dict.fromkeys(hit["technology"] for hit in result["detections"])
                # Protect untrusted text when the CSV is opened in a spreadsheet.
                values = [url, result["final_url"], result["http_status"], ", ".join(names),
                          json.dumps(result["detections"], ensure_ascii=False), result["error"]]
                writer.writerow([row_number, *[
                    "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
                    for value in values
                ]])
    finally:
        workbook.close()
    print(f"Saved {args.output}")


def main():
    parser = argparse.ArgumentParser(description="Detect technologies from public website responses.")
    commands = parser.add_subparsers(dest="command", required=True)
    single = commands.add_parser("scan", help="Scan one website and print JSON")
    single.add_argument("url")
    multiple = commands.add_parser("batch", help="Read website URLs from Excel and write a CSV")
    multiple.add_argument("workbook")
    multiple.add_argument("output")
    multiple.add_argument("--sheet")
    multiple.add_argument("--column", default="website")
    args = parser.parse_args()
    if args.command == "scan":
        result = scan(args.url)
        print(json.dumps(result, indent=2))
        return int(result["error"] is not None)
    try:
        batch(args)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
