"""Regenerate the team contribution analytics shown in docs/team/contributions.md.

Reads the Git history of one revision (by default the pinned analysis cutoff, so a rerun gives
the same numbers) and the cached pull-request data, then writes:

- ``docs/contribution-data/commits.csv``: one row per non-merge commit, with its member,
  category, layers and line counts;
- ``docs/contribution-data/summary.json``: every number the page and the charts show;
- ``docs/assets/contributions/*.svg``: the charts (light and dark mode);
- the blocks of ``docs/team/contributions.md`` between ``<!-- contrib:NAME:start -->`` and
  ``<!-- contrib:NAME:end -->``.

Standard library only. Usage (from the repository root)::

    python scripts/generate_contributions.py                 # pinned cutoff, cached PR data
    python scripts/generate_contributions.py --rev develop   # analyse a newer develop
    python scripts/generate_contributions.py --refresh-prs   # re-download PR data with `gh`

Methodology and limitations are described on that page ("Methodology and limitations").
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "docs" / "contribution-data"
CHART_DIR = ROOT / "docs" / "assets" / "contributions"
PAGE = ROOT / "docs" / "team" / "contributions.md"
PR_CACHE = DATA_DIR / "pull_requests.json"

# Last develop commit before the README redesign: the documentation change itself is not counted.
CUTOFF_REV = "1690044197b31c0d03af575370dbe2e2440e759d"
NL = chr(10)  # files are written with LF on every OS (.gitattributes)
LOCAL_TZ = timezone(timedelta(hours=7))  # the team works in Vietnam (UTC+7)

# ---------------------------------------------------------------- identities

MEMBERS = ("phu", "cuong", "hoang")
MEMBER_NAME = {
    "phu": "Lê Hoàng Thiên Phú",
    "cuong": "Bùi Tiến Cường",
    "hoang": "Nguyễn Hải Hoàng",
}
MEMBER_LOGINS = {
    "phu": ("thienphu7",),
    "cuong": ("cuongwork",),
    "hoang": ("hoang9605", "hoang9605-2"),
}
# Git author names seen in the history. Each name was checked against its author e-mail: every
# name maps to one person's addresses only (the e-mails are not repeated here).
AUTHOR_NAMES = {
    "thienphu7": "phu",
    "Hoang Thien Phu Le": "phu",
    "Bui Tien Cuong": "cuong",
    "cuongwork": "cuong",
    "hoang9605": "hoang",
    "hoang9605-2": "hoang",
}
BOT_NAMES = {"copilot-swe-agent[bot]"}
LOGIN_MEMBER = {login: m for m, logins in MEMBER_LOGINS.items() for login in logins}

COLORS_LIGHT = {"phu": "#2a78d6", "cuong": "#eb6834", "hoang": "#1baf7a"}
COLORS_DARK = {"phu": "#3987e5", "cuong": "#d95926", "hoang": "#199e70"}

# ---------------------------------------------------------------- file rules

# Generated, vendored, binary or lock files: counted as touched, never as substantive lines.
EXCLUDED_PATTERNS = (
    r"(^|/)uv\.lock$",
    r"(^|/)package-lock\.json$",
    r"^data/ontology/generated/",
    r"^data/schemas/.*\.json$",
    r"^backend/app/prompts/extraction/v\d+/system\.md$",
    r"^data/forms/tirads-acr-2017/(generated/|schemas/.*\.json$|prompts/extraction/v\d+/system\.md$)",
    r"\.(woff2?|ttf|png|jpe?g|webp|gif|mp4|webm|mp3|wav|ico|pdf)$",
    r"^ui/public/media/",
    r"^video/voice/",
)

# Architectural layer of a path: first match wins.
LAYERS: tuple[tuple[str, str], ...] = (
    ("Tests", r"^backend/tests/|\.test\.jsx?$"),
    ("Web UI", r"^ui/(?!public/media/)"),
    ("Intro film", r"^video/|^ui/public/media/"),
    ("Domain logic", r"^backend/app/domain/"),
    ("Ontology & data", r"^backend/app/(ontology|forms/tirads|prompts)/|^data/"),
    ("Adapters & storage", r"^backend/app/adapters/|^backend/migrations/|^alembic\.ini$"),
    ("API & services", r"^backend/app/"),
    ("Evaluation", r"^eval/|^notebooks/"),
    ("Documentation", r"^docs/|\.md$|^LICENSE$"),
    ("Infra & tooling", r".*"),
)
LAYER_ORDER = tuple(name for name, _ in LAYERS)

# Product features, for the ownership matrix and the feature-to-contributor table.
FEATURES: tuple[tuple[str, str, str], ...] = (
    (
        "voice_commands",
        "Voice commands (wake word)",
        r"domain/(dictation|common)/commands\.py|tests/.*command|workspace/noduleStep|audio/cue\.js",
    ),
    (
        "voice_profiles",
        "Voice profiles & enrollment reading",
        r"domain/(tirads/)?dictation/(voice|enrollment)\.py|services/(voice_profiles|enrollment)\.py"
        r"|api/v1/voice_|schemas/voice_profiles|VoiceEnrollment|EnrollmentResult|useEnrollment"
        r"|voiceProfile|saveProposals|tests/.*(voice_profile|enrollment)",
    ),
    (
        "auth",
        "Accounts & voice-data consent",
        r"api/v1/(auth|consents)\.py|services/auth\.py|core/passwords|schemas/auth|messages/consent"
        r"|views/(Auth|Consent)|views/auth\.css|ui/src/auth\.js|UserMenu|tests/.*(auth|consent)"
        r"|adr/0009",
    ),
    (
        "slm",
        "SLM (local LLM) extraction",
        r"adapters/slm/|services/slm\.py|slm_merge|backend/app/prompts/|^data/forms/tirads-acr-2017/prompts/|^eval/(slm|llm)/"
        r"|slm-benchmark|tests/.*slm",
    ),
    (
        "asr",
        "Speech recognition & audio pipeline",
        r"adapters/asr/|services/(asr_engines|dictation)\.py|api/v1/(asr|transcriptions)\.py"
        r"|schemas/asr|ui/src/audio/|pcm-worklet|DictationControl|AudioSettings|^eval/asr/"
        r"|asr-|vad-|gipformer|adr/0010|tests/.*(asr|vad|biasing|speech_gate|pcm)",
    ),
    (
        "extraction",
        "Rule-based dictation extraction",
        r"domain/(tirads/)?dictation/|domain/findings/|domain/tirads/(fields|layout)\.py"
        r"|domain/common/(fields|registry|text|extraction_result)\.py|tests/.*(extraction|lexicon|dictation|text)"
        r"|manual-tests|repeat-merge|merge-policy|fullstack-oracle|adr/0007",
    ),
    (
        "tirads",
        "ACR TI-RADS ontology, scoring & department rules",
        r"domain/tirads/(?!render\.py)|backend/app/(ontology|forms/tirads)/|^data/ontology/|^data/schemas/|docs/ontology"
        r"|^data/forms/tirads-acr-2017/(ontology|schemas/|generated/)"
        r"|adr/000[45]|tests/.*(tirads|scoring|ontology|rules|validation)",
    ),
    (
        "storage",
        "PostgreSQL persistence & migrations",
        r"adapters/storage/|^backend/migrations/|alembic\.ini|docker/pgadmin|manage\.py"
        r"|adr/0006|tests/.*storage",
    ),
    (
        "patients",
        "Patients by PID, case list & study history",
        r"adapters/patients/|services/seed\.py|views/CaseList|NewCaseDialog|PatientHistory|PidChip"
        r"|adr/0008|tests/.*(patient|seed|history)",
    ),
    (
        "report",
        "Report templates, completion & A4 print",
        r"domain/report/|domain/(tirads/render|lungrads/(render|template))\.py|services/reports(\.py|/)|api/v1/(reports|catalog)\.py|schemas/(reports|templates"
        r"|findings|assessment|extraction)|^data/(forms/tirads-acr-2017/)?templates/|views/Preview|workspace/(ReportPanel"
        r"|Dialogs)|tests/.*report",
    ),
    (
        "workspace",
        "Reporting workspace UI",
        r"views/Workspace|ui/src/workspace/|ui/src/rads/|ui/src/components/|ui/src/(styles|fonts)\.css"
        r"|ui/public/fonts|ui/src/(App|main|api|util|prefs)\.jsx?|adr/0002",
    ),
    ("landing", "Landing page", r"views/Landing|views/landing\.css|^ui/public/assets/"),
    ("film", "Intro film (narrated, rendered)", r"^video/|^ui/public/media/"),
    ("platform", "Platform, CI, Docker & conventions", r".*"),
)
FEATURE_LABEL = {key: label for key, label, _ in FEATURES}

CATEGORY_ORDER = (
    "Feature development",
    "Bug fixing",
    "UI/UX improvement",
    "Refactoring",
    "Testing",
    "Research & evaluation",
    "Documentation",
    "Infrastructure & maintenance",
)
UI_POLISH_WORDS = re.compile(
    r"\b(redesign|polish|style|styled|calmer|colou?r|align|layout|dropdown|simpler|drop the|hide"
    r"|remove the)\b",
    re.IGNORECASE,
)

# ---------------------------------------------------------------- data model


@dataclass
class FileChange:
    """One file in one commit."""

    path: str
    added: int
    deleted: int
    binary: bool
    excluded: bool


@dataclass
class Commit:
    """One non-merge commit of the analysed revision."""

    sha: str
    member: str
    author_name: str
    committer: str
    authored: datetime
    subject: str
    coauthors: list[str]
    files: list[FileChange] = field(default_factory=list)
    category: str = ""
    category_rule: str = ""

    @property
    def day(self) -> date:
        """Author date in the team's time zone."""
        return self.authored.astimezone(LOCAL_TZ).date()

    @property
    def added(self) -> int:
        """Substantive lines added (excluded files left out)."""
        return sum(f.added for f in self.files if not f.excluded)

    @property
    def deleted(self) -> int:
        """Substantive lines deleted (excluded files left out)."""
        return sum(f.deleted for f in self.files if not f.excluded)

    @property
    def conv_type(self) -> str:
        """Conventional Commit type, or an empty string."""
        match = re.match(r"^(\w+)(\(([^)]*)\))?!?:", self.subject)
        return match.group(1).lower() if match else ""

    @property
    def conv_scope(self) -> str:
        """Conventional Commit scope, or an empty string."""
        match = re.match(r"^\w+\(([^)]*)\)", self.subject)
        return match.group(1).lower() if match else ""


