import re
from concurrent.futures import ThreadPoolExecutor
import requests

# Public company lists (MIT licence): github.com/Feashliaa/job-board-aggregator
LISTS = "https://raw.githubusercontent.com/Feashliaa/job-board-aggregator/main/data/{}_companies.json"
INDIA = r"\b(india|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|chennai|kolkata|ahmedabad|jaipur|patna|indore|coimbatore|kochi|cochin|chandigarh|mohali|lucknow|nagpur|surat|vadodara|bhubaneswar|thiruvananthapuram|trivandrum|mysuru|mysore|visakhapatnam|vizag|nashik|ranchi|bhopal|guwahati)\b"
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}

def has_india_job(item):
    system, slug = item
    try:
        if system == "workday":
            tenant, wd, site = slug.split("|")
            url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
            body = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": "India"}
            r = requests.post(url, json=body, timeout=20)
            if r.status_code != 200:
                return False
            return any(re.search(INDIA, f"{j.get('locationsText', '')} {j.get('externalPath', '')}", re.I)
                       for j in r.json().get("jobPostings", []))
        if system == "smartrecruiters":
            url = f"https://api.smartrecruiters.com/v1/companies/{slug[3:]}/postings"
            r = requests.get(url, params={"country": "in", "limit": 1}, timeout=20)
            return r.status_code == 200 and r.json().get("totalFound", 0) > 0
        r = requests.get(URLS[system].format(slug), timeout=20)
        if r.status_code != 200:
            return False
        data = r.json()
        for j in data if isinstance(data, list) else data.get("jobs", []):
            loc = j.get("location") or (j.get("categories") or {}).get("location") or ""
            if isinstance(loc, dict):
                loc = loc.get("name") or ""
            if re.search(INDIA, loc, re.I):
                return True
    except (requests.RequestException, ValueError, AttributeError):
        pass
    return False

with open("companies.txt", encoding="utf-8") as f:
    known = [line.strip() for line in f if line.strip()]
seen = {k.lower() for k in known}

pending = []
for system in ["greenhouse", "lever", "ashby", "workday"]:
    try:
        slugs = requests.get(LISTS.format(system), timeout=60).json()
        pending += [(system, s) for s in slugs if s.lower() not in seen]
    except (requests.RequestException, ValueError) as e:
        print(f"could not load {system} list: {e}")

# SmartRecruiters has no public list here, so test the names in candidates.txt
with open("candidates.txt", encoding="utf-8") as f:
    for name in f:
        slug = "sr:" + "".join(re.findall(r"[A-Za-z0-9]+", name))
        if slug != "sr:" and slug.lower() not in seen:
            pending.append(("smartrecruiters", slug))

print("testing", len(pending), "boards")
with ThreadPoolExecutor(max_workers=8) as pool:
    for n, (item, ok) in enumerate(zip(pending, pool.map(has_india_job, pending)), 1):
        if ok and item[1].lower() not in seen:
            known.append(item[1])
            seen.add(item[1].lower())
            print("added", item[1], flush=True)
        if n % 1000 == 0:
            print(n, "tested", flush=True)

with open("companies.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(known) + "\n")
print(len(known), "companies in list")
