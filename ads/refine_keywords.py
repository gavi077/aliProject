"""Narrow the existing stopped ALIProject draft to whole search phrases."""
import sys

from direct import CFG, api, get, require

CAMPAIGN_ID = 718253071
ORIGINAL = [
    "строительство нальчик", "строительство кбр",
    "строительная компания нальчик", "строительная компания кбр",
    "генподрядчик нальчик", "строительство зданий нальчик",
    "монолитное строительство нальчик",
    "строительство коммерческих объектов кбр",
]


def main():
    campaigns = get("campaigns", {"SelectionCriteria": {"Ids": [CAMPAIGN_ID]},
                                  "FieldNames": ["Id", "Name", "Status", "State"]})["Campaigns"]
    require(len(campaigns) == 1 and campaigns[0]["Name"] == CFG["name"] and
            campaigns[0]["Status"] == "DRAFT" and campaigns[0]["State"] == "OFF",
            "Разрешено менять только согласованный остановленный черновик")
    groups = get("adgroups", {"SelectionCriteria": {"CampaignIds": [CAMPAIGN_ID]},
                               "FieldNames": ["Id"]})["AdGroups"]
    require(len(groups) == 1, "Ожидалась одна группа")
    words = get("keywords", {"SelectionCriteria": {"CampaignIds": [CAMPAIGN_ID]},
                             "FieldNames": ["Id", "AdGroupId", "Keyword", "State"]})["Keywords"]
    require(len(words) == 9 and all(w["AdGroupId"] == groups[0]["Id"] for w in words),
            "Неожиданный состав ключевых фраз")
    desired = CFG["groups"][0]["keywords"]
    require(len(desired) == len(ORIGINAL) == 8, "Ожидалось восемь фраз")
    changes = []
    for before, after in zip(ORIGINAL, desired, strict=True):
        candidates = [w for w in words if w["Keyword"] in {before, after, after.replace("+в", "в")}]
        require(len(candidates) == 1, "Фраза отсутствует или дублируется: " + before)
        if candidates[0]["Keyword"] not in {after, after.replace("+в", "в")}:
            changes.append({"Id": candidates[0]["Id"], "Keyword": after})
    if changes:
        results = api("keywords", "update", {"Keywords": changes})["UpdateResults"]
        errors = [(r.get("Errors") or []) for r in results]
        require(len(results) == len(changes) and not any(errors),
                "Директ отклонил изменение ключей: " + str(errors))
    auto = [w for w in words if w["Keyword"] == "---autotargeting"]
    require(len(auto) == 1, "Не найден автотаргетинг")
    if auto[0]["State"] == "ON":
        results = api("keywords", "suspend", {"SelectionCriteria": {"Ids": [auto[0]["Id"]]}})["SuspendResults"]
        errors = results[0].get("Errors") if len(results) == 1 else None
        require(len(results) == 1 and (not errors or all(e.get("Code") == 8305 for e in errors)),
                "Неожиданная ошибка остановки автотаргетинга: " + str(results))
    verified = get("keywords", {"SelectionCriteria": {"CampaignIds": [CAMPAIGN_ID]},
                                "FieldNames": ["Id", "Keyword", "State"]})["Keywords"]
    require({w["Keyword"] for w in verified if w["Keyword"] != "---autotargeting"} ==
            {w.replace("+в", "в") for w in desired},
            "Не все фразы изменились")
    print("Фразы:", [w["Keyword"] for w in verified if w["Keyword"] != "---autotargeting"])
    print("Автотаргетинг:", next(w["State"] for w in verified if w["Keyword"] == "---autotargeting"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError) as exc:
        sys.exit(str(exc))