# ---------------------------------------------------------------- git


def run_git(*args: str) -> str:
    """Run git in the repository root and return stdout."""
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout


def resolve_rename(path: str) -> str:
    """Return the destination of a numstat rename (``a/{b => c}/d`` or ``a => b``)."""
    if "=>" not in path:
        return path
    if "{" in path:
        return re.sub(r"\{[^{}]*? => ([^{}]*?)\}", r"\1", path).replace("//", "/")
    return path.split(" => ")[1]


def is_excluded(path: str) -> bool:
    """True for generated, vendored, binary and lock files."""
    return any(re.search(p, path) for p in EXCLUDED_PATTERNS)


def read_commits(rev: str) -> tuple[list[Commit], list[dict[str, str]], list[str]]:
    """Read non-merge commits (with numstat), merge commits and bot commits of ``rev``."""
    fmt = (
        "%x1e%H%x1f%an%x1f%cn%x1f%aI%x1f%s%x1f%(trailers:key=Co-authored-by,valueonly,separator=;)"
    )
    out = run_git("log", rev, "--no-merges", "--numstat", "-M", f"--format={fmt}")
    commits: list[Commit] = []
    bots: list[str] = []
    for block in out.split("\x1e")[1:]:
        header, _, body = block.partition("\n")
        sha, author, committer, authored, subject, trailers = header.split("\x1f")
        if author in BOT_NAMES:
            bots.append(sha)
            continue
        if author not in AUTHOR_NAMES:
            raise SystemExit(f"unknown author {author!r} in {sha[:7]}: add it to AUTHOR_NAMES")
        commit = Commit(
            sha=sha,
            member=AUTHOR_NAMES[author],
            author_name=author,
            committer=committer,
            authored=datetime.fromisoformat(authored),
            subject=subject,
            coauthors=[t.strip() for t in trailers.split(";") if t.strip()],
        )
        for line in body.splitlines():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            added, deleted, raw_path = parts
            path = resolve_rename(raw_path)
            binary = added == "-"
            commit.files.append(
                FileChange(
                    path=path,
                    added=0 if binary else int(added),
                    deleted=0 if binary else int(deleted),
                    binary=binary,
                    excluded=binary or is_excluded(path),
                )
            )
        commits.append(commit)
    merges = []
    merge_out = run_git("log", rev, "--merges", "--format=%H%x1f%an%x1f%cn%x1f%aI%x1f%s")
    for line in merge_out.splitlines():
        sha, author, committer, authored, subject = line.split("\x1f")
        merges.append(
            {
                "sha": sha,
                "author": author,
                "committer": committer,
                "at": authored,
                "subject": subject,
            }
        )
    return commits, merges, bots


# ---------------------------------------------------------------- classification


def layer_of(path: str) -> str:
    """Architectural layer of a path."""
    return next(name for name, pattern in LAYERS if re.search(pattern, path))


