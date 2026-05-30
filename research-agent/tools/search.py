#!/usr/bin/env python3
"""
search.py - 统一学术搜索客户端

Usage:
  python tools/search.py search <source> "<query>" [--limit N] [--year-from YYYY] [--lang en|zh]
  python tools/search.py cite <source> <paper_id> --direction forward|backward
  python tools/search.py lookup <source> <paper_id>
  python tools/search.py extract anysearch "<url>"

归一化输出: JSON array of SourceEntry, 按 citation_count 降序 (null 排末尾)
"""

import argparse
import hashlib
import json
import os
import random
import re
import shlex
import ssl
import subprocess
import sys
import time
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
SOURCES_PATH = os.path.join(PROJECT_DIR, "sources.json")
ANYSEARCH_SKILL_DIR = os.environ.get(
    "ANYSEARCH_SKILL_DIR",
    os.path.join(os.path.expanduser("~"), ".agents", "skills", "anysearch-skill"),
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def load_sources():
    with open(SOURCES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_source_config(source_id):
    sources = load_sources()
    for s in sources["sources"]:
        if s["id"] == source_id:
            return s
    print(json.dumps({"error": f"未知数据源: {source_id}", "available": [s["id"] for s in sources["sources"]]}))
    sys.exit(1)


def http_get(url, timeout=30, max_retries=3, rate_limit_delay_ms=6000):
    last_error = None
    context = None
    for attempt in range(max_retries):
        try:
            if attempt > 0:
                backoff = min(2 ** (attempt + 1), 30)
                time.sleep(backoff)
            else:
                time.sleep(rate_limit_delay_ms / 1000.0)
            req = urllib.request.Request(url, headers={"User-Agent": "ResearchAgent/1.0 (mailto:research@example.com)"})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            last_error = e
            if e.code == 429:
                retry_after = e.headers.get("Retry-After", "")
                if retry_after is not None and retry_after.isdigit():
                    wait = int(retry_after)
                else:
                    wait = min(2 ** (attempt + 1), 60) + random.uniform(0, 1)
                time.sleep(wait)
                continue
            if e.code >= 500:
                time.sleep(2)
                continue
            print(json.dumps({"error": f"HTTP {e.code}: {e.reason}", "url": url}, ensure_ascii=False))
            sys.exit(1)
        except urllib.error.URLError as e:
            last_error = e
            reason = str(e.reason)
            if "CERTIFICATE" in reason.upper() or "SSL" in reason.upper():
                context = ssl._create_unverified_context()
                continue
            if attempt < max_retries - 1:
                continue
        except (ssl.SSLError, OSError) as e:
            last_error = e
            if "CERTIFICATE" in str(e).upper() or "SSL" in str(e).upper():
                context = ssl._create_unverified_context()
                continue
            if attempt < max_retries - 1:
                continue
    print(json.dumps({"error": f"请求失败 (重试{max_retries}次): {last_error}", "url": url}, ensure_ascii=False))
    sys.exit(1)


def get_tool_config(source_config):
    tc = source_config.get("tool_config", {})
    return {
        "rate_limit_delay_ms": tc.get("rate_limit_delay_ms", 6000),
        "max_retries": tc.get("max_retries", 3),
        "timeout": tc.get("timeout_s", 30),
    }


# --- Semantic Scholar ---

def search_semantic_scholar(config, query, limit=10, year_from=None, lang=None):
    tc = get_tool_config(config)
    fields = "title,authors,year,abstract,venue,citationCount,externalIds,url,publicationTypes"
    params = {"query": query, "limit": limit, "fields": fields}
    if year_from:
        params["year"] = f"{year_from}-"
    url = f"{config['api']['base']}/paper/search?{urllib.parse.urlencode(params)}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for paper in data.get("data", []):
        authors = [{"name": a.get("name", ""), "affiliation": a.get("affiliation")} for a in paper.get("authors", [])]
        results.append({
            "id": f"semantic-scholar:{paper.get('paperId', '')}",
            "title": paper.get("title", ""),
            "authors": authors,
            "year": paper.get("year"),
            "abstract": paper.get("abstract", ""),
            "citation_count": paper.get("citationCount"),
            "source_type": normalize_source_type(paper.get("publicationTypes", [])),
            "venue": safe_parse_venue(paper),
            "external_ids": paper.get("externalIds", {}),
            "source": "semantic-scholar",
            "url": paper.get("url", ""),
        })
    return results


def cite_semantic_scholar(config, paper_id, direction):
    tc = get_tool_config(config)
    fields = "title,authors,year,abstract,venue,citationCount,externalIds,url,publicationTypes"
    endpoint = "citations" if direction == "forward" else "references"
    url = f"{config['api']['base']}/paper/{paper_id}/{endpoint}?limit=50&fields={fields}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for paper in data.get("data", []):
        citing = paper.get("citingPaper") if direction == "forward" else paper.get("citedPaper")
        if citing is None:
            citing = paper
        authors = [{"name": a.get("name", ""), "affiliation": a.get("affiliation")} for a in citing.get("authors", [])]
        results.append({
            "id": f"semantic-scholar:{citing.get('paperId', '')}",
            "title": citing.get("title", ""),
            "authors": authors,
            "year": citing.get("year"),
            "abstract": citing.get("abstract", ""),
            "citation_count": citing.get("citationCount"),
            "source_type": normalize_source_type(citing.get("publicationTypes", [])),
            "venue": safe_parse_venue(citing),
            "external_ids": citing.get("externalIds", {}),
            "source": "semantic-scholar",
            "url": citing.get("url", ""),
        })
    return results


def lookup_semantic_scholar(config, paper_id):
    tc = get_tool_config(config)
    fields = "title,authors,year,abstract,venue,citationCount,externalIds,url,publicationTypes"
    url = f"{config['api']['base']}/paper/{paper_id}?fields={fields}"
    paper = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    authors = [{"name": a.get("name", ""), "affiliation": a.get("affiliation")} for a in paper.get("authors", [])]
    return [{
        "id": f"semantic-scholar:{paper.get('paperId', '')}",
        "title": paper.get("title", ""),
        "authors": authors,
        "year": paper.get("year"),
        "abstract": paper.get("abstract", ""),
        "citation_count": paper.get("citationCount"),
        "source_type": normalize_source_type(paper.get("publicationTypes", [])),
        "venue": paper.get("venue", {}).get("name", "") if isinstance(paper.get("venue"), dict) else (paper.get("venue") or ""),
        "external_ids": paper.get("externalIds", {}),
        "source": "semantic-scholar",
        "url": paper.get("url", ""),
    }]


# --- OpenAlex ---

OA_TYPE_MAP = {
    "journal-article": "journal-article",
    "proceedings-article": "conference-paper",
    "book": "book",
    "book-chapter": "book-chapter",
    "dissertation": "dissertation",
    "preprint": "preprint",
    "report": "report",
    "review": "review",
}


def search_openalex(config, query, limit=10, year_from=None, lang=None):
    tc = get_tool_config(config)
    filters = []
    if year_from:
        filters.append(f"from_publication_date:{year_from}-01-01")
    if lang:
        filters.append(f"language:{lang}")
    params = {
        "search": query,
        "per_page": limit,
        "sort": "cited_by_count:desc",
    }
    if filters:
        params["filter"] = ",".join(filters)
    url = f"{config['api']['base']}/works?{urllib.parse.urlencode(params)}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for work in data.get("results", []):
        authors = []
        for a in work.get("authorships", []):
            name = a.get("author", {}).get("display_name", "")
            inst = None
            insts = a.get("institutions", [])
            if insts:
                inst = insts[0].get("display_name", "")
            authors.append({"name": name, "affiliation": inst})
        oa_type = work.get("type", "")
        source_type = OA_TYPE_MAP.get(oa_type, oa_type) if oa_type else ""
        doi = work.get("doi", "")
        doi_clean = doi.replace("https://doi.org/", "") if doi else ""
        results.append({
            "id": f"openalex:{work.get('id', '').split('/')[-1]}",
            "title": work.get("title", ""),
            "authors": authors,
            "year": work.get("publication_year"),
            "abstract": openalex_abstract(work),
            "citation_count": work.get("cited_by_count"),
            "source_type": source_type,
            "venue": safe_venue(work),
            "external_ids": {"doi": doi_clean} if doi_clean else {},
            "source": "openalex",
            "url": doi if doi else "",
        })
    return results


def cite_openalex(config, paper_id, direction):
    tc = get_tool_config(config)
    oa_id = f"W{paper_id}" if not paper_id.startswith("W") else paper_id
    if direction == "forward":
        url = f"{config['api']['base']}/works?filter=cites:{oa_id}&sort=cited_by_count:desc&per_page=50"
    else:
        url = f"{config['api']['base']}/works/{oa_id}?select=referenced_works"
        data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
        ref_ids = data.get("referenced_works", [])
        results = []
        for ref_url in ref_ids:
            ref_data = json.loads(http_get(ref_url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
            results.append(openalex_work_to_entry(ref_data))
        return results
    return search_openalex_raw(url, config)


def search_openalex_raw(url, config):
    tc = get_tool_config(config)
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for work in data.get("results", []):
        results.append(openalex_work_to_entry(work))
    return results


def openalex_work_to_entry(work):
    authors = []
    for a in work.get("authorships", []):
        name = a.get("author", {}).get("display_name", "")
        inst = None
        insts = a.get("institutions", [])
        if insts:
            inst = insts[0].get("display_name", "")
        authors.append({"name": name, "affiliation": inst})
    oa_type = work.get("type", "")
    source_type = OA_TYPE_MAP.get(oa_type, oa_type) if oa_type else ""
    doi = work.get("doi", "")
    doi_clean = doi.replace("https://doi.org/", "") if doi else ""
    return {
        "id": f"openalex:{work.get('id', '').split('/')[-1]}",
        "title": work.get("title", ""),
        "authors": authors,
        "year": work.get("publication_year"),
        "abstract": openalex_abstract(work),
        "citation_count": work.get("cited_by_count"),
        "source_type": source_type,
        "venue": safe_venue(work),
        "external_ids": {"doi": doi_clean} if doi_clean else {},
        "source": "openalex",
        "url": doi if doi else "",
    }


def lookup_openalex(config, paper_id):
    tc = get_tool_config(config)
    oa_id = f"W{paper_id}" if not paper_id.startswith("W") else paper_id
    url = f"{config['api']['base']}/works/{oa_id}"
    work = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    return [openalex_work_to_entry(work)]


# --- arXiv ---

ARXIV_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def search_arxiv(config, query, limit=10, year_from=None, lang=None):
    tc = get_tool_config(config)
    params = {"search_query": f"all:{query}", "start": 0, "max_results": limit, "sortBy": "relevance"}
    url = f"{config['api']['base']}/query?{urllib.parse.urlencode(params)}"
    xml_str = http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"])
    return parse_arxiv_xml(xml_str)


def lookup_arxiv(config, paper_id):
    tc = get_tool_config(config)
    params = {"id_list": paper_id}
    url = f"{config['api']['base']}/query?{urllib.parse.urlencode(params)}"
    xml_str = http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"])
    return parse_arxiv_xml(xml_str)


def parse_arxiv_xml(xml_str):
    results = []
    root = ET.fromstring(xml_str)
    for entry in root.findall("atom:entry", ARXIV_NS):
        arxiv_id_full = entry.find("atom:id", ARXIV_NS).text or ""
        arxiv_id = arxiv_id_full.split("/abs/")[-1] if "/abs/" in arxiv_id_full else arxiv_id_full
        title = entry.find("atom:title", ARXIV_NS).text or ""
        title = " ".join(title.split())
        abstract = entry.find("atom:summary", ARXIV_NS).text or ""
        abstract = " ".join(abstract.split())
        published = entry.find("atom:published", ARXIV_NS).text or ""
        year = int(published[:4]) if published else None
        authors = []
        for author in entry.findall("atom:author", ARXIV_NS):
            name = author.find("atom:name", ARXIV_NS).text or ""
            authors.append({"name": name, "affiliation": None})
        primary_cat = ""
        cat_elem = entry.find("arxiv:primary_category", ARXIV_NS)
        if cat_elem is not None:
            primary_cat = cat_elem.get("term", "")
        results.append({
            "id": f"arxiv:{arxiv_id}",
            "title": title,
            "authors": authors,
            "year": year,
            "abstract": abstract,
            "citation_count": None,
            "source_type": "preprint",
            "venue": primary_cat,
            "external_ids": {"arxiv": arxiv_id},
            "source": "arxiv",
            "url": f"https://arxiv.org/abs/{arxiv_id}",
        })
    return results


# --- CrossRef ---

CROSSREF_TYPE_MAP = {
    "journal-article": "journal-article",
    "proceedings-article": "conference-paper",
    "book": "book",
    "book-chapter": "book-chapter",
    "report": "report",
    "dataset": "dataset",
}


def search_crossref(config, query, limit=10, year_from=None, lang=None):
    tc = get_tool_config(config)
    params = {"query": query, "rows": limit, "select": "DOI,title,author,issued,abstract,container-title,type,URL"}
    if year_from:
        params["filter"] = f"from-pub-date:{year_from}"
    url = f"{config['api']['base']}/works?{urllib.parse.urlencode(params)}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for item in data.get("message", {}).get("items", []):
        authors = []
        for a in item.get("author", []):
            name_parts = [a.get("given", ""), a.get("family", "")]
            name = " ".join([p for p in name_parts if p])
            authors.append({"name": name, "affiliation": a.get("affiliation", [{}])[0].get("name") if a.get("affiliation") else None})
        issued = item.get("issued", {})
        date_parts = issued.get("date-parts", [[None]])[0] if issued else [None]
        year = date_parts[0] if date_parts else None
        cr_type = item.get("type", "")
        source_type = CROSSREF_TYPE_MAP.get(cr_type, cr_type)
        doi = item.get("DOI", "")
        results.append({
            "id": f"crossref:{doi}",
            "title": item.get("title", [""])[0] if item.get("title") else "",
            "authors": authors,
            "year": year,
            "abstract": item.get("abstract", ""),
            "citation_count": None,
            "source_type": source_type,
            "venue": item.get("container-title", [""])[0] if item.get("container-title") else "",
            "external_ids": {"doi": doi},
            "source": "crossref",
            "url": f"https://doi.org/{doi}" if doi else "",
        })
    return results


def lookup_crossref(config, paper_id):
    tc = get_tool_config(config)
    doi = urllib.parse.quote(paper_id, safe="")
    url = f"{config['api']['base']}/works/{doi}"
    item = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"])).get("message", {})
    if not item:
        print(json.dumps({"error": f"CrossRef DOI 未找到: {paper_id}"}))
        sys.exit(1)
    authors = []
    for a in item.get("author", []):
        name_parts = [a.get("given", ""), a.get("family", "")]
        name = " ".join([p for p in name_parts if p])
        authors.append({"name": name, "affiliation": a.get("affiliation", [{}])[0].get("name") if a.get("affiliation") else None})
    issued = item.get("issued", {})
    date_parts = issued.get("date-parts", [[None]])[0] if issued else [None]
    year = date_parts[0] if date_parts else None
    cr_type = item.get("type", "")
    source_type = CROSSREF_TYPE_MAP.get(cr_type, cr_type)
    doi_val = item.get("DOI", "")
    return [{
        "id": f"crossref:{doi_val}",
        "title": item.get("title", [""])[0] if item.get("title") else "",
        "authors": authors,
        "year": year,
        "abstract": item.get("abstract", ""),
        "citation_count": None,
        "source_type": source_type,
        "venue": item.get("container-title", [""])[0] if item.get("container-title") else "",
        "external_ids": {"doi": doi_val},
        "source": "crossref",
        "url": f"https://doi.org/{doi_val}" if doi_val else "",
    }]


# --- PubMed ---

def search_pubmed(config, query, limit=10, year_from=None, lang=None):
    tc = get_tool_config(config)
    params = {"db": "pubmed", "term": query, "retmax": str(limit), "retmode": "json", "sort": "relevance"}
    if year_from:
        params["mindate"] = str(year_from)
        params["datetype"] = "pdat"
    url = f"{config['api']['base']}/esearch.fcgi?{urllib.parse.urlencode(params)}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    id_list = data.get("esearchresult", {}).get("idlist", [])
    if not id_list:
        return []
    return _fetch_pubmed_summaries(id_list, config)


def _fetch_pubmed_summaries(pmids, config):
    tc = get_tool_config(config)
    url = f"{config['api']['base']}/esummary.fcgi?db=pubmed&id={','.join(pmids)}&retmode=json"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for pmid in pmids:
        doc = data.get("result", {}).get(pmid)
        if not isinstance(doc, dict):
            continue
        authors = []
        for a in doc.get("authors", []):
            authors.append({"name": a.get("name", ""), "affiliation": a.get("affiliation", "")})
        pubdate = doc.get("pubdate", "")
        year = None
        if pubdate and pubdate.split()[0].isdigit():
            year = int(pubdate.split()[0])
        doi_val = ""
        eloc = doc.get("elocationid", "")
        if eloc and eloc.startswith("doi:"):
            doi_val = eloc.replace("doi:", "").strip()
        pub_types = []
        for pt in doc.get("pubtype", []):
            if isinstance(pt, str):
                pub_types.append(pt)
        results.append({
            "id": f"pubmed:{pmid}",
            "title": doc.get("title", ""),
            "authors": authors,
            "year": year,
            "abstract": "",
            "citation_count": None,
            "source_type": normalize_source_type(pub_types),
            "venue": doc.get("source", ""),
            "external_ids": {"doi": doi_val, "pmid": pmid},
            "source": "pubmed",
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })
    return results


def cite_pubmed(config, paper_id, direction):
    tc = get_tool_config(config)
    url = f"{config['api']['base']}/elink.fcgi?dbfrom=pubmed&id={paper_id}&cmd=neighbor_score&retmode=json"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    pmids = []
    for ls in data.get("linksets", []):
        for lid in ls.get("linksetdbs", []):
            pmids.extend(lid.get("links", []))
    if not pmids:
        return []
    return _fetch_pubmed_summaries(pmids[:50], config)


def lookup_pubmed(config, paper_id):
    tc = get_tool_config(config)
    pmid = paper_id
    if paper_id.startswith("10.") or "doi.org" in paper_id:
        doi = paper_id.replace("https://doi.org/", "").strip()
        url = f"{config['api']['base']}/esearch.fcgi?db=pubmed&term={urllib.parse.quote(doi)}[doi]&retmode=json"
        data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
        id_list = data.get("esearchresult", {}).get("idlist", [])
        if not id_list:
            return []
        pmid = id_list[0]
    return _fetch_pubmed_summaries([pmid], config)


# --- Google Books ---

def search_google_books(config, query, limit=10, year_from=None, lang=None):
    tc = get_tool_config(config)
    params = {"q": query, "maxResults": str(limit)}
    if lang:
        params["langRestrict"] = lang
    url = f"{config['api']['base']}/volumes?{urllib.parse.urlencode(params)}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    results = []
    for item in data.get("items", []):
        vi = item.get("volumeInfo", {})
        authors = [{"name": a, "affiliation": None} for a in vi.get("authors", [])]
        pub_date = vi.get("publishedDate", "")
        year = int(pub_date[:4]) if pub_date and pub_date[:4].isdigit() else None
        isbn_list = [iid.get("identifier", "") for iid in vi.get("industryIdentifiers", [])]
        results.append({
            "id": f"google-books:{item.get('id', '')}",
            "title": vi.get("title", ""),
            "authors": authors,
            "year": year,
            "abstract": vi.get("description", ""),
            "citation_count": None,
            "source_type": "book",
            "venue": vi.get("publisher", ""),
            "external_ids": {"isbn": isbn_list},
            "source": "google-books",
            "url": vi.get("infoLink", ""),
        })
    return results


def cite_google_books(config, volume_id, direction):
    return lookup_google_books(config, volume_id)


def lookup_google_books(config, volume_id):
    tc = get_tool_config(config)
    url = f"{config['api']['base']}/volumes/{urllib.parse.quote(volume_id, safe='')}"
    data = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    vi = data.get("volumeInfo", {})
    if not vi:
        return []
    authors = [{"name": a, "affiliation": None} for a in vi.get("authors", [])]
    pub_date = vi.get("publishedDate", "")
    year = int(pub_date[:4]) if pub_date and pub_date[:4].isdigit() else None
    isbn_list = [iid.get("identifier", "") for iid in vi.get("industryIdentifiers", [])]
    return [{
        "id": f"google-books:{data.get('id', '')}",
        "title": vi.get("title", ""),
        "authors": authors,
        "year": year,
        "abstract": vi.get("description", ""),
        "citation_count": None,
        "source_type": "book",
        "venue": vi.get("publisher", ""),
        "external_ids": {"isbn": isbn_list},
        "source": "google-books",
        "url": vi.get("infoLink", ""),
    }]


# --- CNKI ---

def _get_openalex_config():
    sources = load_sources()
    for s in sources["sources"]:
        if s["id"] == "openalex":
            return s
    return None


def _try_dokobot_search(query, site, limit=5):
    dokobot_cmd = os.environ.get("DOKOBOT_CMD")
    if not dokobot_cmd:
        return []
    try:
        result = subprocess.run(
            [dokobot_cmd, "search", site, query, "--limit", str(limit)],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            return []
        data = json.loads(result.stdout)
        if isinstance(data, list):
            return data
    except (json.JSONDecodeError, subprocess.TimeoutExpired, FileNotFoundError, OSError):
        pass
    return []


def _dedup_by_title(results):
    seen = set()
    unique = []
    for r in results:
        t = r.get("title", "").strip().lower()
        if t and t not in seen:
            seen.add(t)
            unique.append(r)
    return unique


def _works_lookup_by_doi(config, doi):
    tc = get_tool_config(config)
    clean_doi = doi.replace("https://doi.org/", "").strip()
    url = f"{config['api']['base']}/works/doi:{urllib.parse.quote(clean_doi, safe='')}"
    work = json.loads(http_get(url, rate_limit_delay_ms=tc["rate_limit_delay_ms"], max_retries=tc["max_retries"], timeout=tc["timeout"]))
    return [openalex_work_to_entry(work)]


def search_cnki(config, query, limit=10, year_from=None, lang=None):
    oa_config = _get_openalex_config()
    if not oa_config:
        return []
    results = search_openalex(oa_config, query, limit=limit, year_from=year_from, lang="zh")
    for r in results:
        r["id"] = r["id"].replace("openalex:", "cnki:")
        r["source"] = "cnki"
        r["source_note"] = "via OpenAlex (CNKI 无公开 API)"
    dokobot_results = _try_dokobot_search(query, "cnki.net", limit=max(3, limit // 3))
    for dr in dokobot_results:
        dr["source"] = "cnki"
        dr["source_note"] = "via dokobot (CNKI 网页抓取)"
    if dokobot_results:
        results = _dedup_by_title(results + dokobot_results)
    return results


def cite_cnki(config, paper_id, direction):
    oa_config = _get_openalex_config()
    if not oa_config:
        return []
    results = cite_openalex(oa_config, paper_id, direction)
    for r in results:
        r["id"] = r["id"].replace("openalex:", "cnki:")
        r["source"] = "cnki"
        r["source_note"] = "via OpenAlex"
    return results


def lookup_cnki(config, paper_id):
    oa_config = _get_openalex_config()
    if not oa_config:
        return []
    if paper_id.startswith("10.") or "doi.org" in paper_id:
        results = _works_lookup_by_doi(oa_config, paper_id)
    else:
        results = lookup_openalex(oa_config, paper_id)
    for r in results:
        r["id"] = r["id"].replace("openalex:", "cnki:")
        r["source"] = "cnki"
        r["source_note"] = "via OpenAlex"
    return results


# --- 万方 ---

def search_wanfang(config, query, limit=10, year_from=None, lang=None):
    oa_config = _get_openalex_config()
    if not oa_config:
        return []
    results = search_openalex(oa_config, query, limit=limit, year_from=year_from, lang="zh")
    for r in results:
        r["id"] = r["id"].replace("openalex:", "wanfang:")
        r["source"] = "wanfang"
        r["source_note"] = "via OpenAlex (万方 无公开 API)"
    dokobot_results = _try_dokobot_search(query, "wanfangdata.com.cn", limit=max(3, limit // 3))
    for dr in dokobot_results:
        dr["source"] = "wanfang"
        dr["source_note"] = "via dokobot (万方 网页抓取)"
    if dokobot_results:
        results = _dedup_by_title(results + dokobot_results)
    return results


def cite_wanfang(config, paper_id, direction):
    oa_config = _get_openalex_config()
    if not oa_config:
        return []
    results = cite_openalex(oa_config, paper_id, direction)
    for r in results:
        r["id"] = r["id"].replace("openalex:", "wanfang:")
        r["source"] = "wanfang"
        r["source_note"] = "via OpenAlex"
    return results


def lookup_wanfang(config, paper_id):
    oa_config = _get_openalex_config()
    if not oa_config:
        return []
    if paper_id.startswith("10.") or "doi.org" in paper_id:
        results = _works_lookup_by_doi(oa_config, paper_id)
    else:
        results = lookup_openalex(oa_config, paper_id)
    for r in results:
        r["id"] = r["id"].replace("openalex:", "wanfang:")
        r["source"] = "wanfang"
        r["source_note"] = "via OpenAlex"
    return results


# --- AnySearch ---

def _read_anysearch_command():
    runtime_path = os.path.join(ANYSEARCH_SKILL_DIR, "runtime.conf")
    if os.path.exists(runtime_path):
        with open(runtime_path, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("Command:"):
                    command = line.split(":", 1)[1].strip()
                    if command:
                        return shlex.split(command)
    node_script = os.path.join(ANYSEARCH_SKILL_DIR, "scripts", "anysearch_cli.js")
    return ["node", node_script]


def _run_anysearch(args, timeout=90):
    cmd = _read_anysearch_command() + args
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as e:
        print(json.dumps({"error": f"AnySearch 调用失败: {e}"}, ensure_ascii=False))
        sys.exit(1)
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        print(json.dumps({"error": f"AnySearch 返回错误: {message}"}, ensure_ascii=False))
        sys.exit(result.returncode)
    return result.stdout


def _url_domain(url):
    try:
        return urllib.parse.urlparse(url).netloc
    except ValueError:
        return ""


def _infer_anysearch_source_type(url, text):
    domain = _url_domain(url).lower()
    lower_text = text.lower()
    if "github.com" in domain:
        return "code"
    if "arxiv.org" in domain or "doi.org" in domain or "aclanthology.org" in domain:
        return "preprint" if "arxiv.org" in domain else "paper-or-report"
    if url.lower().endswith(".pdf") or "/pdf" in url.lower():
        return "paper-or-report"
    if "reddit.com" in domain or "zhihu.com" in domain:
        return "discussion"
    if "survey" in lower_text or "journal" in lower_text or "proceedings" in lower_text:
        return "paper-or-report"
    return "web-page"


def _extract_anysearch_year(text):
    date_match = re.search(r"\bdate:\s*.*?\b((?:19|20)\d{2})\b", text, flags=re.IGNORECASE)
    if date_match:
        return int(date_match.group(1))
    match = re.search(r"\b((?:19|20)\d{2})\b", text)
    return int(match.group(1)) if match else None


def _extract_anysearch_year_from_url(url):
    match = re.search(r"arxiv\.org/(?:abs|html|pdf)/(\d{2})(\d{2})\.", url)
    if match:
        yy = int(match.group(1))
        return 2000 + yy if yy < 90 else 1900 + yy
    return None


def parse_anysearch_results(markdown, query=""):
    entries = []
    blocks = re.split(r"(?m)^###\s+\d+\.\s+", markdown)
    for block in blocks[1:]:
        lines = [line.rstrip() for line in block.strip().splitlines()]
        if not lines:
            continue
        title = lines[0].strip()
        url = ""
        body_lines = []
        for line in lines[1:]:
            url_match = re.match(r"-\s+\*\*URL\*\*:\s*(\S+)", line)
            if url_match:
                url = url_match.group(1).strip()
                continue
            if line.strip():
                body_lines.append(re.sub(r"^-\s+", "", line.strip()))
        text = "\n".join(body_lines).strip()
        stable = url or f"{query}:{title}"
        digest = hashlib.sha1(stable.encode("utf-8", errors="ignore")).hexdigest()[:12]
        year = _extract_anysearch_year("\n".join([title, text]))
        if year is None:
            year = _extract_anysearch_year_from_url(url)
        entries.append({
            "id": f"anysearch:{digest}",
            "title": title,
            "authors": [],
            "year": year,
            "abstract": text,
            "citation_count": None,
            "source_type": _infer_anysearch_source_type(url, "\n".join([title, text])),
            "venue": _url_domain(url),
            "external_ids": {},
            "source": "anysearch",
            "url": url,
            "source_note": "via AnySearch deep web search; verify with Tier 1 metadata before treating as canonical",
        })
    return entries


def search_anysearch(config, query, limit=10, year_from=None, lang=None, content_types=None, freshness=None, domain=None, sub_domain=None):
    args = ["search", query, "--max_results", str(limit)]
    if content_types:
        args.extend(["--content_types", content_types])
    if freshness:
        args.extend(["--freshness", freshness])
    if domain:
        args.extend(["--domain", domain])
    if sub_domain:
        args.extend(["--sub_domain", sub_domain])
    elif domain == "academic":
        args.extend(["--sub_domain", "academic.search"])
    markdown = _run_anysearch(args, timeout=get_tool_config(config)["timeout"])
    return parse_anysearch_results(markdown, query=query)


def extract_anysearch(config, url):
    markdown = _run_anysearch(["extract", url], timeout=get_tool_config(config)["timeout"])
    return {
        "source": "anysearch",
        "url": url,
        "content_type": "markdown",
        "content_markdown": markdown,
    }


# --- Helpers ---

def safe_get(d, key, default=""):
    v = d.get(key) if isinstance(d, dict) else None
    return v if v is not None else default


def safe_venue(work):
    loc = work.get("primary_location")
    if not isinstance(loc, dict):
        return ""
    src = loc.get("source")
    if isinstance(src, dict):
        return src.get("display_name", "") or ""
    return src or ""


def openalex_abstract(work):
    abstract = work.get("abstract")
    if abstract:
        return abstract
    inverted = work.get("inverted_abstract_index")
    if not isinstance(inverted, dict):
        return ""
    positions = []
    for word, indexes in inverted.items():
        if not isinstance(indexes, list):
            continue
        for idx in indexes:
            if isinstance(idx, int):
                positions.append((idx, word))
    return " ".join(word for _, word in sorted(positions))


def normalize_source_type(pub_types):
    if not pub_types:
        return ""
    for t in pub_types:
        t = t.lower()
        if t in ("journalarticle", "journal-article", "article", "journal_article"):
            return "journal-article"
        if t in ("conferencepaper", "conference", "conference-paper"):
            return "conference-paper"
        if t in ("review", "literaturereview", "literature-review"):
            return "review"
        if t in ("preprint",):
            return "preprint"
    return pub_types[0]


def safe_parse_venue(paper):
    venue = paper.get("venue")
    if isinstance(venue, dict):
        return venue.get("name", "") or ""
    return venue or ""


def sort_by_citation(results):
    return sorted(results, key=lambda r: (r.get("citation_count") is None, -(r.get("citation_count") or 0)))


def apply_year_filter(results, year_from):
    if not year_from:
        return results
    return [r for r in results if r["year"] is not None and r["year"] >= year_from]


# --- CLI ---

def main():
    parser = argparse.ArgumentParser(description="统一学术搜索客户端")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # search
    sp = subparsers.add_parser("search", help="搜索文献")
    sp.add_argument("source", help="数据源 ID (semantic-scholar, openalex, arxiv, crossref, pubmed, google-books, cnki, wanfang, anysearch)")
    sp.add_argument("query", help="搜索查询")
    sp.add_argument("--limit", type=int, default=10, help="返回数量 (默认 10)")
    sp.add_argument("--year-from", type=int, default=None, help="起始年份过滤")
    sp.add_argument("--lang", default=None, help="语言过滤 (en, zh)")
    sp.add_argument("--content-types", default=None, help="AnySearch 内容类型过滤，如 web,doc,academic,code")
    sp.add_argument("--freshness", choices=["day", "week", "month", "year"], default=None, help="AnySearch 时间新鲜度过滤")
    sp.add_argument("--anysearch-domain", default=None, help="AnySearch 垂直领域，如 academic/code/legal")
    sp.add_argument("--anysearch-sub-domain", default=None, help="AnySearch 子领域，如 academic.search")

    # cite
    cp = subparsers.add_parser("cite", help="引用追踪")
    cp.add_argument("source", help="数据源 ID (semantic-scholar, openalex, pubmed, google-books, cnki, wanfang)")
    cp.add_argument("paper_id", help="论文 ID")
    cp.add_argument("--direction", required=True, choices=["forward", "backward"])

    # lookup
    lp = subparsers.add_parser("lookup", help="按 ID 查单篇论文详情")
    lp.add_argument("source", help="数据源 ID")
    lp.add_argument("paper_id", help="论文 ID (Semantic Scholar ID / OpenAlex ID / arXiv ID / DOI)")

    # extract
    ep = subparsers.add_parser("extract", help="提取网页全文")
    ep.add_argument("source", help="数据源 ID (anysearch)")
    ep.add_argument("url", help="网页 URL")

    args = parser.parse_args()

    config = load_source_config(args.source)

    if args.command == "search":
        if args.source not in SEARCH_FUNCS:
            print(json.dumps({
                "error": f"search 不支持数据源: {args.source}",
                "available": sorted(SEARCH_FUNCS.keys()),
            }, ensure_ascii=False))
            sys.exit(1)
        if args.source == "anysearch":
            results = SEARCH_FUNCS[args.source](
                config,
                args.query,
                limit=args.limit,
                year_from=args.year_from,
                lang=args.lang,
                content_types=args.content_types,
                freshness=args.freshness,
                domain=args.anysearch_domain,
                sub_domain=args.anysearch_sub_domain,
            )
        else:
            results = SEARCH_FUNCS[args.source](config, args.query, limit=args.limit, year_from=args.year_from, lang=args.lang)
            results = apply_year_filter(results, args.year_from)
        results = sort_by_citation(results)
        if args.limit:
            results = results[:args.limit]

    elif args.command == "cite":
        if args.source not in ("semantic-scholar", "openalex", "pubmed", "google-books", "cnki", "wanfang"):
            print(json.dumps({"error": f"cite 仅支持 semantic-scholar, openalex, pubmed, google-books, cnki, wanfang，不支持 {args.source}"}))
            sys.exit(1)
        results = CITE_FUNCS[args.source](config, args.paper_id, args.direction)
        results = sort_by_citation(results)

    elif args.command == "lookup":
        if args.source not in LOOKUP_FUNCS:
            print(json.dumps({
                "error": f"lookup 不支持数据源: {args.source}",
                "available": sorted(LOOKUP_FUNCS.keys()),
            }, ensure_ascii=False))
            sys.exit(1)
        results = LOOKUP_FUNCS[args.source](config, args.paper_id)

    elif args.command == "extract":
        if args.source != "anysearch":
            print(json.dumps({"error": f"extract 目前仅支持 anysearch，不支持 {args.source}"}, ensure_ascii=False))
            sys.exit(1)
        results = extract_anysearch(config, args.url)

    print(json.dumps(results, ensure_ascii=False, indent=2))


SEARCH_FUNCS = {
    "semantic-scholar": search_semantic_scholar,
    "openalex": search_openalex,
    "arxiv": search_arxiv,
    "crossref": search_crossref,
    "pubmed": search_pubmed,
    "google-books": search_google_books,
    "cnki": search_cnki,
    "wanfang": search_wanfang,
    "anysearch": search_anysearch,
}

CITE_FUNCS = {
    "semantic-scholar": cite_semantic_scholar,
    "openalex": cite_openalex,
    "pubmed": cite_pubmed,
    "google-books": cite_google_books,
    "cnki": cite_cnki,
    "wanfang": cite_wanfang,
}

LOOKUP_FUNCS = {
    "semantic-scholar": lookup_semantic_scholar,
    "openalex": lookup_openalex,
    "arxiv": lookup_arxiv,
    "crossref": lookup_crossref,
    "pubmed": lookup_pubmed,
    "google-books": lookup_google_books,
    "cnki": lookup_cnki,
    "wanfang": lookup_wanfang,
}

if __name__ == "__main__":
    main()
