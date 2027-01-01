#!/usr/bin/env python3
"""Read-only campaign inspection and auction estimates."""
import argparse
import json
from yandex_direct import request, DirectError


def main():
    p = argparse.ArgumentParser()
    p.add_argument("campaign_id", type=int)
    args = p.parse_args()
    cid = args.campaign_id
    result = request("campaigns", {
        "SelectionCriteria": {"Ids": [cid]},
        "FieldNames": ["Id", "Name", "State", "Status", "Type", "DailyBudget", "TimeTargeting", "NegativeKeywords"],
        "UnifiedCampaignFieldNames": ["CounterIds", "BiddingStrategy"],
    })
    items = result.get("Campaigns", [])
    if len(items) != 1:
        raise DirectError("Campaign not found")
    c = items[0]
    print("campaign", json.dumps(c, ensure_ascii=False))
    groups = request("adgroups", {"SelectionCriteria": {"CampaignIds": [cid]},
                                  "FieldNames": ["Id", "Name", "CampaignId", "RegionIds"]}).get("AdGroups", [])
    print("groups", json.dumps(groups, ensure_ascii=False))
    words = request("keywords", {"SelectionCriteria": {"CampaignIds": [cid]},
                                  "FieldNames": ["Id", "Keyword", "AdGroupId", "CampaignId", "State"]}).get("Keywords", [])
    print("keywords", json.dumps(words, ensure_ascii=False))
    try:
        ads = request("ads", {"SelectionCriteria": {"CampaignIds": [cid]},
                              "FieldNames": ["Id", "AdGroupId", "CampaignId", "State", "Status", "Type"],
                              "TextAdFieldNames": ["Title", "Title2", "Text", "Href", "SitelinkSetId", "AdExtensions"]}).get("Ads", [])
        print("ads", json.dumps(ads, ensure_ascii=False))
    except DirectError as exc:
        print("ads_details_unavailable", str(exc))
    try:
        bids = request("keywordbids", {"SelectionCriteria": {"CampaignIds": [cid]},
                                       "FieldNames": ["KeywordId", "CampaignId"],
                                       "SearchFieldNames": ["Bid", "AuctionBids"]}).get("KeywordBids", [])
        print("auction_bids_summary", json.dumps([{"KeywordId": b["KeywordId"], "Bid": b.get("Search", {}).get("Bid"),
            "Minimum": min((x for x in (b.get("Search", {}).get("AuctionBids") or {}).get("AuctionBidItems", [])),
                           key=lambda x: x["Bid"], default=None),
            "Traffic100": next((x for x in (b.get("Search", {}).get("AuctionBids") or {}).get("AuctionBidItems", [])
                                if x.get("TrafficVolume") == 100), None)} for b in bids], ensure_ascii=False))
    except DirectError as exc:
        print("auction_bids_unavailable", str(exc))


if __name__ == "__main__":
    try:
        main()
    except DirectError as exc:
        raise SystemExit(str(exc))