def feature_of(path: str) -> str:
    """Product feature of a path."""
    return next(key for key, _, pattern in FEATURES if re.search(pattern, path))


def classify(commit: Commit) -> tuple[str, str]:
    """One work category per commit, and the rule that chose it (for the CSV)."""
    kind, scope = commit.conv_type, commit.conv_scope
    paths = [f.path for f in commit.files]
    all_eval = bool(paths) and all(p.startswith(("eval/", "notebooks/")) for p in paths)
    all_ui = bool(paths) and all(p.startswith("ui/") for p in paths)
    all_tests = bool(paths) and all(layer_of(p) == "Tests" for p in paths)
    if scope == "eval" or (all_eval and kind in {"feat", "fix", "docs"}):
        return "Research & evaluation", "eval scope or eval-only files"
    if kind == "test" or all_tests:
        return "Testing", "test type or test-only files"
    if kind == "docs":
        return "Documentation", "docs type"
    if kind == "refactor":
        return "Refactoring", "refactor type"
    if kind == "style":
        return "UI/UX improvement", "style type"
    if kind == "perf":
        return "Performance", "perf type"
    if kind in {"fix", "feat"} and all_ui and UI_POLISH_WORDS.search(commit.subject):
        return "UI/UX improvement", "heuristic: UI-only files and a presentation word"
    if kind == "fix":
        return "Bug fixing", "fix type"
    if kind == "feat":
        return "Feature development", "feat type"
    return "Infrastructure & maintenance", f"{kind or 'no'} type"


# ---------------------------------------------------------------- pull requests


def load_pull_requests(refresh: bool) -> list[dict]:
    """Pull requests from the cache, or from GitHub with ``gh`` when asked."""
    if refresh:
        fields = (
            "number,title,author,state,baseRefName,headRefName,createdAt,mergedAt,mergedBy,"
            "additions,deletions,changedFiles,reviews,mergeCommit,url"
        )
        raw = json.loads(
            subprocess.run(
                ["gh", "pr", "list", "--state", "all", "--limit", "500", "--json", fields],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            ).stdout
        )
        prs = [
            {
                "number": p["number"],
                "title": p["title"],
                "url": p["url"],
                "author": p["author"]["login"],
                "state": p["state"],
                "base": p["baseRefName"],
                "head": p["headRefName"],
                "created_at": p["createdAt"],
                "merged_at": p["mergedAt"],
                "merged_by": (p["mergedBy"] or {}).get("login"),
                "merge_commit": (p["mergeCommit"] or {}).get("oid"),
                "additions": p["additions"],
                "deletions": p["deletions"],
                "changed_files": p["changedFiles"],
                "reviews": [
                    {"author": r["author"]["login"], "state": r["state"]} for r in p["reviews"]
                ],
            }
            for p in raw
        ]
        prs.sort(key=lambda p: p["number"])
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        PR_CACHE.write_text(
            json.dumps(prs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline=NL
        )
    return json.loads(PR_CACHE.read_text(encoding="utf-8"))


def landed_in(rev: str, sha: str | None) -> bool:
    """True when a PR's merge commit is part of ``rev``."""
    if not sha:
        return False
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", sha, rev], cwd=ROOT, capture_output=True
    )
    return result.returncode == 0


# ---------------------------------------------------------------- analysis


def share(part: float, whole: float) -> float:
    """Percentage rounded to one decimal."""
    return round(100 * part / whole, 1) if whole else 0.0


