#!/usr/bin/env python3
"""Read-only campaign spend and actual search queries from Yandex Direct Reports."""
import argparse
import csv
import io
import json
import re
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from yandex_direct import API, DirectError, headers


def report(cid, start, end, report_type, fields):
    params = {"params": {
        "SelectionCriteria": {"DateFrom": start, "DateTo": end,
                              "Filter": [{"Field": "CampaignId", "Operator": "EQUALS", "Values": [str(cid)]}]},
        "FieldNames": fields, "ReportName": f"ALIProject {report_type} {start} {end}",
        "ReportType": report_type, "DateRangeType": "CUSTOM_DATE", "Format": "TSV", "IncludeVAT": "YES"}}
    req = Request(API + "reports", data=json.dumps(params).encode(), headers=headers(False))
    try:
        with urlopen(req, timeout=60) as response:
            return list(csv.DictReader(io.StringIO(response.read().decode("utf-8-sig")), delimiter="\t"))
    except HTTPError as exc:
        raise DirectError(f"Direct Reports HTTP {exc.code}; retry the workflow later") from None
    except (URLError, TimeoutError) as exc:
        raise DirectError(f"Direct Reports unavailable: {type(exc).__name__}") from None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign-id", type=int, default=718253071)
    parser.add_argument("--from-date", default=(date.today() - timedelta(days=7)).isoformat())
    parser.add_argument("--to-date", default=date.today().isoformat())
    args = parser.parse_args()
    date.fromisoformat(args.from_date)
    date.fromisoformat(args.to_date)
    if args.from_date > args.to_date:
        raise DirectError("Invalid date range")
    totals = report(args.campaign_id, args.from_date, args.to_date,
                    "CAMPAIGN_PERFORMANCE_REPORT", ["CampaignId", "Impressions", "Clicks", "Ctr", "Cost"])
    queries = report(args.campaign_id, args.from_date, args.to_date,
                     "SEARCH_QUERY_PERFORMANCE_REPORT", ["CampaignId", "Query", "Impressions", "Clicks", "Ctr", "Cost"])
    # Workflow logs are public. Only print user-approved terms; keep other queries private.
    approved = {
        "строительство в нальчике", "строительство кбр", "строительная компания нальчик",
        "строительная компания кбр", "генподрядчик нальчик", "строительство зданий нальчик",
        "строительство многоквартирных домов нальчик",
        "строительство многоквартирных домов кбр",
    }
    safe = [r for r in queries if re.sub(r"\s+", " ", r.get("Query", "").casefold().strip()) in approved]
    print(json.dumps({"campaign_id": args.campaign_id, "from": args.from_date, "to": args.to_date,
                      "totals": totals, "approved_search_queries": safe,
                      "other_search_query_rows": len(queries) - len(safe)}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (DirectError, ValueError) as exc:
        raise SystemExit(str(exc))
