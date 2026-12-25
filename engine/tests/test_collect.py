"""Collection rules, tested against a fake career site so no real site is contacted."""

import asyncio
import itertools
import json
import time

import httpx
import pytest

from vlsi_jobs.classify import Classification, classify
from vlsi_jobs.connectors.workday import india_filter
from vlsi_jobs.http import Blocked, FetchError, PoliteClient, _platform
from vlsi_jobs.models import Company, Posting
from vlsi_jobs.pipeline import refresh_company
from vlsi_jobs.store import Store

ACME = Company("acme", "Acme", "workday", {"host": "acme.test", "tenant": "acme", "site": "Jobs"})
GREEN = Company("green", "Green", "greenhouse", {"board": "green"})


class Site:
    """A fake Workday board. `reported_total` above 400 makes the engine search by term."""

    def __init__(self, titles, reported_total=None, robots="", down=False):
        self.titles, self.reported_total, self.robots, self.down = dict(titles), reported_total, robots, down
        self.hidden, self.detail_calls, self.facets = set(), [], []

    def __call__(self, request):
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text=self.robots)
        if self.down:
            return httpx.Response(500)
        if path.endswith("/jobs"):
            offset = json.loads(request.content)["offset"]
            visible = [k for k in self.titles if k not in self.hidden]
            page = [{"externalPath": k, "title": self.titles[k]} for k in visible[offset : offset + 20]]
            return httpx.Response(
                200,
                json={
                    "total": self.reported_total or len(visible),
                    "jobPostings": page,
                    "facets": self.facets,
                },
            )
        key = path.removeprefix("/wday/cxs/acme/Jobs")
        self.detail_calls.append(key)
        if key not in self.titles:
            return httpx.Response(404)
        info = {
            "jobDescription": "<p>5+ years of experience</p><li>Tessent &amp; ATPG</li>",
            "location": "Bengaluru",
            "startDate": "2026-12-01",
        }
        return httpx.Response(200, json={"jobPostingInfo": info})


def run(site, store, company=ACME, india_only=False):
    async def go():
        async with PoliteClient(interval=0, retries=0, transport=httpx.MockTransport(site)) as client:
            return await refresh_company(client, store, company, india_only)

    return asyncio.run(go())


@pytest.fixture
def store(tmp_path):
    return Store(f"sqlite:///{tmp_path}/jobs.db")


def test_new_job_is_stored_with_domain_country_and_experience(store):
    report = run(Site({"/job/1": "DFT Engineer", "/job/2": "Sales Manager"}), store)
    assert (report.listed, report.added) == (2, 1)
    [job] = store.search()
    assert (job.domain, job.country, job.experience_min) == ("dft", "IN", 5)
    assert "Tessent & ATPG" in job.description
    assert job.url == "https://acme.test/Jobs/job/1"


def test_all_pages_are_read(store):
    assert run(Site({f"/job/{i}": "DFT Engineer" for i in range(45)}), store).added == 45


def test_known_jobs_are_not_fetched_again(store):
    site = Site({"/job/1": "DFT Engineer"})
    run(site, store)
    run(site, store)
    assert site.detail_calls == ["/job/1"]


def test_removed_job_is_closed(store):
    site = Site({"/job/1": "DFT Engineer", "/job/2": "RTL Design Engineer"})
    run(site, store)
    del site.titles["/job/1"]
    assert run(site, store).closed == 1
    assert [j.domain for j in store.search()] == ["rtl_design"]


def test_job_missing_from_a_partial_search_is_checked_before_closing(store):
    site = Site({"/job/1": "DFT Engineer", "/job/2": "RTL Design Engineer"}, reported_total=5000)
    run(site, store)
    site.hidden.add("/job/1")  # still open, just not returned
    assert run(site, store).closed == 0
    del site.titles["/job/1"]  # really gone
    assert run(site, store).closed == 1


def test_an_outage_never_closes_jobs(store):
    site = Site({"/job/1": "DFT Engineer"})
    run(site, store)
    site.down = True
    assert run(site, store).error
    assert len(store.search()) == 1


def test_robots_txt_is_obeyed(store):
    report = run(Site({"/job/1": "DFT Engineer"}, robots="User-agent: *\nDisallow: /"), store)
    assert "robots.txt" in report.error


def test_most_specific_robots_rule_wins(store):
    rules = "User-agent: *\nDisallow: /\nAllow: /wday/cxs/acme"
    assert run(Site({"/job/1": "DFT Engineer"}, robots=rules), store).added == 1


