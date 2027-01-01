"""Загрузить подготовленную ЕПК в черновик через API Директа."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import json
import sys

from direct import CFG, OUT, api, check, get, prepare, require


def substitute(value, ids):
    if isinstance(value, dict):
        return {key: substitute(item, ids) for key, item in value.items()}
    if isinstance(value, list):
        return [substitute(item, ids) for item in value]
    if isinstance(value, str) and value.startswith("$"):
        return ids[value]
    return value


def mutate(service, method, params, count):
    result = api(service, method, params)[method.capitalize() + "Results"]
    errors = [f'{err.get("Code")}: {err.get("Message", "")} {err.get("Details", "")}'
              for item in result for err in item.get("Errors", [])]
    ids = [item["Id"] for item in result if "Id" in item]
    print(f"{service}.{method} · ID {ids}", flush=True)
    require(not errors and len(ids) == count,
            f"{service}.{method} не завершён. Коды ошибок: {', '.join(errors)}")
    return ids


def campaign_info(campaign_id):
    campaigns = get("campaigns", {"SelectionCriteria": {"Ids": [campaign_id]},
                                  "FieldNames": ["Id", "Name", "State", "Status", "Type"]})["Campaigns"]
    require(len(campaigns) == 1, "Не удалось подтвердить статус кампании")
    campaign = campaigns[0]
    require(campaign["Status"] == "DRAFT" and campaign["State"] in {"OFF", "SUSPENDED"},
            f"Остановлено перед следующим действием. Статусы: {campaign['State']}, {campaign['Status']}")
    return campaign


def upload():
    prepare()
    _, region_id = check()
    requests = json.loads((OUT / "requests.json").read_text(encoding="utf-8"))
    start = datetime.now(ZoneInfo("Europe/Moscow")).date() + timedelta(days=1)
    ids = {"$REGION_ID": region_id, "$START_DATE": start.isoformat()}

    def add(service):
        params = substitute(requests[service]["params"], ids)
        return mutate(service, "add", params, len(next(iter(params.values()))))

    campaign_id, = add("campaigns")
    ids["$CAMPAIGN_ID"] = campaign_id
    campaign_info(campaign_id)
    ids["$LINK_SET_ID"], = add("sitelinks")
    ids.update({f"$CALLOUT_{i}": ext for i, ext in enumerate(add("adextensions"))})
    groups = add("adgroups")
    ids.update({"$GROUP_" + group["tag"]: group_id
                for group, group_id in zip(CFG["groups"], groups, strict=True)})
    current = get("keywords", {"SelectionCriteria": {"AdGroupIds": groups},
                               "FieldNames": ["Id", "AdGroupId", "Keyword"]})["Keywords"]
    auto = {item["AdGroupId"]: item["Id"] for item in current
            if item["Keyword"] == "---autotargeting"}
    additions, updates = [], []
    for keyword in substitute(requests["keywords"]["params"]["Keywords"], ids):
        if keyword["Keyword"] == "---autotargeting" and keyword["AdGroupId"] in auto:
            updates.append({"Id": auto[keyword["AdGroupId"]],
                            "AutotargetingSettings": keyword["AutotargetingSettings"]})
        else:
            additions.append(keyword)
    if updates:
        mutate("keywords", "update", {"Keywords": updates}, len(updates))
    mutate("keywords", "add", {"Keywords": additions}, len(additions))
    ad_ids = add("ads")
    ads = get("ads", {"SelectionCriteria": {"Ids": ad_ids},
                      "FieldNames": ["Id", "Status", "State"]})["Ads"]
    require({ad["Id"] for ad in ads} == set(ad_ids) and all(ad["Status"] == "DRAFT" for ad in ads),
            "Не удалось подтвердить статус всех объявлений")
    campaign = campaign_info(campaign_id)
    print(f"Кампания {campaign_id}, состояние {campaign['State']}, статус {campaign['Status']}")


if __name__ == "__main__":
    if sys.argv[1:] != ["--draft"]:
        sys.exit("Укажите --draft для создания кампании без модерации.")
    try:
        upload()
    except (KeyError, OSError, ValueError) as exc:
        if isinstance(exc, ValueError):
            print(str(exc), file=sys.stderr)
        sys.exit("Загрузка остановлена. Сверьте выданные ID в Директе перед повтором.")
