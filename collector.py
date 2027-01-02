import html, json, re, shutil, time
import requests
from concurrent.futures import ThreadPoolExecutor


# Add company names here. The script finds which system each one uses.
with open("companies.txt", encoding="utf-8") as f:
    COMPANIES = [line.strip() for line in f if line.strip()]

INDIA = r"\b(india|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|chennai|kolkata|ahmedabad|jaipur|patna|indore|coimbatore|kochi|cochin|chandigarh|mohali|lucknow|nagpur|surat|vadodara|bhubaneswar|thiruvananthapuram|trivandrum|mysuru|mysore|visakhapatnam|vizag|nashik|ranchi|bhopal|guwahati)\b"
REMOTE_OK = ("remote", "fully remote", "remote - global", "remote, worldwide")

def keep(location):
    t = location.lower().strip()
    return bool(re.search(INDIA, t)) or t in REMOTE_OK

def experience(raw):
    text = re.sub(r"<[^>]+>", " ", html.unescape(raw or ""))
    text = " ".join(html.unescape(text).split())
    pattern = r"(\d+)\s*(\+)?\s*(?:(?:-|–|—|to)\s*\d+\s*\+?\s*)?(?:years?|yrs?)\b"
    strong, weak = [], []
    for m in re.finditer(pattern, text, re.I):
        after = text[m.end():m.end() + 20]
        if int(m.group(1)) > 20 or re.match(r"\s*(of age|old)\b", after, re.I):
            continue
        around = text[max(m.start() - 60, 0):m.end() + 60]
        if re.search(r"experien|\bexp\b", around, re.I):
            strong.append(m)  # the sentence talks about experience
        elif m.group(2) or re.search(r"-|–|—|\bto\b", m.group(0)):
            weak.append(m)    # "5+ years" or "3-5 years"
    match = (strong or weak or [None])[0]
    hit = match or re.search(r"\b(freshers?|fresh graduates?|entry[- ]level)\b", text, re.I)
    if not hit:
        return {"min_years": None, "evidence": None}
    return {"min_years": int(match.group(1)) if match else 0,
            "evidence": text[max(hit.start() - 60, 0): hit.end() + 60]}

# Each function returns (title, locations, url, description) for every job
def greenhouse(data):
    for j in data["jobs"]:
        yield j["title"], [(j.get("location") or {}).get("name") or ""], j["absolute_url"], j.get("content"), j.get("first_published")

def lever(data):
    for j in data:
        cats = j.get("categories") or {}
        locs = cats.get("allLocations") or [cats.get("location") or ""]
        text = " ".join([j.get("descriptionPlain", "")] + [p.get("content", "") for p in j.get("lists", [])])
        yield j["text"], locs, j["hostedUrl"], text, j.get("createdAt")

def ashby(data):
    for j in data["jobs"]:
        locs = [j.get("location") or ""] + [s.get("location") or "" for s in j.get("secondaryLocations") or []]
        yield j["title"], locs, j["jobUrl"], j.get("descriptionPlain"), j.get("publishedAt")

SYSTEMS = [
    ("https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true", greenhouse),
    ("https://api.lever.co/v0/postings/{}?mode=json", lever),
    ("https://api.ashbyhq.com/posting-api/job-board/{}", ashby),
]
SKILLS = {
    "sql": r"sql|mysql|postgresql", "python": "python", "java": "java",
    "javascript": "javascript", "react": r"react(\.js)?", "node": r"node(\.js)?",
    "aws": "aws", "azure": "azure", "devops": "devops", "docker": "docker",
    "kubernetes": "kubernetes", "excel": r"(ms|microsoft|advanced) excel",
    "power bi": "power ?bi", "tableau": "tableau", "seo": "seo",
    "figma": "figma", "salesforce": "salesforce",
    "machine learning": "machine learning", "c++": r"c\+\+", ".net": r"\.net",
}
base_experience = experience

def experience(raw):
    result = base_experience(raw)
    text = html.unescape(raw or "")
    result["skills"] = [name for name, pattern in SKILLS.items()
                        if re.search(rf"(?<![\w]){'(?:' + pattern + ')'}(?![\w])", text, re.I)]
    return result

def to_date(value):
    """Turn a job board's date into YYYY-MM-DD, or None."""
    if isinstance(value, (int, float)):  # Lever uses milliseconds
        return time.strftime("%Y-%m-%d", time.gmtime(value / 1000))
    return value[:10] if value else None

