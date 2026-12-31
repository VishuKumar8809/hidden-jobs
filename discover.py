import re, time
import requests

INDIA = r"\b(india|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|hyderabad|pune|chennai|kolkata|ahmedabad|jaipur|patna)\b"
URLS = [
    "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "https://api.lever.co/v0/postings/{}?mode=json",
    "https://api.ashbyhq.com/posting-api/job-board/{}",
]

def read(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def has_india_job(slug):
    for url in URLS:
        try:
            r = requests.get(url.format(slug), timeout=20)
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
new = []
for name in read("candidates.txt"):
    words = re.findall(r"[a-z0-9]+", name.lower())
    base = "".join(words)
    for slug in dict.fromkeys([base, "-".join(words), base + "india", base + "softwareprivatelimited"]):
        if slug in known:
            break
        found = has_india_job(slug)
        time.sleep(1)
        if found:
            new.append(slug)
            print("added", slug)
            break

with open("companies.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(known + new) + "\n")