def test_refusal_is_reported_not_retried():
    calls = []

    def refuse(request):
        calls.append(request.url.path)
        return httpx.Response(404 if request.url.path == "/robots.txt" else 403)

    async def go():
        async with PoliteClient(interval=0, transport=httpx.MockTransport(refuse)) as client:
            await client.json("https://acme.test/x")

    with pytest.raises(Blocked):
        asyncio.run(go())
    assert calls == ["/robots.txt", "/x"]


def test_unreachable_robots_txt_stops_collection():
    # RFC 9309: a server error on robots.txt means "assume everything is disallowed".
    async def go():
        transport = httpx.MockTransport(lambda request: httpx.Response(503))
        async with PoliteClient(interval=0, retries=0, transport=transport) as client:
            await client.json("https://acme.test/x")

    with pytest.raises(FetchError):
        asyncio.run(go())


def test_greenhouse_double_escaped_html_and_repeat_adverts(store):
    job = {
        "title": "Physical Design Engineer",
        "absolute_url": "https://green.test/1",
        "location": {"name": "Hyderabad, India"},
        "first_published": "2026-12-01T00:00:00-05:00",
        "content": "&lt;p&gt;Innovus &amp;amp; CTS&lt;/p&gt;",
    }
    payload = {"jobs": [{**job, "id": 1}, {**job, "id": 2}]}

    def site(request):
        return (
            httpx.Response(200, text="")
            if request.url.path == "/robots.txt"
            else httpx.Response(200, json=payload)
        )

    assert run(site, store, GREEN).added == 2
    [only] = store.search(domains=["physical_design"], country="in")
    assert only.description == "Innovus & CTS"


def test_reclassify_applies_new_rules_without_fetching(store):
    site = Site({"/job/1": "DFT Engineer"})
    run(site, store)
    store.reclassify(lambda t, d, mixed_employer: Classification("classified", "sta"), lambda t, d: (1, 2))
    [job] = store.search()
    assert (job.domain, job.experience_max) == ("sta", 2)
    assert len(site.detail_calls) == 1