def analyse(rev: str, refresh_prs: bool) -> dict:
    """Compute every number the page and the charts use."""
    sha = run_git("rev-parse", rev).strip()
    commits, merges, bots = read_commits(sha)
    for c in commits:
        c.category, c.category_rule = classify(c)
    prs = load_pull_requests(refresh_prs)
    for p in prs:
        p["landed"] = landed_in(sha, p.get("merge_commit"))

    first_day = min(c.day for c in commits)
    last_day = max(c.day for c in commits)
    days = [first_day + timedelta(n) for n in range((last_day - first_day).days + 1)]

    members: dict[str, dict] = {}
    for m in MEMBERS:
        mine = [c for c in commits if c.member == m]
        files = {f.path for c in mine for f in c.files}
        layer_commits: Counter[str] = Counter()
        layer_lines: Counter[str] = Counter()
        feature_commits: Counter[str] = Counter()
        feature_lines: Counter[str] = Counter()
        for c in mine:
            for layer in {layer_of(f.path) for f in c.files}:
                layer_commits[layer] += 1
            for feat in {feature_of(f.path) for f in c.files}:
                feature_commits[feat] += 1
            for f in c.files:
                if not f.excluded:
                    layer_lines[layer_of(f.path)] += f.added + f.deleted
                    feature_lines[feature_of(f.path)] += f.added + f.deleted
        authored = [p for p in prs if LOGIN_MEMBER.get(p["author"]) == m]
        reviews_given = [
            (p["number"], r["state"])
            for p in prs
            for r in p["reviews"]
            if LOGIN_MEMBER.get(r["author"]) == m and LOGIN_MEMBER.get(p["author"]) != m
        ]
        sizes = sorted(c.added + c.deleted for c in mine)
        members[m] = {
            "name": MEMBER_NAME[m],
            "logins": list(MEMBER_LOGINS[m]),
            "author_names": sorted({c.author_name for c in mine}),
            "commits": len(mine),
            "lines_added": sum(c.added for c in mine),
            "lines_deleted": sum(c.deleted for c in mine),
            "median_commit_lines": sizes[len(sizes) // 2] if sizes else 0,
            "largest_commit_lines": sizes[-1] if sizes else 0,
            "files_touched": len(files),
            "active_days": len({c.day for c in mine}),
            "first_commit": min(c.day for c in mine).isoformat() if mine else None,
            "last_commit": max(c.day for c in mine).isoformat() if mine else None,
            "commits_with_tests": sum(
                1 for c in mine if any(layer_of(f.path) == "Tests" for f in c.files)
            ),
            "prs_opened": len(authored),
            "prs_landed": sum(1 for p in authored if p["landed"]),
            "prs_open": sum(1 for p in authored if p["state"] == "OPEN"),
            "prs_closed_unmerged": sum(1 for p in authored if p["state"] == "CLOSED"),
            "reviews_given": len(reviews_given),
            "approvals_given": sum(1 for _, s in reviews_given if s == "APPROVED"),
            "prs_merged_by": sum(
                1 for p in prs if LOGIN_MEMBER.get(p.get("merged_by") or "") == m and p["landed"]
            ),
            "daily_commits": {d.isoformat(): sum(1 for c in mine if c.day == d) for d in days},
            "layer_commits": dict(layer_commits),
            "layer_lines": dict(layer_lines),
            "feature_commits": dict(feature_commits),
            "feature_lines": dict(feature_lines),
            "categories": dict(Counter(c.category for c in mine)),
        }

    total_commits = sum(v["commits"] for v in members.values())
    total_lines = sum(v["lines_added"] + v["lines_deleted"] for v in members.values())
    for v in members.values():
        v["commit_share"] = share(v["commits"], total_commits)
        v["line_share"] = share(v["lines_added"] + v["lines_deleted"], total_lines)

    review_edges: Counter[tuple[str, str]] = Counter()
    for p in prs:
        for r in p["reviews"]:
            a, b = LOGIN_MEMBER.get(r["author"]), LOGIN_MEMBER.get(p["author"])
            if a and b and a != b and r["state"] == "APPROVED":
                review_edges[(a, b)] += 1

    features = {}
    for key, label, _ in FEATURES:
        lines = {m: members[m]["feature_lines"].get(key, 0) for m in MEMBERS}
        counts = {m: members[m]["feature_commits"].get(key, 0) for m in MEMBERS}
        features[key] = {
            "label": label,
            "lines": lines,
            "commits": counts,
            "roles": ownership_roles(lines, counts),
            "evidence": feature_evidence(commits, key),
        }

    all_files = {f.path for c in commits for f in c.files}
    excluded_lines = sum(f.added + f.deleted for c in commits for f in c.files if f.excluded)
    return {
        "generated_from": {
            "rev": rev,
            "sha": sha,
            "commit_date": run_git("show", "-s", "--format=%aI", sha).strip(),
        },
        "period": {"first_day": first_day.isoformat(), "last_day": last_day.isoformat()},
        "days": [d.isoformat() for d in days],
        "totals": {
            "non_merge_commits": total_commits,
            "merge_commits": len(merges),
            "bot_commits": len(bots),
            "lines_substantive": total_lines,
            "lines_excluded": excluded_lines,
            "files_touched": len(all_files),
            "prs": len(prs),
            "prs_landed": sum(1 for p in prs if p["landed"]),
            "coauthor_trailers": dict(Counter(a for c in commits for a in c.coauthors)),
            "commits_with_coauthor_trailer": sum(1 for c in commits if c.coauthors),
        },
        "members": members,
        "review_edges": [
            {"reviewer": a, "author": b, "approvals": n}
            for (a, b), n in sorted(review_edges.items())
        ],
        "features": features,
        "commits": commits,  # removed before writing JSON
        "pull_requests": prs,
    }


def ownership_roles(lines: dict[str, int], counts: dict[str, int]) -> dict[str, str]:
    """Primary / Shared / Supporting / Minor / None per member, from line and commit shares.

    A member's weight is the mean of their share of the feature's substantive lines and of its
    commits, so one large import and many small fixes both count.
    """
    total_lines, total_commits = sum(lines.values()), sum(counts.values())
    if total_commits < 2:
        return {m: ("Insufficient evidence" if counts[m] else "None") for m in MEMBERS}
    weight = {
        m: (share(lines[m], total_lines) + share(counts[m], total_commits)) / 2 for m in MEMBERS
    }
    ranked = sorted(MEMBERS, key=lambda m: weight[m], reverse=True)
    roles = {}
    for m in MEMBERS:
        if counts[m] == 0:
            roles[m] = "None"
        elif weight[ranked[0]] < 60 and weight[m] >= 30:
            roles[m] = "Shared"
        elif m == ranked[0]:
            roles[m] = "Primary"
        elif weight[m] >= 15 or counts[m] >= 3:
            roles[m] = "Supporting"
        else:
            roles[m] = "Minor"
    return roles


def feature_evidence(commits: list[Commit], key: str) -> dict[str, list[dict[str, object]]]:
    """The two largest commits of each member in a feature (by substantive lines there)."""
    evidence: dict[str, list[dict[str, object]]] = {}
    for m in MEMBERS:
        scored = []
        for c in commits:
            if c.member != m:
                continue
            lines = sum(
                f.added + f.deleted for f in c.files if feature_of(f.path) == key and not f.excluded
            )
            touched = any(feature_of(f.path) == key for f in c.files)
            if touched:
                scored.append((lines, c))
        scored.sort(key=lambda t: t[0], reverse=True)
        evidence[m] = [{"sha": c.sha[:7], "subject": c.subject, "lines": n} for n, c in scored[:2]]
    return evidence


# ---------------------------------------------------------------- SVG helpers

MINUS = chr(0x2212)  # typographic minus in chart labels
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def svg_document(width: int, height: int, body: str, title: str) -> str:
    """Wrap chart elements in an SVG document with light and dark tokens."""
    series = ".f-{m}{{fill:{c}}}.k-{m}{{stroke:{c}}}"
    light_series = "".join(series.format(m=m, c=c) for m, c in COLORS_LIGHT.items())
    dark_series = "".join(series.format(m=m, c=c) for m, c in COLORS_DARK.items())
    style = (
        f"text{{font-family:{FONT}}}"
        ".bg{fill:#fcfcfb;stroke:#e4e3df}.t1{fill:#0b0b0b}.t2{fill:#52514e}.t3{fill:#8a8984}"
        ".grid{stroke:#ebeae6}.axis{stroke:#c9c8c3}.track{fill:#f0efeb}.lbl{fill:#ffffff}"
        ".h0{fill:#f0efeb}.h1{fill:#d7e6f8}.h2{fill:#a9c9ef}.h3{fill:#6fa3e2}.h4{fill:#2a78d6}"
        ".h5{fill:#174e93}.hl{fill:#0b0b0b}.hd{fill:#ffffff}.edge{stroke:#a3a29c}.arrow{fill:#a3a29c}"
        + light_series
        + "@media (prefers-color-scheme:dark){"
        ".bg{fill:#1a1a19;stroke:#33332f}.t1{fill:#f0efec}.t2{fill:#c3c2b7}.t3{fill:#8f8e86}"
        ".grid{stroke:#2c2c29}.axis{stroke:#4a4a45}.track{fill:#262624}.lbl{fill:#ffffff}"
        ".h0{fill:#262624}.h1{fill:#1d3350}.h2{fill:#22508a}.h3{fill:#2f6fc0}.h4{fill:#4f95e8}"
        ".h5{fill:#9cc5f5}.hl{fill:#f0efec}.hd{fill:#0b0b0b}.edge{stroke:#6d6c66}.arrow{fill:#6d6c66}"
        + dark_series
        + "}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title><style>{style}</style>"
        f'<rect class="bg" x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12"/>'
        f"{body}</svg>\n"
    )


def text(
    x: float,
    y: float,
    value: object,
    cls: str = "t1",
    size: int = 12,
    anchor: str = "start",
    weight: int = 400,
) -> str:
    """One text element."""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" font-size="{size}" text-anchor="{anchor}" '
        f'font-weight="{weight}">{escape(str(value))}</text>'
    )


