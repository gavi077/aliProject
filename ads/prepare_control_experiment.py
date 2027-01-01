"""Configure the approved search test while the existing campaign stays suspended."""
import argparse
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from direct import CFG, api, get, link, require

CAMPAIGN_ID = 718253071
REGION_ID = 11013
KEYWORD = '"строительный контроль"'
TITLE = "Строительный контроль в Нальчике и КБР"
PLACEMENTS = dict.fromkeys(("ProductGallery", "DynamicPlaces", "Maps", "SearchOrganizationList"), "NO")
PLACEMENTS["SearchResults"] = "YES"
TARGET = {"CampaignIds": [CAMPAIGN_ID]}


def action(service, method, params, count):
    results = api(service, method, params)[method.capitalize() + "Results"]
    failures = [item["Errors"] for item in results if item.get("Errors")]
    require(len(results) == count and not failures, f"{service}.{method}: {failures}")


def campaign():
    result = get("campaigns", {"SelectionCriteria": {"Ids": [CAMPAIGN_ID]},
        "FieldNames": ["Id", "Name", "State", "Status"],
        "UnifiedCampaignFieldNames": ["BiddingStrategy"],
        "UnifiedCampaignSearchStrategyPlacementTypesFieldNames": list(PLACEMENTS)})["Campaigns"]
    require(len(result) == 1 and result[0]["Name"] == CFG["name"] and result[0]["State"] == "SUSPENDED",
            "Ожидалась существующая остановленная кампания ALIProject")
    return result[0]["UnifiedCampaign"]["BiddingStrategy"]


def keywords():
    return get("keywords", {"SelectionCriteria": TARGET,
        "FieldNames": ["Id", "Keyword", "State"],
        "AutotargetingSettingsCategoriesFieldNames": ["Exact", "Narrow", "Alternative", "Accessory", "Broader"]})["Keywords"]


def ads():
    return get("ads", {"SelectionCriteria": TARGET, "FieldNames": ["Id", "State", "Status"],
        "TextAdFieldNames": ["Title", "Text", "Href", "SitelinkSetId", "AdExtensions"]})["Ads"]


def suspend(service, ids):
    if ids:
        action(service, "suspend", {"SelectionCriteria": {"Ids": ids}}, len(ids))


def main(start):
    require(start > datetime.now(ZoneInfo("Europe/Moscow")).date(), "Период должен начаться в будущем")
    groups = get("adgroups", {"SelectionCriteria": TARGET, "FieldNames": ["Id", "RegionIds"]})["AdGroups"]
    require(len(groups) == 1 and groups[0]["RegionIds"] == [REGION_ID], "Неожиданная география")
    group = groups[0]["Id"]
    words = keywords()
    auto = next(w for w in words if w["Keyword"] == "---autotargeting")
    cats = auto["AutotargetingSettings"]["Categories"]
    require({name for name, flag in cats.items() if flag == "YES"} == {"Exact"},
            "Обязательный автотаргетинг должен быть ограничен целевыми запросами")
    previous_ads = ads()
    require(len(previous_ads) in {2, 3}, "Неожиданный состав объявлений")

    budget = {"SpendLimit": 300_000_000, "StartDate": start.isoformat(),
              "EndDate": (start + timedelta(days=5)).isoformat(), "AutoContinue": "NO"}
    search = {"BiddingStrategyType": "WB_MAXIMUM_CLICKS", "PlacementTypes": PLACEMENTS,
              "WbMaximumClicks": {"BidCeiling": 10_000_000, "CustomPeriodBudget": budget}}
    strategy = {"Search": search, "Network": {"BiddingStrategyType": "SERVING_OFF"}}
    current = campaign()["Search"].get("WbMaximumClicks", {})
    if current.get("BidCeiling") != 10_000_000 or current.get("CustomPeriodBudget") != budget:
        action("campaigns", "update", {"Campaigns": [{"Id": CAMPAIGN_ID,
            "UnifiedCampaign": {"BiddingStrategy": strategy}}]}, 1)
    updated = campaign()
    actual_search = updated["Search"]
    actual_budget = actual_search.get("WbMaximumClicks", {})
    places = actual_search.get("PlacementTypes", {})
    require(actual_search["BiddingStrategyType"] == "WB_MAXIMUM_CLICKS" and
            updated["Network"]["BiddingStrategyType"] == "SERVING_OFF" and
            actual_budget.get("BidCeiling") == 10_000_000 and
            actual_budget.get("CustomPeriodBudget") == budget and
            all(places.get(key) == value for key, value in PLACEMENTS.items() if key != "DynamicPlaces") and
            places.get("DynamicPlaces", "NO") == "NO", "Директ не подтвердил защитные настройки: " + str(updated))
    print("budget_verified", json.dumps(updated, ensure_ascii=False), flush=True)

    if not any(w["Keyword"] == KEYWORD for w in words):
        action("keywords", "add", {"Keywords": [{"AdGroupId": group, "Keyword": KEYWORD}]}, 1)
    if not any(a["TextAd"]["Title"] == TITLE for a in previous_ads):
        base = previous_ads[0]["TextAd"]
        ad = {"Title": TITLE, "Text": "Проверим качество и скрытые работы. Обсудим строительный контроль объекта.",
              "Href": link("/?service=supervision", "control"), "DisplayUrlPath": "Стройконтроль", "Mobile": "NO",
              "SitelinkSetId": base["SitelinkSetId"],
              "AdExtensionIds": [item["AdExtensionId"] for item in base["AdExtensions"]]}
        action("ads", "add", {"Ads": [{"AdGroupId": group, "TextAd": ad}]}, 1)
    suspend("keywords", [w["Id"] for w in words if w["Keyword"] not in {KEYWORD, "---autotargeting"}
                         and w["State"] != "SUSPENDED"])
    suspend("ads", [a["Id"] for a in previous_ads if a["TextAd"]["Title"] != TITLE and a["State"] != "SUSPENDED"])

    verified_words = [w["Keyword"] for w in keywords() if w["State"] == "ON"]
    require(sorted(verified_words) == sorted([KEYWORD, "---autotargeting"]),
            "Не удалось подтвердить набор активных фраз")
    verified_ads = ads()
    draft = [a for a in verified_ads if a["TextAd"]["Title"] == TITLE]
    require(len(draft) == 1 and draft[0]["Status"] == "DRAFT" and
            all(a["State"] == "SUSPENDED" for a in verified_ads if a["Id"] != draft[0]["Id"]),
            "Не удалось подтвердить, что прежние объявления остановлены, а новое осталось черновиком")
    campaign()
    print("prepared", json.dumps({"campaign": CAMPAIGN_ID, "state": "SUSPENDED", "words": verified_words,
                                  "draft_ad": draft[0]["Id"], "title": TITLE, "budget": budget}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("start", type=date.fromisoformat)
    try:
        main(parser.parse_args().start)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