def test_a_refusal_pauses_every_company_on_the_platform():
    sent = []

    def site(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        sent.append((time.monotonic(), request.url.host))
        return httpx.Response(429 if len(sent) == 1 else 200, json={})

    async def go():
        transport = httpx.MockTransport(site)
        async with PoliteClient(interval=0, cool_down=0.2, transport=transport) as client:
            first = asyncio.create_task(client.json("https://intel.wd1.jobs.test/a"))
            await asyncio.sleep(0.05)
            await asyncio.gather(first, client.json("https://nvidia.wd5.jobs.test/a"))

    asyncio.run(go())
    assert len(sent) == 3
    assert all(when - sent[0][0] >= 0.19 for when, _ in sent[1:])


def test_companies_on_one_platform_share_a_pace():
    assert _platform("https://intel.wd1.myworkdayjobs.com/x") == _platform(
        "https://nvidia.wd5.myworkdayjobs.com/y"
    )
    assert _platform("https://api.ashbyhq.com/x") != _platform("https://boards-api.greenhouse.io/x")


def test_india_filter_prefers_the_country_over_offices():
    offices = {"facetParameter": "locations", "values": [{"descriptor": "Pune, India", "id": "p"}]}
    country = {"facetParameter": "Location_Country", "values": [{"descriptor": "India", "id": "in"}]}
    group = {"facetParameter": "locationMainGroup", "values": [offices, country]}
    assert india_filter([group]) == {"Location_Country": ["in"]}


def test_india_filter_falls_back_to_offices():
    offices = {
        "facetParameter": "locations",
        "values": [
            {"descriptor": "IND-Electronic City", "id": "a"},
            {"descriptor": "India, Bangalore", "id": "b"},
            {"descriptor": "Indiana, USA", "id": "c"},
        ],
    }
    teams = {"facetParameter": "jobFamily", "values": [{"descriptor": "India Sales", "id": "d"}]}
    assert india_filter([teams, offices]) == {"locations": ["a", "b"]}
    assert india_filter([teams]) == {}


def test_india_run_leaves_jobs_in_other_countries_open(store):
    abroad = Posting("acme", "/job/9", "RTL Design Engineer", "https://acme.test/9", "Austin", "US")
    store.save(abroad, Classification("classified", "rtl_design"), (None, None))
    site = Site({"/job/1": "DFT Engineer", "/job/2": "STA Engineer"})
    site.facets = [{"facetParameter": "locationCountry", "values": [{"descriptor": "India", "id": "in"}]}]
    run(site, store, india_only=True)
    del site.titles["/job/1"]
    assert run(site, store, india_only=True).closed == 1
    assert {j.external_id for j in store.search()} == {"/job/2", "/job/9"}


MAP = Company(
    "map",
    "Map",
    "sitemap",
    {"sitemap": "https://map.test/sitemap.xml", "job_url": r"/job/(?P<slug>[^/]+/[^/]+)/\d+"},
)


def sitemap_site(paths, pages):
    def site(request):
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/sitemap.xml":
            locs = "".join(f"<url><loc>https://map.test{p}</loc></url>" for p in paths)
            return httpx.Response(200, text=f"<urlset>{locs}</urlset>")
        pages.append(path)
        job = {
            "@type": "JobPosting",
            "title": "ASIC Physical Design, Staff",
            "datePosted": "2026-12-01",
            "description": "<p>Innovus and CTS. 5+ years of experience</p>",
            "jobLocation": [{"address": {"addressLocality": "Noida", "addressCountry": "India"}}],
        }
        return httpx.Response(200, text=f'<script type="application/ld+json">{json.dumps(job)}</script>')

    return site


def test_sitemap_reads_only_indian_chip_jobs_once(store):
    paths = [
        "/about",
        "/job/noida/asic-physical-design/1",
        "/job/noida/sales-manager/2",
        "/job/austin/dft-engineer/3",
    ]
    pages = []
    site = sitemap_site(paths, pages)
    assert run(site, store, MAP, india_only=True).added == 1
    [job] = store.search()
    assert (job.title, job.country, job.domain) == ("ASIC Physical Design, Staff", "IN", "physical_design")
    assert run(site, store, MAP, india_only=True).added == 0
    assert pages == ["/job/noida/asic-physical-design/1"]


def test_unrecognised_sitemap_closes_nothing(store):
    run(sitemap_site(["/job/noida/asic-physical-design/1"], []), store, MAP, india_only=True)
    assert run(sitemap_site(["/new-layout/1"], []), store, MAP, india_only=True).error
    assert len(store.search()) == 1


def test_a_bot_challenge_stops_all_requests_to_that_platform():
    sent = []

    def site(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(429, headers={"cf-mitigated": "challenge"})

    async def go():
        async with PoliteClient(interval=0, cool_down=0, transport=httpx.MockTransport(site)) as client:
            for host in ("a", "a", "b"):
                with pytest.raises(Blocked):
                    await client.json(f"https://{host}.jobs.test/1")

    asyncio.run(go())
    assert sent == ["/robots.txt", "/1"]


def test_sitemap_index_and_jobs_without_a_city_in_the_address(store):
    page = {
        "@type": "JobPosting",
        "title": "Physical Design Lead",
        "description": "Own floorplanning, CTS and timing closure for our switch chips. " * 5,
        "jobLocation": {"address": {"addressLocality": "Pune", "addressCountry": "India"}},
    }

    def site(request):
        return {
            "/robots.txt": httpx.Response(404),
            "/map.xml": httpx.Response(
                200, text="<sitemapindex><loc>https://jobs.test/one.xml</loc></sitemapindex>"
            ),
            "/one.xml": httpx.Response(
                200, text="<urlset><loc>https://jobs.test/job/R1/Physical-Design-Lead</loc></urlset>"
            ),
        }.get(
            request.url.path,
            httpx.Response(200, text=f'<script type="application/ld+json">{json.dumps(page)}</script>'),
        )

    options = {
        "sitemap": "https://jobs.test/map.xml",
        "job_url": "/job/R1/(?P<slug>.+)",
        "city_in_url": False,
    }
    company = Company("nocity", "No City", "sitemap", options)
    assert run(site, store, company, india_only=True).added == 1
    assert store.search(country="IN")[0].title == "Physical Design Lead"


def test_waits_grow_across_requests_while_a_platform_keeps_refusing():
    sent = []

    def site(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        sent.append(time.monotonic())
        return httpx.Response(200 if len(sent) > 3 else 429, json={})

    async def go():
        transport = httpx.MockTransport(site)
        async with PoliteClient(interval=0, cool_down=0.05, transport=transport) as client:
            await asyncio.gather(*(client.json(f"https://jobs.test/{i}") for i in range(3)))

    asyncio.run(go())
    waits = [b - a for a, b in itertools.pairwise(sent[:4])]
    assert waits[0] >= 0.05
    assert waits[1] >= 0.1
    assert waits[2] >= 0.2


def fetch(handler, *urls, **options):
    async def go():
        options.setdefault("interval", 0)
        async with PoliteClient(retries=0, transport=httpx.MockTransport(handler), **options) as client:
            return [await client.text(url) for url in urls]

    return asyncio.run(go())


def test_robots_txt_is_checked_again_after_a_redirect():
    asked = []

    def site(request):
        asked.append(str(request.url))
        if request.url.path == "/robots.txt":
            private = request.url.host == "private.test"
            return httpx.Response(200, text="User-agent: *\nDisallow: /" if private else "")
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"location": "/here"})
        if request.url.path == "/away":
            return httpx.Response(302, headers={"location": "https://private.test/job"})
        return httpx.Response(200, text="job")

    assert fetch(site, "https://open.test/moved") == ["job"]
    with pytest.raises(Blocked):
        fetch(site, "https://open.test/away")
    assert "https://private.test/job" not in asked


def test_a_redirect_loop_ends():
    def site(request):
        found = request.url.path == "/robots.txt"
        return httpx.Response(200) if found else httpx.Response(302, headers={"location": "/again"})

    with pytest.raises(FetchError, match="redirects"):
        fetch(site, "https://open.test/again")


def test_a_crawl_delay_is_obeyed():
    def site(request):
        return httpx.Response(200, text="User-agent: *\nCrawl-delay: 0.2")

    started = time.monotonic()
    fetch(site, "https://slow.test/1", "https://slow.test/2", "https://slow.test/3")
    assert time.monotonic() - started >= 0.4


def test_lever_jobs_are_read(store):
    job = {
        "id": "a1",
        "text": "Senior DFT Engineer ",
        "hostedUrl": "https://jobs.lever.test/a1",
        "createdAt": 1764547200000,
        "country": "IN",
        "categories": {"location": "Bangalore", "allLocations": ["Bangalore", "Hyderabad"]},
        "description": "<div>Join us</div>",
        "lists": [{"text": "Requirements", "content": "<li>5+ years of experience</li><li>Tessent</li>"}],
        "additional": "<p>Equal opportunity</p>",
    }

    def site(request):
        return (
            httpx.Response(200, text="")
            if request.url.path == "/robots.txt"
            else httpx.Response(200, json=[job])
        )

    assert run(site, store, Company("omni", "Omni", "lever", {"board": "omni"})).added == 1
    [row] = store.search()
    assert (row.title, row.location, row.country) == ("Senior DFT Engineer", "Bangalore; Hyderabad", "IN")
    assert (row.experience_min, str(row.posted_on)) == (5, "2025-12-01")
    assert row.description == "Join us\nRequirements\n5+ years of experience\nTessent\nEqual opportunity"


IT_FIRM = Company(
    "firm",
    "Firm",
    "sitemap",
    {
        "sitemap": "https://firm.test/sitemap.xml",
        "job_url": r"/job/(?P<slug>[^/]+)/\d+",
        "city_in_url": False,
    },
    mixed=True,
)


def test_successfactors_pages_are_read_and_it_jobs_are_not_opened(store):
    slugs = ["Senior-Designer-DFT/1", "Pune-DFT-ENGINEER/2", "Developer/3", "Physical-Design-Lead/4"]
    opened = []

    def site(request):
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text="")
        if path == "/sitemap.xml":
            links = "".join(f"<url><loc>https://firm.test/job/{s}/</loc></url>" for s in slugs)
            return httpx.Response(200, text=f"<urlset>{links}</urlset>")
        opened.append(path)
        city = "" if "/2" in path or "/4" in path else "<p>Hyderabad, Telangana</p>"
        title = path.split("/")[2].replace("-", " ")
        return httpx.Response(
            200,
            text=f"""<h1><span itemprop="title">{title} </span></h1><b>Posting Start Date: </b><i>12/18/26</i>
            <span itemprop="description">About<br/>us</span>
            <span itemprop="description"><span>Role</span>{city}<p>Tessent &amp; ATPG, 4-6 years of experience</p>
            </span><p>Similar jobs</p>""",
        )

    report = run(site, store, IT_FIRM)
    assert (report.listed, report.added) == (4, 3)
    assert not any("Developer" in path for path in opened)
    jobs = {row.title: row for row in store.search()}
    dft = jobs["Senior Designer DFT"]
    assert (dft.location, dft.country, str(dft.posted_on)) == ("Hyderabad, IN", "IN", "2026-12-18")
    assert "Tessent & ATPG" in dft.description and "Similar jobs" not in dft.description
    assert jobs["Pune DFT ENGINEER"].location == "Pune, IN"  # from the address
    assert jobs["Physical Design Lead"].country is None  # the page does not say


def test_reclassify_uses_the_mixed_employer_rule_and_removes_leftover_tags(store):
    text = "<p>Track <b>test coverage</b> for a bank</p>"
    for company in ("wipro", "arm"):
        job = Posting(company, "1", "Test Engineer L3", "https://x.test/1", "Pune", "IN", None, text)
        store.save(job, Classification("classified", "test_product"), (None, None))
    store.reclassify(classify, lambda t, d: (None, None))
    [kept] = store.search()
    assert (kept.company_id, kept.description) == ("arm", "Track test coverage for a bank")