def rect(x: float, y: float, w: float, h: float, cls: str, rx: float = 3, tip: str = "") -> str:
    """One rectangle with an optional hover title."""
    title = f"<title>{escape(tip)}</title>" if tip else ""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{h:.1f}" rx="{rx}" '
        f'class="{cls}">{title}</rect>'
    )


def heat_class(value: float, top: float) -> str:
    """Sequential step (h0-h5) of a value relative to the largest one."""
    if value <= 0:
        return "h0"
    return f"h{min(5, 1 + int(4 * value / top))}" if top else "h0"


def legend(x: float, y: float) -> str:
    """Member legend: a swatch and the full name for each member."""
    out, cx = [], x
    for m in MEMBERS:
        out.append(rect(cx, y - 10, 12, 12, f"f-{m}", 3))
        out.append(text(cx + 18, y, MEMBER_NAME[m], "t2", 12))
        cx += 30 + 7.2 * len(MEMBER_NAME[m])
    return "".join(out)


def fmt(n: int) -> str:
    """Thousands with a thin separator."""
    return f"{n:,}"


# ---------------------------------------------------------------- charts


def chart_overview_cards(s: dict) -> str:
    """Three member cards with the headline metrics."""
    width, card_w, gap = 960, 300, 15
    body = [
        text(24, 34, "Contribution overview", "t1", 17, weight=600),
        text(
            24,
            54,
            f"develop at {s['generated_from']['sha'][:7]} · non-merge commits · "
            "substantive lines exclude generated, lock and binary files",
            "t3",
            12,
        ),
    ]
    rows = (
        ("Commits", lambda v: f"{v['commits']}  ({v['commit_share']}%)"),
        (
            "Lines + / " + MINUS,
            lambda v: f"+{fmt(v['lines_added'])} / {MINUS}{fmt(v['lines_deleted'])}",
        ),
        ("Files touched", lambda v: str(v["files_touched"])),
        ("Active days", lambda v: f"{v['active_days']} of {len(s['days'])}"),
        ("PRs landed in develop", lambda v: str(v["prs_landed"])),
        ("PR reviews given", lambda v: str(v["reviews_given"])),
        ("Commits that touch tests", lambda v: str(v["commits_with_tests"])),
    )
    for i, m in enumerate(MEMBERS):
        v = s["members"][m]
        x = 24 + i * (card_w + gap)
        body.append(rect(x, 74, card_w - 6, 262, "track", 10))
        body.append(rect(x, 74, 6, 262, f"f-{m}", 3))
        body.append(text(x + 20, 102, v["name"], "t1", 15, weight=600))
        body.append(text(x + 20, 121, " · ".join("@" + n for n in v["logins"]), "t3", 12))
        for j, (label, getter) in enumerate(rows):
            y = 152 + j * 26
            body.append(text(x + 20, y, label, "t2", 12))
            body.append(text(x + card_w - 22, y, getter(v), "t1", 13, "end", 600))
    return svg_document(width, 352, "".join(body), "Contribution overview per member")


def chart_share_by_metric(s: dict) -> str:
    """100 % stacked bars: each member's share under several metrics."""
    metrics = (
        ("Non-merge commits", lambda v: v["commits"]),
        ("Substantive lines changed", lambda v: v["lines_added"] + v["lines_deleted"]),
        ("Files touched", lambda v: v["files_touched"]),
        ("Active days", lambda v: v["active_days"]),
        ("PRs landed in develop", lambda v: v["prs_landed"]),
        ("PR reviews given", lambda v: v["reviews_given"]),
    )
    width, left, bar_w, row_h = 960, 210, 720, 40
    body = [
        text(24, 34, "Share of the team total, by metric", "t1", 17, weight=600),
        text(
            24,
            54,
            "Each bar is 100 % of the team. The same people look different under "
            "different metrics: none of them measures effort or quality.",
            "t3",
            12,
        ),
        legend(left, 84),
    ]
    for i, (label, getter) in enumerate(metrics):
        y = 104 + i * row_h
        values = {m: getter(s["members"][m]) for m in MEMBERS}
        total = sum(values.values()) or 1
        body.append(text(left - 12, y + 18, label, "t2", 12, "end"))
        x = left
        for m in MEMBERS:
            w = bar_w * values[m] / total
            pct = 100 * values[m] / total
            body.append(
                rect(
                    x,
                    y + 2,
                    max(w - 2, 0),
                    24,
                    f"f-{m}",
                    4,
                    f"{MEMBER_NAME[m]}: {values[m]} ({pct:.1f}%)",
                )
            )
            label = f"{pct:.0f}% · {fmt(values[m])}" if w > 84 else f"{pct:.0f}%"
            if w > 30:
                body.append(text(x + w / 2, y + 19, label, "lbl", 11, "middle", 600))
            x += w
    height = 104 + len(metrics) * row_h + 14
    return svg_document(width, height, "".join(body), "Share of team total by metric")


MILESTONES = (
    ("2026-11-05", "MVP + ontology"),
    ("2026-11-07", "SLM fill-in"),
    ("2026-11-09", "UI redesign"),
    ("2026-11-11", "PostgreSQL"),
    ("2026-11-12", "PID intake"),
    ("2026-11-16", "Voice cmds · auth · profiles"),
    ("2026-11-19", "SLM-first · fixes"),
    ("2026-11-24", "Volumes"),
)


