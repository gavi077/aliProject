"""ALIProject. Offline campaign builder and read-only Yandex Direct v501 checks."""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CFG = json.loads(Path("construction.json").read_text(encoding="utf-8"))
OUT = Path("draft")


def require(test, message):
    if not test:
        raise ValueError(message)


def link(path, tag):
    host, loc = urlsplit(CFG["origin"]), urlsplit(path)
    require(host.scheme == "https" and host.hostname == host.netloc and
            not (host.path or host.query or host.fragment), "Проверьте origin")
    require(not loc.scheme and not loc.netloc and path.startswith("/") and
            not path.startswith("//"), "Ожидается локальный путь")
    tracking = ("utm_source=yandex&utm_medium=cpc&utm_campaign={campaign_id}"
                "&utm_content={ad_id}&utm_term={keyword}")
    query = "&".join(filter(None, (loc.query, tracking)))
    return urlunsplit(("https", host.netloc, loc.path, query, loc.fragment))


def creative(lines, maximum, size, word_max):
    require(1 <= len(lines) <= maximum and len(lines) == len(set(lines)), "Проверьте число вариантов")
    for line in lines:
        require(0 < len(line.strip()) <= size and all(len(w) <= word_max for w in line.split()),
                "Проверьте текст объявления: " + line)
    return lines


