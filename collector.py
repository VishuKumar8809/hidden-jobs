

import html, json, re, time
import requests


# Add company names here. The script finds which system each one uses.
with open("companies.txt", encoding="utf-8") as f:
    COMPANIES = [line.strip() for line in f if line.strip()]

INDIA = r"\b(india|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|chennai|kolkata|ahmedabad|jaipur|patna)\b"
REMOTE_OK = ("remote", "fully remote", "remote - global", "remote, worldwide")

def keep(location):
    t = location.lower().strip()
    return bool(re.search(INDIA, t)) or t in REMOTE_OK

def experience(raw):
    text = re.sub(r"<[^>]+>", " ", html.unescape(raw or ""))
    text = " ".join(html.unescape(text).split())
    m = re.search(r"(\d+)\s*\+?\s*(?:(?:-|–|—|to)\s*\d+\s*\+?\s*)?(?:years?|yrs?)\b", text, re.I)
    hit = m or re.search(r"\b(freshers?|fresh graduates?|entry[- ]level)\b", text, re.I)
    if not hit:
        return {"min_years": None, "evidence": None}
    return {"min_years": int(m.group(1)) if m else 0,
            "evidence": text[max(hit.start() - 80, 0): hit.end() + 80]}

# Each function returns (title, locations, url, description) for every job
def greenhouse(data):
    for j in data["jobs"]:
        yield j["title"], [(j.get("location") or {}).get("name") or ""], j["absolute_url"], j.get("content")

def lever(data):
    for j in data:
        cats = j.get("categories") or {}
        locs = cats.get("allLocations") or [cats.get("location") or ""]
        text = " ".join([j.get("descriptionPlain", "")] + [p.get("content", "") for p in j.get("lists", [])])
        yield j["text"], locs, j["hostedUrl"], text

def ashby(data):
    for j in data["jobs"]:
        locs = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        yield j["title"], locs, j["jobUrl"], j.get("descriptionPlain")

SYSTEMS = [
    ("https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true", greenhouse),
    ("https://api.lever.co/v0/postings/{}?mode=json", lever),
    ("https://api.ashbyhq.com/posting-api/job-board/{}", ashby),
]

jobs = []
for company in COMPANIES:
    count, found = 0, False
    for url, parse in SYSTEMS:
        try:
            r = requests.get(url.format(company), timeout=20)
            if r.status_code != 200:
                continue
            for title, locs, link, desc in parse(r.json()):
                found = True
                if any(keep(x) for x in locs):
                    location = ", ".join(x for x in locs if x)
                    name = "razorpay" if company.startswith("razorpay") else company
                    jobs.append({"company": name, "title": title, "location": location,
                                 "url": link, **experience(desc)})
                    count += 1
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"error on {company}: {e}")
    print(f"{company}: {count if found else 'no job board found'}")
    time.sleep(1)

with open("jobs.json", "w", encoding="utf-8") as f:
    json.dump(jobs, f, indent=2)

with open("template.html", encoding="utf-8") as f:
    page = f.read()

with open("index.html", "w", encoding="utf-8") as f:
    f.write(page.replace("__JOBS__", json.dumps(jobs).replace("<", "\\u003c")))

print(len(jobs), "jobs saved")