def chart_activity(s: dict) -> str:
    """Member x day heatmap of commits, with weekly totals and milestones."""
    days = [date.fromisoformat(d) for d in s["days"]]
    cell, left, top = 30, 170, 118
    width = left + cell * len(days) + 90
    top_value = max(max(v["daily_commits"].values()) for v in s["members"].values())
    body = [
        text(24, 34, "Development activity by day", "t1", 17, weight=600),
        text(
            24,
            54,
            "Commits per member per day (author date, UTC+7). Darker = more "
            "commits; the number is the count.",
            "t3",
            12,
        ),
    ]
    for j, d in enumerate(days):
        x = left + j * cell
        weekend = d.weekday() >= 5
        body.append(text(x + cell / 2, top - 22, d.strftime("%a")[0], "t3", 10, "middle"))
        body.append(text(x + cell / 2, top - 8, d.day, "t3" if weekend else "t2", 11, "middle"))
    body.append(text(left + cell * len(days) + 45, top - 8, "total", "t3", 11, "middle"))
    for i, m in enumerate(MEMBERS):
        y = top + i * (cell + 6)
        v = s["members"][m]
        body.append(rect(24, y + 9, 10, 10, f"f-{m}", 2))
        body.append(text(40, y + 19, v["name"], "t2", 12))
        for j, d in enumerate(days):
            n = v["daily_commits"][d.isoformat()]
            cls = heat_class(n, top_value)
            body.append(
                rect(
                    left + j * cell + 1,
                    y,
                    cell - 2,
                    cell - 2,
                    cls,
                    4,
                    f"{v['name']} · {d.isoformat()}: {n} commits",
                )
            )
            if n:
                ink = "hd" if cls in ("h4", "h5") else "hl"
                body.append(text(left + j * cell + cell / 2, y + 19, n, ink, 11, "middle", 600))
        body.append(
            text(left + cell * len(days) + 45, y + 19, v["commits"], "t1", 13, "middle", 600)
        )
    base = top + 3 * (cell + 6) + 10
    body.append(
        f'<line x1="{left}" y1="{base}" x2="{left + cell * len(days)}" y2="{base}" class="axis"/>'
    )
    for k, (day, label) in enumerate(MILESTONES):
        j = (date.fromisoformat(day) - days[0]).days
        if not 0 <= j < len(days):
            continue
        x = left + j * cell + cell / 2
        yy = base + 18 + (k % 2) * 16
        body.append(f'<line x1="{x}" y1="{base}" x2="{x}" y2="{yy - 11}" class="axis"/>')
        body.append(text(x, yy, label, "t2", 11, "middle"))
    return svg_document(width, base + 58, "".join(body), "Commits per member per day")


def chart_cumulative(s: dict) -> str:
    """Cumulative commits per member over the project days (multi-series line)."""
    days = s["days"]
    width, height, left, right, top, bottom = 960, 340, 60, 170, 100, 290
    top_value = max(v["commits"] for v in s["members"].values())
    ymax = (top_value // 10 + 1) * 10
    step = (width - left - right) / (len(days) - 1)
    body = [
        text(24, 34, "Cumulative commits over the project", "t1", 17, weight=600),
        text(
            24,
            54,
            "Non-merge commits, running total per member. Flat stretches are days "
            "without commits on develop, not days without work.",
            "t3",
            12,
        ),
    ]
    for t in range(0, ymax + 1, 10):
        y = bottom - (bottom - top) * t / ymax
        body.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" class="grid"/>'
        )
        body.append(text(left - 8, y + 4, t, "t3", 11, "end"))
    for j, d in enumerate(days):
        if j % 3 == 0 or (j == len(days) - 1 and j % 3 > 1):
            body.append(
                text(left + j * step, bottom + 18, d[5:].replace("-", "/"), "t3", 11, "middle")
            )
    for m in MEMBERS:
        v = s["members"][m]
        running, points = 0, []
        for j, d in enumerate(days):
            running += v["daily_commits"][d]
            points.append((left + j * step, bottom - (bottom - top) * running / ymax))
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        body.append(
            f'<polyline points="{path}" fill="none" class="k-{m}" stroke-width="2.5" '
            f'stroke-linejoin="round"/>'
        )
        x, y = points[-1]
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" class="f-{m}"/>')
        body.append(text(x + 10, y + 4, f"{v['name']} · {running}", "t1", 12, weight=600))
    body.append(legend(left, 82))
    return svg_document(width, height + 12, "".join(body), "Cumulative commits per member")


def chart_matrix(
    s: dict,
    title: str,
    subtitle: str,
    rows: list[tuple[str, str]],
    commits_key: str,
    lines_key: str,
) -> str:
    """Rows x members heatmap: commits touching the row (big) and substantive lines (small)."""
    left, col_w, row_h, top = 330, 230, 34, 104
    width = left + col_w * 3 + 24
    values = {(r, m): s["members"][m][commits_key].get(r, 0) for r, _ in rows for m in MEMBERS}
    top_value = max(values.values()) or 1
    body = [text(24, 34, title, "t1", 17, weight=600), text(24, 54, subtitle, "t3", 12)]
    for j, m in enumerate(MEMBERS):
        x = left + j * col_w
        body.append(rect(x + 8, top - 26, 10, 10, f"f-{m}", 2))
        body.append(text(x + 24, top - 16, s["members"][m]["name"], "t2", 12))
    for i, (key, label) in enumerate(rows):
        y = top + i * row_h
        body.append(text(left - 12, y + 21, label, "t2", 12, "end"))
        for j, m in enumerate(MEMBERS):
            n = values[(key, m)]
            lines = s["members"][m][lines_key].get(key, 0)
            cls = heat_class(n, top_value)
            x = left + j * col_w
            body.append(
                rect(
                    x + 2,
                    y + 2,
                    col_w - 4,
                    row_h - 4,
                    cls,
                    4,
                    f"{s['members'][m]['name']} · {label}: {n} commits, {lines} lines",
                )
            )
            if n:
                ink = "hd" if cls in ("h4", "h5") else "hl"
                body.append(text(x + 14, y + 22, f"{n} commits", ink, 13, "start", 700))
                body.append(text(x + col_w - 14, y + 22, f"{fmt(lines)} lines", ink, 11, "end"))
            else:
                body.append(text(x + col_w / 2, y + 22, "—", "t3", 12, "middle"))
    return svg_document(width, top + len(rows) * row_h + 16, "".join(body), title)


def chart_categories(s: dict) -> str:
    """Grouped horizontal bars: commits per work category per member."""
    cats = [c for c in CATEGORY_ORDER if any(s["members"][m]["categories"].get(c) for m in MEMBERS)]
    left, bar_h, group_h, top, plot_w = 220, 10, 46, 96, 560
    top_value = max(s["members"][m]["categories"].get(c, 0) for c in cats for m in MEMBERS)
    width = left + plot_w + 120
    body = [
        text(24, 34, "Contribution by work category", "t1", 17, weight=600),
        text(
            24,
            54,
            "Commits per category; each commit counted once (see methodology for the rules).",
            "t3",
            12,
        ),
        legend(left, 80),
    ]
    for i, c in enumerate(cats):
        y = top + i * group_h
        body.append(text(left - 12, y + 20, c, "t2", 12, "end"))
        for j, m in enumerate(MEMBERS):
            n = s["members"][m]["categories"].get(c, 0)
            w = plot_w * n / top_value
            yy = y + 4 + j * (bar_h + 3)
            if n:
                body.append(
                    rect(left, yy, w, bar_h, f"f-{m}", 2, f"{MEMBER_NAME[m]} · {c}: {n} commits")
                )
            body.append(text(left + w + 6, yy + 9, n, "t2" if n else "t3", 10))
    return svg_document(
        width, top + len(cats) * group_h + 10, "".join(body), "Commits per work category per member"
    )


