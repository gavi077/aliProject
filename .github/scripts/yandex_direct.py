#!/usr/bin/env python3
"""Read-only Yandex Direct API v5 client. No third-party dependencies."""

import argparse
import csv
import io
import json
import os
import sys
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API = "https://api.direct.yandex.com/json/v501/"
FIELDS = {
    "campaigns": ["Id", "Name", "State", "Status", "Type"],
    "adgroups": ["Id", "Name", "CampaignId", "Status"],
    "ads": ["Id", "AdGroupId", "CampaignId", "State", "Status", "Type"],
    "keywords": ["Id", "Keyword", "AdGroupId", "CampaignId", "State", "Status"],
}


class DirectError(Exception):
    pass


def headers(json_request=True):
    token = os.environ.get("YANDEX_DIRECT_TOKEN")
    if not token:
        raise DirectError("YANDEX_DIRECT_TOKEN is missing")
    result = {"Authorization": "Bearer " + token, "Accept-Language": "ru"}
    if json_request:
        result["Content-Type"] = "application/json; charset=utf-8"
    else:
        result["Content-Type"] = "application/json; charset=utf-8"
        result["processingMode"] = "auto"
        result["returnMoneyInMicros"] = "false"
        result["skipReportHeader"] = "true"
        result["skipColumnHeader"] = "false"
        result["skipReportSummary"] = "true"
    login = os.environ.get("YANDEX_DIRECT_CLIENT_LOGIN")
    if login:
        result["Client-Login"] = login
    return result


def request(service, params):
    req = Request(API + service, data=json.dumps({"method": "get", "params": params}).encode(), headers=headers())
    try:
        with urlopen(req, timeout=30) as response:
            data = json.load(response)
    except HTTPError as exc:
        raise DirectError(f"Direct HTTP {exc.code} on {service}") from None
    except (URLError, TimeoutError) as exc:
        raise DirectError(f"Direct connection failed on {service}: {type(exc).__name__}") from None
    if "error" in data:
        error = data["error"]
        raise DirectError(f"Direct API error {error.get('error_code', 'unknown')} on {service}: "
                          f"{error.get('error_string', '')} {error.get('error_detail', '')}")
    return data["result"]


def list_items(service):
    if service not in FIELDS:
        raise DirectError("Unsupported service")
    campaign_ids = [None] if service == "campaigns" else [c["Id"] for c in list_items("campaigns")]
    items = []
    for index in range(0, len(campaign_ids), 100):
        batch = campaign_ids[index:index + 100]
        criteria = {} if service == "campaigns" else {"CampaignIds": batch}
        offset = 0
        while True:
            result = request(service, {"SelectionCriteria": criteria, "FieldNames": FIELDS[service],
                                       "Page": {"Limit": 1000, "Offset": offset}})
            key = "AdGroups" if service == "adgroups" else service.capitalize()
            items.extend(result.get(key, []))
            if "LimitedBy" not in result:
                break
            next_offset = result["LimitedBy"]
            if next_offset <= offset:
                raise DirectError("Invalid pagination offset")
            offset = next_offset
    return items


def statistics(start, end):
    params = {"params": {"SelectionCriteria": {"DateFrom": start, "DateTo": end},
                         "FieldNames": ["CampaignId", "Impressions", "Clicks", "Cost"],
                         "ReportName": "ALIProject connection check", "ReportType": "CAMPAIGN_PERFORMANCE_REPORT",
                         "DateRangeType": "CUSTOM_DATE", "Format": "TSV", "IncludeVAT": "YES"}}
    req = Request(API + "reports", data=json.dumps(params).encode(), headers=headers(False))
    try:
        with urlopen(req, timeout=60) as response:
            body = response.read().decode("utf-8-sig")
    except HTTPError as exc:
        raise DirectError(f"Direct report HTTP {exc.code}") from None
    except (URLError, TimeoutError) as exc:
        raise DirectError(f"Direct report connection failed: {type(exc).__name__}") from None
    rows = list(csv.DictReader(io.StringIO(body), delimiter="\t"))
    return rows


def main():
    parser = argparse.ArgumentParser(description="Read-only Yandex Direct API v5 client")
    parser.add_argument("action", choices=["check", "limits", "campaigns", "ads", "keywords", "adgroups", "statistics"])
    parser.add_argument("--from-date", default=(date.today() - timedelta(days=30)).isoformat())
    parser.add_argument("--to-date", default=date.today().isoformat())
    args = parser.parse_args()
    try:
        if args.action == "check":
            result = request("clients", {"FieldNames": ["Currency"]})
            print(json.dumps({"connected": True, "clients": len(result.get("Clients", []))}))
        elif args.action == "limits":
            clients = request("clients", {"FieldNames": ["Currency"]}).get("Clients", [])
            currencies = request("dictionaries", {"DictionaryNames": ["Currencies"]}).get("Currencies", [])
            print(json.dumps({"client_currencies": [c["Currency"] for c in clients],
                              "currencies": [c for c in currencies if c.get("Currency") in
                                             {a["Currency"] for a in clients}]}, ensure_ascii=False))
        elif args.action == "statistics":
            date.fromisoformat(args.from_date)
            date.fromisoformat(args.to_date)
            if args.from_date > args.to_date:
                raise DirectError("Invalid date range")
            print(json.dumps(statistics(args.from_date, args.to_date), ensure_ascii=False))
        else:
            print(json.dumps(list_items(args.action), ensure_ascii=False))
    except (DirectError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