def prepare():
    require(CFG["status"] == "LOCAL_DRAFT" and CFG["origin"] == "https://aliproject.ru",
            "Проверьте согласованный домен и статус")
    require(0 < CFG["bid_rub"] <= CFG["max_bid_rub"] == 15,
            "Ставка превышает согласованный предел 15 ₽")
    groups, phrases, ads, seen = [], [], [], set()
    # Placeholder strings are replaced by numeric IDs and budgets only after approval.
    search = {"BiddingStrategyType": "HIGHEST_POSITION",
              "PlacementTypes": {"SearchResults": "YES", "ProductGallery": "NO",
                                 "Maps": "NO", "SearchOrganizationList": "NO"}}
    schedule = [",".join([str(day)] + ["100" if 8 <= hour < 20 else "0"
                                        for hour in range(24)]) for day in range(1, 8)]
    campaign = {"Name": CFG["name"], "StartDate": "$START_DATE",
                "TimeZone": "Europe/Moscow", "NegativeKeywords": {"Items": CFG["negative"]},
                "DailyBudget": {"Amount": CFG["daily_rub"] * 1000000, "Mode": "STANDARD"},
                "TimeTargeting": {"Schedule": {"Items": schedule},
                                  "ConsiderWorkingWeekends": "NO",
                                  "HolidaysSchedule": {"SuspendOnHolidays": "YES"}},
                "UnifiedCampaign": {
                    "BiddingStrategy": {"Search": search, "Network": {"BiddingStrategyType": "SERVING_OFF"}},
                    "Settings": [{"Option": option, "Value": value} for option, value in
                                 [("ADD_METRICA_TAG", "YES"), ("ENABLE_SITE_MONITORING", "YES"),
                                  ("ALTERNATIVE_TEXTS_ENABLED", "NO")]],
                    "CounterIds": {"Items": [CFG["counter"]]}}}
    links = [{"Title": name, "Description": desc, "Href": link(path, f"link{i}")}
             for i, (name, path, desc) in enumerate(CFG["links"], 1)]
    require(all(len(v["Title"]) <= 30 and len(v["Description"]) <= 60 for v in links),
            "Проверьте быстрые ссылки")
    report = ["# ALIProject · Поиск Яндекса · Нальчик и КБР", "",
              "Локальный черновик для поиска Яндекса. Показы не запущены.",
              "РСЯ отключена. Регион включает Нальчик. Дневной бюджет 300 ₽; баланс не считать жёстким ограничением расходов.",
              "Стратегия HIGHEST_POSITION, ручные ставки потребуется настроить после оценки аукциона.",
              "Ключи ограничены кавычками. Обязательный автотаргетинг ограничен целевой категорией.",
              "", f"## Яндекс Метрика · счётчик {CFG['counter']}", "",
              "Счётчик указан в шаблоне ЕПК. Привязку и числовые ID целей надо проверить после входа. Клики — вспомогательные цели.",
              "", *[f"- `{k}` — {v}" for k,v in CFG["goals"].items()],
              "", "## Общие минус-фразы", "", ", ".join(CFG["negative"])]
    report += ["", "## Уточнения", "", *CFG["callouts"], "", "Перед запуском проверьте расширенный геотаргетинг и дневной бюджет."]
    extensions = [{"Callout": {"CalloutText": t}} for t in creative(CFG["callouts"], 4, 25, 23)]
    for g in CFG["groups"]:
        group_id = "$GROUP_" + g["tag"]
        groups.append({"Name": g["name"], "CampaignId": "$CAMPAIGN_ID", "RegionIds": ["$REGION_ID"],
                       "UnifiedAdGroup": {"OfferRetargeting": "NO"}})
        phrases.append({"AdGroupId": group_id, "Keyword": "---autotargeting", "AutotargetingSettings": {
            "Categories": {"Exact": "YES", "Narrow": "NO", "Alternative": "NO", "Accessory": "NO", "Broader": "NO"},
            "BrandOptions": {"WithoutBrands": "YES", "WithAdvertiserBrand": "YES", "WithCompetitorsBrand": "NO"}}})
        for phrase in g["keywords"]:
            require(0 < len(phrase.split()) <= 7 and phrase.casefold() not in seen, "Проверьте ключ: " + phrase)
            seen.add(phrase.casefold())
            phrases.append({"AdGroupId": group_id, "Keyword": phrase, "Bid": CFG["bid_rub"] * 1000000,
                            "StrategyPriority": g["priority"]})
        report += ["", "## " + g["name"], "", "Ключевые фразы · " + g["priority"], "", *["- " + k for k in g["keywords"]]]
        for title, second, body, slug in g["ads"]:
            creative([second], 1, 30, 22)
            ad = {"Title": creative([title], 1, 56, 22)[0],
                  "Title2": creative([second], 1, 30, 22)[0],
                  "Text": creative([body], 1, 81, 23)[0], "Mobile": "NO",
                  "Href": link(g["landing"], g["tag"]), "DisplayUrlPath": slug,
                  "AdExtensionIds": [f"$CALLOUT_{i}" for i in range(len(extensions))],
                  "SitelinkSetId": "$LINK_SET_ID"}
            ads.append({"AdGroupId": group_id, "TextAd": ad})
            report += ["", "### " + title, "", second, "", body, "", "aliproject.ru/" + slug, "", ad["Href"]]
    report += ["", "## Быстрые ссылки", "",
               *[f'- {item["Title"]} — `{item["Href"]}`' for item in links], "",
               "## Перед показами", "", "Проверить доступ Директа к счётчику, передачу yclid и UTM, события связи и заявки. Клик по мессенджеру учитывать отдельно от полученной заявки.",
               "Согласовать период и лимит с налогами. Проверить географию в кабинете.",
               "При переносе согласовать новый домен, обновить ограничение и origin, пересобрать ссылки в объявлениях и быстрых ссылках. Сохранить параметры при редиректе и проверить Метрику."]
    templates = {k.lower() if k != "SitelinksSets" else "sitelinks": {"method": "add", "params": {k: v}}
                 for k, v in [("Campaigns", [campaign]), ("SitelinksSets", [{"Sitelinks": links}]),
                              ("AdExtensions", extensions), ("AdGroups", groups), ("Keywords", phrases), ("Ads", ads)]}
    OUT.mkdir(exist_ok=True)
    (OUT/"requests.json").write_text(json.dumps(templates, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT/"campaign.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Групп {len(groups)}, ключей {len(seen)}, объявлений {len(ads)}, быстрых ссылок {len(links)}. Локально.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(service, method, params):
    require(method in {"get", "add", "update", "suspend", "set", "moderate", "resume"}, "Недопустимая операция")
    token = os.environ.get("YANDEX_DIRECT_TOKEN")
    require(token, "Не подключён HTTP-секрет YANDEX_DIRECT_TOKEN для api.direct.yandex.com")
    headers = {"Authorization": "Bearer " + token, "Accept-Language": "ru",
               "Content-Type": "application/json; charset=utf-8"}
    if os.getenv("YANDEX_DIRECT_CLIENT_LOGIN"):
        headers["Client-Login"] = os.environ["YANDEX_DIRECT_CLIENT_LOGIN"]
    request = Request("https://api.direct.yandex.com/json/v501/" + service,
                      data=json.dumps({"method": method, "params": params}).encode(), headers=headers)
    with build_opener(NoRedirect).open(request, timeout=25) as response:
        body = json.load(response)
    if "error" in body:
        error = body["error"]
        detail = str(error.get("error_detail", "")).replace(token, "[REDACTED]")
        raise ValueError(f'Ошибка Директа {service}.{method} {error.get("error_code")}: {detail[:500]}')
    return body["result"]


def get(service, params):
    return api(service, "get", params)


def check():
    accounts = get("clients", {"FieldNames": ["ClientId", "Currency", "Type", "Login"]})["Clients"]
    require(len(accounts) == 1 and accounts[0]["Currency"] == "RUB", "Уточните рекламодателя и валюту")
    regions = get("dictionaries", {"DictionaryNames": ["GeoRegions"]})["GeoRegions"]
    matches = [r for r in regions if r["GeoRegionName"] in {CFG["region"], "Кабардино-Балкария"}]
    require(len(matches) == 1 and matches[0]["GeoRegionId"] > 0, "Проверьте регион по справочнику")
    print("Доступ подтверждён. Регион", matches[0]["GeoRegionName"], matches[0]["GeoRegionId"])
    offset = 0
    while True:
        page = get("campaigns", {"SelectionCriteria": {}, "FieldNames": ["Name", "State"],
                                 "Page": {"Limit": 1000, "Offset": offset}})
        require(not any(c["Name"] == CFG["name"] for c in page["Campaigns"]), "Кампания уже существует")
        if "LimitedBy" not in page:
            break
        require(page["LimitedBy"] > offset, "Неполная выборка кампаний")
        offset = page["LimitedBy"]
    print("Совпадений по полному имени нет. Данные в Директе не менялись.")
    return accounts[0], matches[0]["GeoRegionId"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "check"])
    try:
        {"prepare": prepare, "check": check}[parser.parse_args().action]()
    except (ValueError, KeyError, URLError, TimeoutError) as exc:
        sys.exit(str(exc) if isinstance(exc, ValueError) else "Проверьте сеть и формат ответа API")
