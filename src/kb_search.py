"""Week 4 Day 2 - Knowledge base search (TF-IDF, written by hand).

How it works (simple version):
  1. Each article becomes a list of words: title + keywords + content.
     Keywords are added twice, so they count more.
  2. TF-IDF gives each word a weight:
       TF  = how often the word is in this article / words in the article
       IDF = log((1 + number of articles) / (1 + articles with the word)) + 1
     Words found in many articles (like "account") get a small weight,
     rare words (like "gst") get a big weight.
  3. The ticket text becomes a vector in the same way.
  4. Score = cosine similarity between ticket and article (0 = nothing
     in common, 1 = same words). A small bonus is added when the article
     category is the same as the ticket category.
  5. We return the top 3 active articles. Outdated articles are never
     used for answers, but if one matches we report it so a human knows.

Spelling mistakes: a ticket word that is not in the article vocabulary is
replaced by the closest known word (difflib), e.g. "lokced" -> "locked".

No external ML library is needed, so the logic is easy to explain.
"""
import difflib
import math
import re
from collections import Counter

from src.cleaner import clean_text

TOP_K = 3
MIN_SCORE = 0.10          # below this an article is not a useful match
CATEGORY_BONUS = 0.05     # added when article category == ticket category
TYPO_CUTOFF = 0.8         # how close a word must be to count as a typo (0 to 1)
KEYWORD_WEIGHT = 2        # keywords are counted this many times

# common words that do not help to find an article
STOPWORDS = set("""
a an the and or but if so to of in on at for from by with about as into
is am are was were be been being do does did have has had i me my we our
you your it its this that these those he she they them their there here
please can could would should will shall may might just also very really
hi hello dear sir madam team what when where which who how why
yes any some all get got want need like know one still now
""".split())
# 'not', 'no', 'thank' are NOT in the list: 'not working', 'no results' and
# 'thank you' carry meaning in support tickets.


def stem(word):
    """Very small stemmer: 'crashes' -> 'crash', 'loading' -> 'load'."""
    for end in ("ing", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[: -len(end)]
    return word


def raw_words(text):
    """Clean text (same cleaner as Week 3) and remove stopwords. No stemming."""
    return [w for w in clean_text(text).split() if w not in STOPWORDS and len(w) > 1]


def tokenize(text):
    """raw_words + stemming."""
    return [stem(w) for w in raw_words(text)]


class KnowledgeBaseIndex:
    """Holds the TF-IDF vectors of all articles."""

    def __init__(self, articles):
        """articles: DataFrame from kb_ingest.load_knowledge_base (valid rows)."""
        self.articles = articles.reset_index(drop=True)
        self.doc_tokens = []
        raw_vocab = set()
        for _, a in self.articles.iterrows():
            keywords = a["keywords"].replace(";", " ")
            text = " ".join([a["title"]] + [keywords] * KEYWORD_WEIGHT + [a["content"]])
            self.doc_tokens.append(tokenize(text))
            raw_vocab.update(raw_words(text))
        self.raw_vocab = sorted(raw_vocab)     # unstemmed words, used for typo repair

        n_docs = len(self.doc_tokens)
        doc_freq = Counter()
        for tokens in self.doc_tokens:
            doc_freq.update(set(tokens))
        self.idf = {w: math.log((1 + n_docs) / (1 + df)) + 1 for w, df in doc_freq.items()}
        self.doc_vectors = [self._vector(tokens) for tokens in self.doc_tokens]

    def _vector(self, tokens):
        """TF-IDF vector as {word: weight}, scaled to length 1."""
        counts = Counter(t for t in tokens if t in self.idf)
        if not counts:
            return {}
        total = sum(counts.values())
        vec = {w: (c / total) * self.idf[w] for w, c in counts.items()}
        length = math.sqrt(sum(v * v for v in vec.values()))
        return {w: v / length for w, v in vec.items()}

    def fix_typos(self, words):
        """Stem each word; if it is unknown, replace it with the closest known word.

        words: raw (unstemmed) words. We compare the raw word with the raw
        article words, because stemming a typo first can hide it
        ("lokced" -> "lokc"). Return (stemmed tokens, list of fixes).
        """
        fixed, fixes = [], []
        for w in words:
            t = stem(w)
            if t in self.idf or len(w) < 4 or w.isdigit():
                fixed.append(t)
                continue
            close = difflib.get_close_matches(w, self.raw_vocab, n=1, cutoff=TYPO_CUTOFF)
            if close:
                fixed.append(stem(close[0]))
                fixes.append(f"{w} -> {close[0]}")
            else:
                fixed.append(t)
        return fixed, fixes

    def search(self, ticket_text, ticket_category=None, top_k=TOP_K):
        """Find the best articles for one ticket.

        Returns a dict:
          results   : top active articles with score >= MIN_SCORE (list of dicts)
          outdated  : outdated articles that also matched (list of dicts)
          typo_fixes: words that were corrected
          query_words: the words actually searched
        """
        tokens, fixes = self.fix_typos(raw_words(ticket_text))
        query = self._vector(tokens)
        scored = []
        for i, doc in enumerate(self.doc_vectors):
            score = sum(w * doc.get(t, 0.0) for t, w in query.items())   # cosine
            a = self.articles.iloc[i]
            if score > 0 and ticket_category and a["category"] == ticket_category:
                score += CATEGORY_BONUS
            if score >= MIN_SCORE:
                matched = sorted(set(query) & set(doc), key=lambda w: -doc[w])
                scored.append({
                    "kb_id": a["kb_id"], "title": a["title"], "category": a["category"],
                    "score": round(score, 3), "status": a["status"],
                    "replaced_by": a["replaced_by"], "last_updated": a["last_updated"],
                    "content": a["content"], "matched_words": ", ".join(matched[:6]),
                })
        scored.sort(key=lambda r: -r["score"])
        active = [r for r in scored if r["status"] == "Active"][:top_k]
        outdated = [r for r in scored if r["status"] != "Active"]
        return {"results": active, "outdated": outdated,
                "typo_fixes": fixes, "query_words": sorted(query)}
