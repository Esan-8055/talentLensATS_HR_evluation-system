import os
import re
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import requests

from gemini_utils import (
    MODEL,
    SKILL_EQUIVALENCES,
    client,
    extract_json,
    normalize,
    semantic_skill_matching,
)

GITHUB_API_BASE = "https://api.github.com"
MAX_REPOS = 6
REQUEST_TIMEOUT = 10
MAX_README_CHARS = 2500

_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,99})$")
_RESERVED_PATHS = {
    "about", "explore", "features", "issues", "login", "marketplace",
    "new", "notifications", "orgs", "pricing", "pulls", "search",
    "settings", "signup", "sponsors", "topics", "trending",
}


def _github_headers(accept: str = "application/vnd.github+json") -> Dict[str, str]:
    headers = {
        "Accept": accept,
        "User-Agent": "ATS-Resume-Analyzer/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def parse_github_input(raw_input: str) -> Tuple[List[str], List[Tuple[str, str]]]:
    """
    Parse one or more GitHub usernames/profile URLs or owner/repo URLs.
    Returns (usernames, repos) where repos is a list of (owner, repo).
    """
    if not raw_input:
        return [], []

    tokens = [t.strip() for t in re.split(r"[\s,;]+", raw_input.strip()) if t.strip()]
    usernames: List[str] = []
    repos: List[Tuple[str, str]] = []
    seen_users = set()
    seen_repos = set()

    for token in tokens:
        owner = None
        repo = None

        if token.startswith(("http://", "https://")):
            parsed = urlparse(token)
            host = (parsed.netloc or "").lower()
            if host not in ("github.com", "www.github.com"):
                continue
            parts = [p for p in parsed.path.split("/") if p]
        elif token.lower().startswith(("github.com/", "www.github.com/")):
            parts = [p for p in token.split("/")[1:] if p]
        elif "/" in token:
            parts = [p for p in token.split("/") if p]
        else:
            parts = [token.lstrip("@")]

        if not parts:
            continue

        if len(parts) == 1:
            candidate = parts[0]
            if candidate.lower() in _RESERVED_PATHS or not _NAME_RE.match(candidate):
                continue
            key = candidate.lower()
            if key not in seen_users:
                seen_users.add(key)
                usernames.append(candidate)
        else:
            owner = parts[0]
            repo = parts[1].removesuffix(".git")
            if (
                owner.lower() in _RESERVED_PATHS
                or not _NAME_RE.match(owner)
                or not _NAME_RE.match(repo)
            ):
                continue
            key = (owner.lower(), repo.lower())
            if key not in seen_repos:
                seen_repos.add(key)
                repos.append((owner, repo))

    return usernames, repos


def _fetch_json(url: str) -> Tuple[object, str]:
    try:
        resp = requests.get(url, headers=_github_headers(), timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        return None, f"Network error contacting GitHub: {exc}"

    if resp.status_code == 404:
        return None, "GitHub user or repository not found (must be public)."
    if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
        return None, "GitHub API rate limit exceeded. Add a GITHUB_TOKEN to .env or try again later."
    if resp.status_code >= 400:
        return None, f"GitHub API error (HTTP {resp.status_code})."

    try:
        return resp.json(), ""
    except ValueError:
        return None, "Invalid JSON received from GitHub API."


def _fetch_readme_text(owner: str, repo: str) -> str:
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/readme"
    try:
        resp = requests.get(
            url,
            headers=_github_headers(accept="application/vnd.github.raw+json"),
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code == 200 and resp.text:
            # Strip basic markdown noise while keeping tech keywords readable
            text = re.sub(r"!\[.*?\]\(.*?\)", " ", resp.text)
            text = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", text)
            text = re.sub(r"\s+", " ", text).strip()
            return text[:MAX_README_CHARS]
    except requests.RequestException:
        pass
    return ""


def _enrich_repo(meta: dict) -> dict:
    full_name = meta.get("full_name", "")
    parts = full_name.split("/")
    owner = parts[0] if len(parts) == 2 else ""
    repo = parts[1] if len(parts) == 2 else ""

    languages: List[str] = []
    if owner and repo:
        lang_data, _ = _fetch_json(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/languages")
        if isinstance(lang_data, dict):
            languages = [
                lang for lang, _ in sorted(lang_data.items(), key=lambda x: x[1], reverse=True)
            ]

    if not languages and meta.get("language"):
        languages = [meta["language"]]

    readme_text = _fetch_readme_text(owner, repo) if (owner and repo) else ""

    return {
        "name": meta.get("name") or repo,
        "full_name": full_name,
        "url": meta.get("html_url") or f"https://github.com/{full_name}",
        "description": meta.get("description") or "",
        "languages": languages,
        "topics": list(meta.get("topics") or []),
        "stars": int(meta.get("stargazers_count") or 0),
        "updated_at": (meta.get("updated_at") or "")[:10],
        "readme_snippet": readme_text,
    }


def fetch_github_repositories(raw_input: str, max_repos: int = MAX_REPOS) -> Tuple[List[dict], List[str]]:
    """
    Fetch public repositories for the parsed GitHub usernames and/or repo URLs.
    Returns (enriched_repos, errors).
    """
    usernames, explicit_repos = parse_github_input(raw_input)
    if not usernames and not explicit_repos:
        return [], ["Please enter a valid GitHub profile URL, username, or repository URL."]

    errors: List[str] = []
    raw_metas: List[dict] = []
    seen_full_names = set()

    for owner, repo in explicit_repos:
        if len(raw_metas) >= max_repos:
            break
        data, err = _fetch_json(f"{GITHUB_API_BASE}/repos/{owner}/{repo}")
        if err:
            errors.append(f"{owner}/{repo}: {err}")
            continue
        if isinstance(data, dict):
            fn = (data.get("full_name") or "").lower()
            if fn and fn not in seen_full_names:
                seen_full_names.add(fn)
                raw_metas.append(data)

    for username in usernames:
        remaining = max_repos - len(raw_metas)
        if remaining <= 0:
            break
        per_page = min(max(remaining * 2, 10), 30)
        data, err = _fetch_json(
            f"{GITHUB_API_BASE}/users/{username}/repos?sort=pushed&direction=desc&per_page={per_page}"
        )
        if err:
            errors.append(f"@{username}: {err}")
            continue
        if not isinstance(data, list):
            errors.append(f"@{username}: Unexpected response from GitHub.")
            continue

        # Prefer non-fork repos first; fall back to forks only if none exist
        non_forks = [r for r in data if not r.get("fork")]
        candidates = non_forks if non_forks else data
        # Prioritize recently updated repos that have a description/language
        candidates.sort(
            key=lambda r: (
                bool(r.get("description")),
                int(r.get("stargazers_count") or 0),
                r.get("pushed_at") or "",
            ),
            reverse=True,
        )
        for repo_meta in candidates:
            if len(raw_metas) >= max_repos:
                break
            fn = (repo_meta.get("full_name") or "").lower()
            if fn and fn not in seen_full_names:
                seen_full_names.add(fn)
                raw_metas.append(repo_meta)

    enriched = [_enrich_repo(meta) for meta in raw_metas]
    if not enriched and not errors:
        errors.append("No public repositories found.")
    return enriched, errors


def _skill_in_text(skill: str, text_lower: str) -> bool:
    s = skill.lower().strip()
    if not s:
        return False
    escaped = re.escape(s)
    # Match whole token while supporting symbols like C++, C#, Node.js, CI/CD
    pattern = rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
    return bool(re.search(pattern, text_lower))


def _extract_deterministic_repo_skills(repo: dict, jd_skills: List[str]) -> List[str]:
    skills: List[str] = []
    seen = set()

    def _add(item: str):
        norm = normalize(item)
        if norm and norm not in seen:
            seen.add(norm)
            skills.append(item)

    for lang in repo.get("languages", []):
        _add(lang)
    for topic in repo.get("topics", []):
        _add(topic.replace("-", " "))

    searchable_text = " ".join([
        repo.get("name", "").replace("-", " ").replace("_", " "),
        repo.get("description", ""),
        repo.get("readme_snippet", ""),
    ]).lower()

    for jd_skill in jd_skills:
        if _skill_in_text(jd_skill, searchable_text):
            _add(jd_skill)

    # Also detect equivalent technologies (e.g. "PostgreSQL" matching JD's "SQL")
    for canonical, aliases in SKILL_EQUIVALENCES.items():
        for term in [canonical, *aliases]:
            if _skill_in_text(term, searchable_text):
                _add(term)

    return skills


def _evaluate_repos_with_gemini(repos: List[dict], jd_text: str, jd_skills: List[str]) -> dict:
    """
    Single Gemini call across all fetched repositories to extract implicit skills
    and score each repository's relevance against the job description.
    """
    if not repos or not jd_text:
        return {"projects": {}, "overall_summary": "", "jd_skills_fallback": []}

    compact_repos = []
    for r in repos:
        compact_repos.append({
            "full_name": r["full_name"],
            "description": r["description"][:300],
            "languages": r["languages"][:8],
            "topics": r["topics"][:10],
            "readme_excerpt": r["readme_snippet"][:900],
        })

    prompt = f"""
Analyze these GitHub repositories against the job description.

Return ONLY raw JSON:
{{
  "jd_skills": [],
  "projects": [
    {{
      "full_name": "owner/repo",
      "detected_skills": [],
      "relevance_score": 0,
      "reason": ""
    }}
  ],
  "overall_summary": ""
}}

Rules:
- Score relevance_score from 0 to 100 based on how strongly the project demonstrates skills/domain relevant to the JD.
- In detected_skills, list concrete technical skills, frameworks, languages, databases, cloud, or tools evident from the repo metadata or README.
- Only include jd_skills if you need to extract technical skills from the JD.
- Keep reason to 1 concise sentence.
- Keep overall_summary to 1-2 concise sentences.

JOB DESCRIPTION:
{jd_text[:2500]}

KNOWN JD SKILLS:
{jd_skills}

REPOSITORIES:
{compact_repos}
"""
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt,
        )
        data = extract_json(response.text)
        project_map = {}
        for item in data.get("projects", []):
            fn = (item.get("full_name") or "").lower()
            if fn:
                project_map[fn] = item
        return {
            "projects": project_map,
            "overall_summary": (data.get("overall_summary") or "").strip(),
            "jd_skills_fallback": list(data.get("jd_skills") or []),
        }
    except Exception:
        return {"projects": {}, "overall_summary": "", "jd_skills_fallback": []}


def analyze_github_projects(raw_input: str, jd_text: str, jd_skills: List[str] | None = None) -> dict:
    """
    Fetch GitHub repositories from a profile URL/username or repo URL(s) and
    score them against the provided Job Description.
    """
    repos, errors = fetch_github_repositories(raw_input)
    if not repos:
        return {
            "github_input": raw_input.strip(),
            "overall_score": 0,
            "skill_coverage_score": 0,
            "top_repo_score": 0,
            "summary": errors[0] if errors else "No GitHub repositories could be analyzed.",
            "errors": errors,
            "repos": [],
            "matched_skills": [],
            "partial_matches": [],
            "missing_skills": list(jd_skills or []),
            "all_detected_skills": [],
        }

    known_jd_skills = list(jd_skills or [])
    ai_result = _evaluate_repos_with_gemini(repos, jd_text, known_jd_skills)
    ai_projects = ai_result["projects"]

    if not known_jd_skills and ai_result["jd_skills_fallback"]:
        known_jd_skills = ai_result["jd_skills_fallback"]

    all_repo_skills: List[str] = []
    seen_all_skills = set()
    analyzed_repos: List[dict] = []

    for repo in repos:
        fn_key = repo["full_name"].lower()
        ai_entry = ai_projects.get(fn_key, {})

        det_skills = _extract_deterministic_repo_skills(repo, known_jd_skills)
        ai_skills = list(ai_entry.get("detected_skills") or [])

        combined_skills: List[str] = []
        seen_repo_skills = set()
        for s in det_skills + ai_skills:
            norm = normalize(str(s))
            if norm and norm not in seen_repo_skills:
                seen_repo_skills.add(norm)
                combined_skills.append(str(s).strip())
            if norm and norm not in seen_all_skills:
                seen_all_skills.add(norm)
                all_repo_skills.append(str(s).strip())

        match_info = semantic_skill_matching(combined_skills, known_jd_skills)
        skill_score = match_info["similarity_score"]

        ai_rel = ai_entry.get("relevance_score")
        has_ai_score = isinstance(ai_rel, (int, float))
        if has_ai_score:
            ai_rel_clamped = max(0, min(100, int(round(ai_rel))))
            if known_jd_skills:
                repo_score = round(skill_score * 0.70 + ai_rel_clamped * 0.30)
            else:
                repo_score = ai_rel_clamped
        else:
            repo_score = skill_score

        analyzed_repos.append({
            "name": repo["name"],
            "full_name": repo["full_name"],
            "url": repo["url"],
            "description": repo["description"],
            "languages": repo["languages"],
            "topics": repo["topics"],
            "stars": repo["stars"],
            "updated_at": repo["updated_at"],
            "detected_skills": combined_skills,
            "matched_skills": match_info["matched_skills"],
            "partial_matches": match_info["partial_matches"],
            "missing_skills": match_info["missing_skills"],
            "skill_match_score": skill_score,
            "relevance_score": max(0, min(100, int(round(ai_rel)))) if has_ai_score else None,
            "match_score": repo_score,
            "reason": (ai_entry.get("reason") or "").strip(),
        })

    analyzed_repos.sort(key=lambda r: (r["match_score"], len(r["matched_skills"]), r["stars"]), reverse=True)

    portfolio_match = semantic_skill_matching(all_repo_skills, known_jd_skills)
    skill_coverage_score = portfolio_match["similarity_score"]

    top_scores = [r["match_score"] for r in analyzed_repos[:3]]
    top_repo_score = round(sum(top_scores) / len(top_scores)) if top_scores else 0

    if known_jd_skills:
        overall_score = round(skill_coverage_score * 0.60 + top_repo_score * 0.40)
    else:
        overall_score = top_repo_score

    summary = ai_result["overall_summary"]
    if not summary:
        summary = (
            f"Analyzed {len(analyzed_repos)} GitHub "
            f"{'repository' if len(analyzed_repos) == 1 else 'repositories'}: "
            f"{len(portfolio_match['matched_skills'])} full and "
            f"{len(portfolio_match['partial_matches'])} partial JD skill matches."
        )

    return {
        "github_input": raw_input.strip(),
        "overall_score": overall_score,
        "skill_coverage_score": skill_coverage_score,
        "top_repo_score": top_repo_score,
        "summary": summary,
        "errors": errors,
        "repos": analyzed_repos,
        "matched_skills": portfolio_match["matched_skills"],
        "partial_matches": portfolio_match["partial_matches"],
        "missing_skills": portfolio_match["missing_skills"],
        "all_detected_skills": all_repo_skills,
    }
