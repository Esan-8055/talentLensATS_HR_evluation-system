import re
import fitz  # PyMuPDF

_GITHUB_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)?",
    re.IGNORECASE,
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_NON_NAME_WORDS = {
    "resume",
    "curriculum",
    "vitae",
    "cv",
    "profile",
    "summary",
    "objective",
    "contact",
    "experience",
    "education",
    "skills",
    "projects",
    "portfolio",
    "about",
    "work",
    "employment",
    "certifications",
    "achievements",
    "phone",
    "email",
    "address",
    "linkedin",
    "github",
}


def extract_candidate_info(text: str) -> dict:
    """
    Extract candidate name and email from resume text using a regex for email
    and a top-lines heuristic for the candidate's name.
    """
    if not text:
        return {"name": "", "email": ""}

    email_match = _EMAIL_RE.search(text)
    email = email_match.group(0).strip() if email_match else ""

    name = ""
    non_empty_lines = [line.strip() for line in text.splitlines() if line.strip()]
    for raw_line in non_empty_lines[:10]:
        # Split on common header separators (e.g., "John Doe | Software Engineer")
        candidate_part = re.split(r"\s*[|•—]\s*|\s+-\s+", raw_line, maxsplit=1)[0].strip()
        if not candidate_part or len(candidate_part) < 2 or len(candidate_part) > 50:
            continue

        lower_part = candidate_part.lower()
        if (
            "@" in candidate_part
            or "http://" in lower_part
            or "https://" in lower_part
            or "www." in lower_part
            or "github.com" in lower_part
            or "linkedin.com" in lower_part
        ):
            continue

        # Names should not contain digits (filters out phone numbers, dates, addresses)
        if any(ch.isdigit() for ch in candidate_part):
            continue

        words = candidate_part.split()
        if not (2 <= len(words) <= 4):
            continue

        normalized_words = [re.sub(r"[^a-z]", "", w.lower()) for w in words]
        if any(w in _NON_NAME_WORDS for w in normalized_words):
            continue

        # Every word should look like a name token (letters, optional ., ', -)
        if all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", w) for w in words):
            name = candidate_part.title() if candidate_part.isupper() else candidate_part
            break

    return {"name": name, "email": email}


def extract_text(path):
    text = ""
    with fitz.open(path) as doc:
        for page in doc:
            text += page.get_text()
    return text.strip()


def extract_github_links_from_text(text: str):
    if not text:
        return []
    matches = _GITHUB_URL_RE.findall(text)
    cleaned = []
    seen = set()
    for raw in matches:
        url = raw.rstrip(".,;:!?)\"'")
        if not url.lower().startswith("http"):
            url = "https://" + url
        key = url.lower().removesuffix(".git")
        if key not in seen:
            seen.add(key)
            cleaned.append(url)
    return cleaned


def extract_github_links_from_pdf(path: str):
    """
    Extract GitHub profile and repository URLs from both PDF hyperlink
    annotations and visible text.
    """
    links = []
    seen = set()
    text_parts = []

    def _add(url: str):
        norm = url.strip().rstrip(".,;:!?)\"'")
        if not norm.lower().startswith("http"):
            norm = "https://" + norm
        key = norm.lower().removesuffix(".git")
        if key not in seen:
            seen.add(key)
            links.append(norm)

    with fitz.open(path) as doc:
        for page in doc:
            text_parts.append(page.get_text())
            for link in page.get_links():
                uri = link.get("uri") or ""
                for match in _GITHUB_URL_RE.findall(uri):
                    _add(match)

    for match in extract_github_links_from_text("\n".join(text_parts)):
        _add(match)

    return links
