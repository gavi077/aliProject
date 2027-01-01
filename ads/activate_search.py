"""Submit the approved 300 RUB/day search test for moderation and enable it."""
import sys

from direct import CFG, api, get, require

CID = 718253071
MAX_DAILY = 300_000_000
SEARCH_BID = 250_000_000


def action(service, method, params, expected):
    result = api(service, method, params)[method.capitalize() + "Results"]
    errors = [e for item in result for e in item.get("Errors", [])]
    require(len(result) == expected and not errors, f"{service}.{method} failed: {errors}")


def snapshot():
    campaigns = get("campaigns", {"SelectionCriteria": {"Ids": [CID]},
                                  "FieldNames": ["Id", "Name", "Status", "State", "DailyBudget"],
                                  "UnifiedCampaignFieldNames": ["BiddingStrategy"]})["Campaigns"]
    require(len(campaigns) == 1, "Campaign not found")
    c = campaigns[0]
    require(c["Name"] == CFG["name"] and c["DailyBudget"]["Amount"] == MAX_DAILY,
            "Unexpected campaign or daily budget")
    strategy = c["UnifiedCampaign"]["BiddingStrategy"]
    require(strategy["Search"]["BiddingStrategyType"] == "HIGHEST_POSITION" and
            strategy["Network"]["BiddingStrategyType"] == "SERVING_OFF", "Search-only preflight failed")
    words = get("keywords", {"SelectionCriteria": {"CampaignIds": [CID]},
                             "FieldNames": ["Id", "Keyword", "State"]})["Keywords"]
    desired = {p.replace("+в", "в") for p in CFG["groups"][0]["keywords"]}
    human = [w for w in words if w["Keyword"] != "---autotargeting"]
    require(len(human) == 8 and {w["Keyword"] for w in human} == desired,
            "Whole-phrase keyword preflight failed")
    ads = get("ads", {"SelectionCriteria": {"CampaignIds": [CID]},
                      "FieldNames": ["Id", "State", "Status", "Type"],
                      "TextAdFieldNames": ["Title", "Title2", "Href", "Text", "SitelinkSetId", "AdExtensions"]})["Ads"]
    require(len(ads) == 2 and all(a["Type"] == "TEXT_AD" and
            a["TextAd"]["Href"].startswith("https://aliproject.ru/") and
            a["TextAd"].get("SitelinkSetId") and len(a["TextAd"].get("AdExtensions", [])) == 4 for a in ads),
            "Ad destination or extension preflight failed")
    return c, human, ads


def main():
    c, human, ads = snapshot()
    require(c["State"] == "OFF" and c["Status"] == "DRAFT" and
            all(a["Status"] == "DRAFT" for a in ads), "Only stopped drafts can be activated")
    changes = []
    for ad, creative in zip(sorted(ads, key=lambda a: a["Id"]), CFG["groups"][0]["ads"], strict=True):
        require(ad["TextAd"]["Title"] == creative[0], "Ad order changed")
        if ad["TextAd"].get("Title2") != creative[1]:
            changes.append({"Id": ad["Id"], "TextAd": {"Title2": creative[1]}})
    if changes:
        action("ads", "update", {"Ads": changes}, len(changes))
        _, _, ads = snapshot()
        require(all(a["TextAd"].get("Title2") == creative[1]
                    for a, creative in zip(sorted(ads, key=lambda a: a["Id"]),
                                           CFG["groups"][0]["ads"], strict=True)),
                "Second headlines were not saved")
    action("keywordbids", "set", {"KeywordBids": [
        {"KeywordId": w["Id"], "SearchBid": SEARCH_BID} for w in human]}, len(human))
    action("ads", "moderate", {"SelectionCriteria": {"Ids": [a["Id"] for a in ads]}}, len(ads))
    print("Ads submitted for moderation; search bids capped at 250 RUB")
    action("ads", "resume", {"SelectionCriteria": {"Ids": [a["Id"] for a in ads]}}, len(ads))
    action("campaigns", "resume", {"SelectionCriteria": {"Ids": [CID]}}, 1)
    c, _, ads = snapshot()
    print("Campaign", CID, "status", c["Status"], "state", c["State"],
          "ads", [(a["Id"], a["Status"], a["State"]) for a in ads])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError) as exc:
        sys.exit(str(exc))
