"""Week 4 Day 2 - Knowledge base ingestion.

Job: read support articles from a CSV or JSON file, check the mandatory
fields, clean the text, and reject rows that cannot be used.

Every article needs: kb_id, title, category, keywords, content, last_updated.
Optional: status (Active / Outdated) and replaced_by (the newer article id).
"""
import html
import json
import re
from pathlib import Path
import pandas as pd

MANDATORY_FIELDS = ["kb_id", "title", "category", "keywords", "content", "last_updated"]
OPTIONAL_FIELDS = ["status", "replaced_by"]
KB_CATEGORIES = ["Technical Issue", "Billing", "Account Access",
                 "Product/Service Query", "General Feedback"]
KB_STATUSES = ["Active", "Outdated"]
KB_ID_RE = re.compile(r"^KB\d{3,}$")


class KnowledgeBaseError(Exception):
    """Raised when the knowledge base file is missing, empty or has wrong columns."""


def clean_article_text(text):
    """Tidy article text for display: remove html tags and extra spaces.

    We keep normal case and punctuation here, because this text is shown
    to the support executive and copied into draft replies.
    """
    if not isinstance(text, str):
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def read_kb_file(path):
    """Read a CSV or JSON file into a DataFrame of text columns."""
    path = Path(path)
    if not path.exists():
        raise KnowledgeBaseError(f"Knowledge base file not found: {path}")
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            df = pd.read_csv(path, dtype=str)
        elif suffix == ".json":
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                raise KnowledgeBaseError("JSON knowledge base must be a list of articles.")
            df = pd.DataFrame(data, dtype=str)
        else:
            raise KnowledgeBaseError(f"Unsupported file type '{suffix}'. Use .csv or .json")
    except pd.errors.EmptyDataError:
        raise KnowledgeBaseError(f"File is empty: {path}")
    except json.JSONDecodeError as exc:
        raise KnowledgeBaseError(f"JSON file is not valid: {exc}")

    missing = [c for c in MANDATORY_FIELDS if c not in df.columns]
    if missing:
        raise KnowledgeBaseError(f"Missing mandatory columns: {missing}")
    if df.empty:
        raise KnowledgeBaseError("Knowledge base has no articles.")
    return df


def validate_articles(df):
    """Split rows into (valid, rejected). Rejected rows get a 'reject_reason'."""
    df = df.copy()
    for col in OPTIONAL_FIELDS:
        if col not in df.columns:
            df[col] = ""
    df = df.fillna("")
    for col in MANDATORY_FIELDS + OPTIONAL_FIELDS:
        df[col] = df[col].astype(str).map(clean_article_text)
    df["kb_id"] = df["kb_id"].str.upper()
    df["status"] = df["status"].replace("", "Active").str.title()

    reasons = []
    seen = set()
    for _, row in df.iterrows():
        problems = [f"missing {c}" for c in MANDATORY_FIELDS if not row[c]]
        if row["kb_id"] and not KB_ID_RE.match(row["kb_id"]):
            problems.append("kb_id must look like KB001")
        if row["kb_id"] in seen:
            problems.append("duplicate kb_id")
        if row["category"] and row["category"] not in KB_CATEGORIES:
            problems.append(f"unknown category '{row['category']}'")
        if row["status"] not in KB_STATUSES:
            problems.append(f"unknown status '{row['status']}'")
        if row["last_updated"] and pd.isna(pd.to_datetime(row["last_updated"], errors="coerce",
                                                            format="%Y-%m-%d")):
            problems.append("last_updated must be a date like 2026-11-01")
        if row["content"] and len(row["content"].split()) < 5:
            problems.append("content too short to be useful")
        seen.add(row["kb_id"])
        reasons.append("; ".join(problems))

    df["reject_reason"] = reasons
    valid = df[df["reject_reason"] == ""].drop(columns=["reject_reason"]).reset_index(drop=True)
    rejected = df[df["reject_reason"] != ""].reset_index(drop=True)
    return valid, rejected


def load_knowledge_base(path):
    """Read + validate. Return (valid_articles, rejected_rows)."""
    return validate_articles(read_kb_file(path))