def workday(company):
    tenant, wd, site = company.split("|")
    host = f"https://{tenant}.{wd}.myworkdayjobs.com"
    api = f"{host}/wday/cxs/{tenant}/{site}"
    found, offset, total = [], 0, 1
    while offset < total and len(found) < 500:
        body = {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": "India"}
        r = requests.post(f"{api}/jobs", json=body, timeout=20)
        if r.status_code != 200 and found:
            break  # keep the jobs already collected
        r.raise_for_status()
        data = r.json()
        if offset == 0:
            total = data.get("total", 0)
        postings = data.get("jobPostings", [])
        if not postings:
            break
        offset += 20
        for j in postings:
            path = j.get("externalPath", "")
            location = j.get("locationsText", "")
            if not path or not re.search(INDIA, f"{location} {path}", re.I):
                continue
            detail = requests.get(api + path, timeout=20)
            info = detail.json().get("jobPostingInfo", {}) if detail.status_code == 200 else {}
            found.append({"company": tenant, "title": j.get("title", ""),
                          "location": info.get("location") or location,
                          "url": info.get("externalUrl") or f"{host}/{site}{path}",
                          "posted": to_date(info.get("startDate")),
                          **experience(info.get("jobDescription"))})
    return found

def smartrecruiters(company):
    api = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"
    found, offset, total = [], 0, 1
    while offset < total and len(found) < 500:
        r = requests.get(api, params={"country": "in", "limit": 100, "offset": offset}, timeout=20)
        if r.status_code != 200 and found:
            break
        r.raise_for_status()
        data = r.json()
        total = data.get("totalFound", 0)
        postings = data.get("content", [])
        if not postings:
            break
        offset += 100
        for j in postings[:500 - len(found)]:
            detail = requests.get(f"{api}/{j['id']}", timeout=20)
            info = detail.json() if detail.status_code == 200 else {}
            sections = (info.get("jobAd") or {}).get("sections") or {}
            # leave out the "about the company" text, which often mentions years
            text = " ".join((sections.get(k) or {}).get("text") or ""
                            for k in ("jobDescription", "qualifications", "additionalInformation"))
            loc = j.get("location") or {}
            place = ", ".join(x for x in [loc.get("city"), "India", "Remote" if loc.get("remote") else None] if x)
            found.append({"company": (j.get("company") or {}).get("name") or company,
                          "title": j.get("name", ""), "location": place,
                          "url": info.get("postingUrl") or f"https://jobs.smartrecruiters.com/{company}/{j['id']}",
                          "posted": to_date(j.get("releasedDate")), **experience(text)})
    return found

def collect(company):
    found = []
    try:
        if company.startswith("sr:"):
            return smartrecruiters(company[3:])
        if "|" in company:
            return workday(company)
        for url, parse in SYSTEMS:
            r = requests.get(url.format(company), timeout=20)
            if r.status_code != 200:
                continue
            for title, locs, link, desc, posted in parse(r.json()):
                if any(keep(x) for x in locs):
                    name = "razorpay" if company.startswith("razorpay") else company
                    found.append({"company": name, "title": title,
                                  "location": ", ".join(x for x in locs if x),
                                  "url": link, "posted": to_date(posted), **experience(desc)})
    except Exception as e:  # one broken company must not stop the whole run
        print(f"error on {company}: {e}")
    return found

jobs = []
with ThreadPoolExecutor(max_workers=8) as pool:
    for company, found in zip(COMPANIES, pool.map(collect, COMPANIES)):
        print(f"{company}: {len(found)}", flush=True)
        jobs.extend(found)
from datetime import date

try:
    live = requests.get("https://vishukumar8809.github.io/hidden-jobs/jobs.json", timeout=60).json()
    old = {j["url"]: j.get("first_seen") for j in live}
except (requests.RequestException, ValueError):
    old = {}

today = date.today().isoformat()
for j in jobs:
    # jobs already on the site keep their old date
    j["first_seen"] = old[j["url"]] if j["url"] in old else (today if old else None)
jobs.sort(key=lambda j: j["first_seen"] or "", reverse=True)
jobs.sort(key=lambda j: j.get("posted") or "", reverse=True)  # newest first

# drop repeats: the same link, or the same company, title and location
seen_urls, seen_jobs, unique = set(), set(), []
for j in jobs:  # already newest first, so the newest copy is kept
    key = tuple(" ".join(str(j[k]).lower().split()) for k in ("company", "title", "location"))
    if j["url"] not in seen_urls and key not in seen_jobs:
        unique.append(j)
        seen_urls.add(j["url"])
        seen_jobs.add(key)
print(len(jobs) - len(unique), "duplicates removed")
jobs = unique

with open("jobs.json", "w", encoding="utf-8") as f:
    json.dump(jobs, f, separators=(",", ":"))

shutil.copyfile("template.html", "index.html")  # the page loads jobs.json itself

print(len(jobs), "jobs saved")