def chart_reviews(s: dict) -> str:
    """Review network: approvals given across members, and PRs merged by each member."""
    width, height = 960, 450
    pos = {"phu": (480, 170), "cuong": (220, 350), "hoang": (740, 350)}
    edges = {(e["reviewer"], e["author"]): e["approvals"] for e in s["review_edges"]}
    top_value = max(edges.values()) if edges else 1
    body = [
        text(24, 34, "Code review network", "t1", 17, weight=600),
        text(
            24,
            54,
            "Arrow = approvals a member gave on another member's pull requests "
            "(GitHub reviews). Node = PRs authored / PRs whose merge button they pressed.",
            "t3",
            12,
        ),
        '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="12" '
        'markerHeight="12" markerUnits="userSpaceOnUse" orient="auto-start-reverse">'
        '<path d="M0,0 L10,5 L0,10 z" '
        'class="arrow"/></marker></defs>',
    ]
    for (a, b), n in sorted(edges.items()):
        (x1, y1), (x2, y2) = pos[a], pos[b]
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        nx, ny = -dy / length * 14, dx / length * 14  # offset the two directions
        sx, sy = x1 + dx * 58 / length + nx, y1 + dy * 58 / length + ny
        ex, ey = x2 - dx * 62 / length + nx, y2 - dy * 62 / length + ny
        stroke = 1.5 + 5 * n / top_value
        body.append(
            f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" class="edge" '
            f'stroke-width="{stroke:.1f}" marker-end="url(#arr)"><title>'
            f"{MEMBER_NAME[a]} approved {n} PRs of {MEMBER_NAME[b]}</title></line>"
        )
        mx, my = (sx + ex) / 2 + nx * 1.4, (sy + ey) / 2 + ny * 1.4
        body.append(rect(mx - 15, my - 11, 30, 20, "track", 9))
        body.append(text(mx, my + 4, n, "t1", 12, "middle", 700))
    for m, (x, y) in pos.items():
        v = s["members"][m]
        body.append(f'<circle cx="{x}" cy="{y}" r="50" class="f-{m}"/>')
        body.append(text(x, y - 4, v["prs_opened"], "lbl", 20, "middle", 700))
        body.append(text(x, y + 14, "PRs opened", "lbl", 10, "middle"))
        label_y = y + 72 if y > 200 else y - 80
        body.append(text(x, label_y, v["name"], "t1", 13, "middle", 600))
        body.append(
            text(
                x,
                label_y + 16,
                f"approved {v['approvals_given']} · merged {v['prs_merged_by']}",
                "t3",
                11,
                "middle",
            )
        )
    return svg_document(width, height, "".join(body), "Code review network between members")


def chart_profile(s: dict, m: str) -> str:
    """Per-member profile: metrics, daily activity on the shared scale, layers, categories."""
    v = s["members"][m]
    width, height = 960, 300
    days = s["days"]
    top_day = max(max(x["daily_commits"].values()) for x in s["members"].values())
    body = [
        rect(0.5, 0.5, 8, height - 1, f"f-{m}", 4),
        text(28, 36, v["name"], "t1", 18, weight=700),
        text(
            28,
            56,
            " · ".join("@" + n for n in v["logins"])
            + f" · active {v['first_commit']} → {v['last_commit']}",
            "t3",
            12,
        ),
    ]
    stats = (
        (v["commits"], "commits"),
        (f"{v['commit_share']}%", "of team commits"),
        (fmt(v["lines_added"] + v["lines_deleted"]), "lines changed"),
        (v["files_touched"], "files"),
        (v["prs_landed"], "PRs landed"),
        (v["reviews_given"], "reviews given"),
    )
    for i, (value, label) in enumerate(stats):
        x = 28 + i * 150
        body.append(text(x, 96, value, "t1", 22, weight=700))
        body.append(text(x, 114, label, "t3", 11))
    # activity strip, same scale for every member
    body.append(text(28, 150, "Commits per day (same scale for all members)", "t2", 12, weight=600))
    cell = 380 / len(days)
    for j, d in enumerate(days):
        n = v["daily_commits"][d]
        h = 60 * n / top_day
        body.append(
            rect(
                28 + j * cell,
                230 - h,
                cell - 2,
                h if n else 1.5,
                f"f-{m}" if n else "track",
                2,
                f"{d}: {n} commits",
            )
        )
    body.append(text(28, 248, days[0][5:].replace("-", "/"), "t3", 10))
    body.append(text(28 + 380, 248, days[-1][5:].replace("-", "/"), "t3", 10, "end"))
    # top layers by commits touching them
    body.append(text(450, 150, "Layers most often touched (commits)", "t2", 12, weight=600))
    layers = sorted(v["layer_commits"].items(), key=lambda t: -t[1])[:4]
    top_layer = max((n for _, n in layers), default=1)
    for i, (name, n) in enumerate(layers):
        y = 166 + i * 22
        body.append(text(450, y + 11, name, "t2", 11))
        body.append(rect(590, y, 120 * n / top_layer, 13, f"f-{m}", 2))
        body.append(text(596 + 120 * n / top_layer, y + 11, n, "t2", 11))
    body.append(text(750, 150, "Work categories (commits)", "t2", 12, weight=600))
    cats = sorted(v["categories"].items(), key=lambda t: -t[1])[:5]
    for i, (name, n) in enumerate(cats):
        y = 166 + i * 22
        body.append(text(750, y + 11, f"{name}", "t2", 11))
        body.append(text(932, y + 11, n, "t1", 11, "end", 600))
    body.append(
        text(
            28,
            284,
            f"Median commit {v['median_commit_lines']} lines · largest "
            f"{fmt(v['largest_commit_lines'])} lines · {v['commits_with_tests']} commits "
            "touch tests",
            "t3",
            11,
        )
    )
    return svg_document(width, height, "".join(body), f"Contribution profile of {v['name']}")


# ---------------------------------------------------------------- page blocks

ROLE_MARK = {
    "Primary": "🟢 **Primary**",
    "Shared": "🔵 **Shared**",
    "Supporting": "🟡 Supporting",
    "Minor": "⚪ Minor",
    "None": "—",
    "Insufficient evidence": "❔ Insufficient evidence",
}


