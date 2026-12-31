import re
from concurrent.futures import ThreadPoolExecutor
import requests

LIST_URL = "https://raw.githubusercontent.com/datakit457/ats-company-slugs/main/data/boards.json"
INDIA = r"\b(india|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|chennai|kolkata|ahmedabad|jaipur|patna)\b"
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}

def read(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def has_india_job(slug, systems):
    for system in systems:
        try:
            r = requests.get(URLS[system].format(slug), timeout=20)
            if r.status_code != 200:
                continue
            data = r.json()
            for j in data if isinstance(data, list) else data.get("jobs", []):
                loc = j.get("location") or (j.get("categories") or {}).get("location") or ""
                if isinstance(loc, dict):
                    loc = loc.get("name") or ""
                if re.search(INDIA, loc, re.I):
                    return True
        except (requests.RequestException, ValueError):
            pass
    return False

known = read("companies.txt")
seen = {k.lower() for k in known}
to_test = {}

# 1. Public list of verified job boards
try:
    for b in requests.get(LIST_URL, timeout=30).json():
        if b["ats"] in URLS and re.fullmatch(r"[\w.-]+", b["slug"]):
            to_test[b["slug"]] = [b["ats"]]
except (requests.RequestException, ValueError, KeyError) as e:
    print("could not load public list:", e)

# 2. Your own names
for name in read("candidates.txt"):
    words = re.findall(r"[a-z0-9]+", name.lower())
    base = "".join(words)
    for slug in (base, "-".join(words), base + "india", base + "softwareprivatelimited"):
        if slug:
            to_test[slug] = list(URLS)

pending = [(s, a) for s, a in to_test.items() if s.lower() not in seen]
print("testing", len(pending), "boards")

with ThreadPoolExecutor(max_workers=5) as pool:
    results = pool.map(lambda x: has_india_job(*x), pending)
    for (slug, _), ok in zip(pending, results):
        if ok and slug.lower() not in seen:
            known.append(slug)
            seen.add(slug.lower())
            print("added", slug)

with open("companies.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(known) + "\n")
print(len(known), "companies in list")
