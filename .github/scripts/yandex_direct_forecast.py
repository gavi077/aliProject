"""Research search bids and monthly estimates without changing campaigns."""
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from yandex_direct import request

PHRASES = (
    "строительство в нальчике", "строительство кбр", "строительная компания нальчик",
    "строительная компания кбр", "генподрядчик нальчик", "строительство зданий нальчик",
    "строительство многоквартирных домов нальчик", "строительство многоквартирных домов кбр",
    "генподряд строительство кбр", "генподрядчик многоквартирных домов кбр",
    "строительство коммерческих объектов нальчик", "строительство коммерческих зданий кбр",
    "строительство административных зданий кбр", "строительство офисного здания нальчик",
    "строительство торгового здания нальчик", "строительство промышленных зданий кбр",
    "монолитное строительство нальчик", "монолитные работы кбр",
    "подрядчик монолитных работ нальчик", "монолитный каркас здания кбр",
    "устройство монолитных перекрытий нальчик", "монолитный фундамент коммерческого здания кбр",
    "строительство подземного паркинга кбр", "инженерные сети многоквартирного дома кбр",
    "монтаж инженерных сетей коммерческих объектов нальчик", "проектирование зданий нальчик",
    "проектирование многоквартирных домов кбр", "проектирование коммерческих зданий кбр",
    "проектирование инженерных систем кбр", "проектирование наружных сетей нальчик",
    "строительный контроль нальчик", "строительный контроль кбр",
    "технический надзор нальчик", "технадзор строительства кбр",
    "технический заказчик нальчик", "строительный контроль многоквартирного дома кбр",
    "контроль скрытых работ нальчик", "аудит проектно сметной документации кбр",
    "проверка строительной сметы нальчик", "приемка монолитных работ кбр",
    "строительная компания", "строительство зданий", "услуги генподрядчика",
    "генподряд в строительстве", "генподрядчик строительства",
    "строительство многоквартирных домов", "строительство коммерческих объектов",
    "строительство коммерческих зданий", "строительство промышленных зданий",
    "монолитное строительство", "монолитные работы", "подрядчик монолитных работ",
    "устройство монолитных перекрытий", "строительство подземного паркинга",
    "монтаж инженерных сетей", "проектирование зданий", "проектирование коммерческих зданий",
    "проектирование многоквартирных домов", "проектирование инженерных систем",
    "строительный контроль", "технадзор строительства", "технический заказчик",
    "аудит проектно сметной документации", "проверка строительной сметы",
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def legacy(method, param=None):
    body = {"method": method, "token": os.environ["YANDEX_DIRECT_TOKEN"], "locale": "ru"}
    if param is not None:
        body["param"] = param
    live = "live/" if method in {"CreateNewForecast", "GetForecast"} else ""
    req = Request(f"https://api.direct.yandex.ru/{live}v4/json/",
                  data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                  headers={"Content-Type": "application/json; charset=UTF-8"})
    try:
        with build_opener(NoRedirect).open(req, timeout=25) as response:
            result = json.load(response)
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"{method}: {type(exc).__name__} {getattr(exc, 'code', '')}") from None
    if "error_code" in result or "error" in result:
        error = result.get("error", result)
        message = str(error.get("error_detail", "")).replace(body["token"], "[REDACTED]")
        raise RuntimeError(f"{method}: Direct error {error.get('error_code')} "
                           f"{error.get('error_str', error.get('error_string', ''))} {message[:500]}")
    return result["data"]


def search_volume(regions):
    req = Request("https://api.direct.yandex.com/json/v501/keywordsresearch", data=json.dumps({
        "method": "hasSearchVolume", "params": {
            "SelectionCriteria": {"Keywords": [f'"{p}"' for p in PHRASES], "RegionIds": regions},
            "FieldNames": ["Keyword", "AllDevices"],
        }}).encode(), headers={"Content-Type": "application/json", "Accept-Language": "ru",
                              "Authorization": "Bearer " + os.environ["YANDEX_DIRECT_TOKEN"]})
    with build_opener(NoRedirect).open(req, timeout=25) as response:
        result = json.load(response)
    if "error" in result:
        error = result["error"]
        print("search_volume_error", error.get("error_code"), error.get("error_string"), flush=True)
    else:
        print("search_volume", json.dumps(result["result"]["HasSearchVolumeResults"],
                                          ensure_ascii=False), flush=True)


def main():
    campaign, = request("campaigns", {"SelectionCriteria": {"Ids": [718253071]},
        "FieldNames": ["Id", "Status", "State", "DailyBudget", "NegativeKeywords"],
        "UnifiedCampaignFieldNames": ["BiddingStrategy"]})["Campaigns"]
    groups = request("adgroups", {"SelectionCriteria": {"CampaignIds": [718253071]},
        "FieldNames": ["RegionIds"]})["AdGroups"]
    regions = sorted({region for group in groups for region in group["RegionIds"]})
    print("campaign_read", json.dumps({"state": campaign["State"], "regions": regions,
          "budget": campaign["DailyBudget"], "strategy": campaign["UnifiedCampaign"]["BiddingStrategy"]}), flush=True)
    words = request("keywords", {"SelectionCriteria": {"CampaignIds": [718253071]},
        "FieldNames": ["Id", "Keyword"]})["Keywords"]
    bids = request("keywordbids", {"SelectionCriteria": {"CampaignIds": [718253071]},
        "FieldNames": ["KeywordId"], "SearchFieldNames": ["Bid", "AuctionBids"]})["KeywordBids"]
    mapping = {item["Id"]: item["Keyword"] for item in words if item["Keyword"] != "---autotargeting"}
    for item in bids:
        if item["KeywordId"] in mapping:
            search = item.get("Search") or {}
            levels = (search.get("AuctionBids") or {}).get("AuctionBidItems", [])
            print("existing_bid", json.dumps({"phrase": mapping[item["KeywordId"]], "levels": levels},
                                             ensure_ascii=False), flush=True)
    try:
        search_volume(regions)
    except (HTTPError, URLError, KeyError) as exc:
        print("search_volume_unavailable", type(exc).__name__, getattr(exc, "code", ""), flush=True)
    forecast_id = legacy("CreateNewForecast", {"Phrases": [f'"{p}"' for p in PHRASES], "GeoID": regions,
        "Currency": "RUB", "AuctionBids": "Yes", "CommonMinusWords": campaign["NegativeKeywords"]["Items"]})
    print("forecast_id", forecast_id, flush=True)
    for attempt in range(24):
        entries = legacy("GetForecastList")
        status = next((e.get("StatusForecast") for e in entries
                       if str(e.get("ForecastID")) == str(forecast_id)), None)
        if status == "Done":
            forecast = legacy("GetForecast", forecast_id)
            print("forecast_result", json.dumps(forecast, ensure_ascii=False), flush=True)
            return
        if status == "Failed":
            raise RuntimeError("Direct forecast failed")
        if attempt == 0:
            print("forecast_queue", status, flush=True)
        time.sleep(8)
    raise RuntimeError("Forecast did not finish during workflow")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc))