def block_overview(s: dict) -> str:
    """Markdown table of the headline metrics."""
    head = "| Metric | " + " | ".join(s["members"][m]["name"] for m in MEMBERS) + " |"
    rows = [head, "| --- | " + " | ".join("---:" for _ in MEMBERS) + " |"]
    spec = (
        ("Non-merge commits (share)", lambda v: f"{v['commits']} ({v['commit_share']}%)"),
        (
            "Substantive lines added / deleted",
            lambda v: f"+{fmt(v['lines_added'])} / {MINUS}{fmt(v['lines_deleted'])}",
        ),
        ("Share of substantive lines changed", lambda v: f"{v['line_share']}%"),
        ("Median lines per commit", lambda v: str(v["median_commit_lines"])),
        ("Unique files touched", lambda v: str(v["files_touched"])),
        ("Active days (of {})".format(len(s["days"])), lambda v: str(v["active_days"])),
        ("PRs opened / landed in develop", lambda v: f"{v['prs_opened']} / {v['prs_landed']}"),
        (
            "PRs still open / closed unmerged",
            lambda v: f"{v['prs_open']} / {v['prs_closed_unmerged']}",
        ),
        ("Reviews given on others' PRs", lambda v: str(v["reviews_given"])),
        ("Landed PRs they merged", lambda v: str(v["prs_merged_by"])),
        ("Commits that also touch tests", lambda v: str(v["commits_with_tests"])),
    )
    for label, getter in spec:
        rows.append(f"| {label} | " + " | ".join(getter(s["members"][m]) for m in MEMBERS) + " |")
    t = s["totals"]
    rows.append("")
    rows.append(
        f"Team: **{t['non_merge_commits']}** non-merge commits, **{t['merge_commits']}** merge "
        f"commits, **{t['prs_landed']}** of {t['prs']} pull requests landed in `develop`, "
        f"**{fmt(t['lines_substantive'])}** substantive lines changed "
        f"({fmt(t['lines_excluded'])} more in excluded files), **{t['files_touched']}** files. "
        f"{t['bot_commits']} bot commit is listed separately."
    )
    return "\n".join(rows)


def block_ownership(s: dict) -> str:
    """Markdown feature ownership matrix."""
    head = "| Feature | " + " | ".join(s["members"][m]["name"] for m in MEMBERS) + " | Basis |"
    rows = [head, "| --- | " + " | ".join(":---:" for _ in MEMBERS) + " | --- |"]
    for key, f in s["features"].items():
        if key == "platform":
            continue
        basis = " · ".join(
            f"{s['members'][m]['name'].split()[-1]} {f['commits'][m]}c/{fmt(f['lines'][m])}l"
            for m in MEMBERS
            if f["commits"][m]
        )
        rows.append(
            f"| {f['label']} | "
            + " | ".join(ROLE_MARK[f["roles"][m]] for m in MEMBERS)
            + f" | {basis} |"
        )
    f = s["features"]["platform"]
    rows.append(
        f"| {f['label']} | "
        + " | ".join(ROLE_MARK[f["roles"][m]] for m in MEMBERS)
        + " | "
        + " · ".join(
            f"{s['members'][m]['name'].split()[-1]} {f['commits'][m]}c/{fmt(f['lines'][m])}l"
            for m in MEMBERS
            if f["commits"][m]
        )
        + " |"
    )
    return "\n".join(rows)


def replace_block(page: str, name: str, content: str) -> str:
    """Replace the text between the start and end markers of a block of the page."""
    pattern = re.compile(
        rf"(<!-- contrib:{name}:start -->\n).*?(<!-- contrib:{name}:end -->)", re.DOTALL
    )
    if not pattern.search(page):
        return page
    return pattern.sub(lambda mt: mt.group(1) + content + "\n" + mt.group(2), page)


# ---------------------------------------------------------------- output


def write_outputs(s: dict, update_page: bool) -> None:
    """Write data files, charts and the blocks of the page."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    commits: list[Commit] = s.pop("commits")
    with (DATA_DIR / "commits.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator=NL)
        writer.writerow(
            [
                "sha",
                "date",
                "member",
                "author_name",
                "type",
                "scope",
                "category",
                "category_rule",
                "lines_added",
                "lines_deleted",
                "excluded_lines",
                "files",
                "layers",
                "features",
                "subject",
            ]
        )
        for c in sorted(commits, key=lambda c: c.authored):
            writer.writerow(
                [
                    c.sha[:10],
                    c.day.isoformat(),
                    c.member,
                    c.author_name,
                    c.conv_type,
                    c.conv_scope,
                    c.category,
                    c.category_rule,
                    c.added,
                    c.deleted,
                    sum(f.added + f.deleted for f in c.files if f.excluded),
                    len(c.files),
                    ";".join(sorted({layer_of(f.path) for f in c.files})),
                    ";".join(sorted({feature_of(f.path) for f in c.files})),
                    c.subject,
                ]
            )
    s.pop("pull_requests")
    (DATA_DIR / "summary.json").write_text(
        json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    charts = {
        "overview-cards.svg": chart_overview_cards(s),
        "share-by-metric.svg": chart_share_by_metric(s),
        "activity-heatmap.svg": chart_activity(s),
        "cumulative-commits.svg": chart_cumulative(s),
        "layer-matrix.svg": chart_matrix(
            s,
            "Where each member worked: architectural layers",
            "Commits that touch the layer (a commit can touch several) and substantive lines "
            "changed in it.",
            [(name, name) for name in LAYER_ORDER],
            "layer_commits",
            "layer_lines",
        ),
        "feature-matrix.svg": chart_matrix(
            s,
            "Where each member worked: product features",
            "Commits that touch the feature's files and substantive lines changed in them.",
            [(key, label) for key, label, _ in FEATURES],
            "feature_commits",
            "feature_lines",
        ),
        "work-categories.svg": chart_categories(s),
        "review-network.svg": chart_reviews(s),
    }
    for m in MEMBERS:
        charts[f"profile-{m}.svg"] = chart_profile(s, m)
    for name, content in charts.items():
        (CHART_DIR / name).write_text(content, encoding="utf-8", newline=NL)
    if update_page and PAGE.exists():
        page = PAGE.read_text(encoding="utf-8")
        page = replace_block(page, "overview", block_overview(s))
        page = replace_block(page, "ownership", block_ownership(s))
        PAGE.write_text(page, encoding="utf-8", newline=NL)


def main() -> None:
    """Parse arguments, analyse and write everything."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rev", default=CUTOFF_REV, help="revision to analyse (default: cutoff)")
    parser.add_argument("--refresh-prs", action="store_true", help="re-download PRs with gh")
    parser.add_argument("--no-page", action="store_true", help="do not touch the page")
    args = parser.parse_args()
    summary = analyse(args.rev, args.refresh_prs)
    write_outputs(summary, update_page=not args.no_page)
    t = summary["totals"]
    print(
        f"{t['non_merge_commits']} commits, {t['prs_landed']} PRs, "
        f"{len(list(CHART_DIR.glob('*.svg')))} charts -> {CHART_DIR.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
