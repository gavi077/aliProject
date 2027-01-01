"""One-time safety correction for the stopped ALIProject test draft."""
import sys
from direct import api, get, require

CAMPAIGN_ID = 718253071
LIMIT = 300000000


def current():
    items = get("campaigns", {"SelectionCriteria": {"Ids": [CAMPAIGN_ID]},
                              "FieldNames": ["Id", "Name", "State", "Status"],
                              "UnifiedCampaignFieldNames": ["BiddingStrategy"]})["Campaigns"]
    require(len(items) == 1, "Кампания не найдена")
    c = items[0]
    require(c["State"] == "OFF" and c["Status"] == "DRAFT" and
            c["Name"] == "ALIProject | Тест 300 | Строительство Нальчик КБР | Поиск",
            "Кампания изменилась; обновление остановлено")
    return c


try:
    before = current()
    if before["UnifiedCampaign"]["BiddingStrategy"]["Search"]["HighestPosition"]["WeeklySpendLimit"] != LIMIT:
        result = api("campaigns", "update", {"Campaigns": [{"Id": CAMPAIGN_ID,
                    "UnifiedCampaign": {"BiddingStrategy": {"Search": {
                        "HighestPosition": {"WeeklySpendLimit": LIMIT}}}}}]})
        item, = result["UpdateResults"]
        require(not item.get("Errors") and item.get("Id") == CAMPAIGN_ID,
                "Ошибка обновления: " + str(item.get("Errors", [])))
    after = current()
    require(after["UnifiedCampaign"]["BiddingStrategy"]["Search"]["HighestPosition"]["WeeklySpendLimit"] == LIMIT,
            "Недельный лимит не подтверждён")
    print(f"{CAMPAIGN_ID}: OFF / DRAFT, weekly limit 300 RUB verified")
except (KeyError, ValueError) as exc:
    sys.exit(str(exc))
