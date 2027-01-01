"""Emergency hold and 10 RUB search bid for the ALIProject experiment."""
from direct import api, get, require, CFG

CID = 718253071

campaigns = get("campaigns", {"SelectionCriteria": {"Ids": [CID]},
                              "FieldNames": ["Id", "Name", "State", "Status"]})["Campaigns"]
require(len(campaigns) == 1 and campaigns[0]["Name"] == CFG["name"], "Wrong campaign")
if campaigns[0]["State"] != "SUSPENDED":
    result = api("campaigns", "suspend", {"SelectionCriteria": {"Ids": [CID]}})["SuspendResults"]
    require(len(result) == 1 and not result[0].get("Errors"), "Campaign suspend failed: " + str(result))
print("Campaign suspended")

words = get("keywords", {"SelectionCriteria": {"CampaignIds": [CID]},
                         "FieldNames": ["Id", "Keyword"]})["Keywords"]
require(len(words) == 9, "Unexpected keyword count")
result = api("keywordbids", "set", {"KeywordBids": [
    {"KeywordId": w["Id"], "SearchBid": 10_000_000} for w in words]})["SetResults"]
require(len(result) == len(words) and not any(r.get("Errors") for r in result),
        "Bid reduction failed: " + str(result))
print("All 9 search bids set to 10 RUB")

campaigns = get("campaigns", {"SelectionCriteria": {"Ids": [CID]},
                              "FieldNames": ["Id", "State", "Status"]})["Campaigns"]
print("Campaign", CID, campaigns[0]["Status"], campaigns[0]["State"])
