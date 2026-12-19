"""Week 5 - Small TF-IDF helpers for comparing ticket texts.

Same idea as the Week 4 knowledge base search (src/kb_search.py):
words are cleaned, stopwords removed, stemmed, then weighted with TF-IDF.
Two texts are compared with cosine similarity (0 = nothing in common, 1 = same).
"""
import math
from collections import Counter

from src.kb_search import tokenize


def tfidf_vectors(texts):
    """Turn a list of texts into a list of {word: weight} vectors (length 1)."""
    docs = [tokenize(t) for t in texts]
    n = len(docs)
    doc_freq = Counter()
    for d in docs:
        doc_freq.update(set(d))
    idf = {w: math.log((1 + n) / (1 + df)) + 1 for w, df in doc_freq.items()}
    vectors = []
    for d in docs:
        counts = Counter(d)
        total = sum(counts.values()) or 1
        vec = {w: (c / total) * idf[w] for w, c in counts.items()}
        length = math.sqrt(sum(v * v for v in vec.values())) or 1
        vectors.append({w: v / length for w, v in vec.items()})
    return vectors


def cosine(a, b):
    """Cosine similarity of two vectors made by tfidf_vectors."""
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(w, 0.0) for w, v in a.items())


def centroid(vectors):
    """Average of several vectors, scaled to length 1."""
    total = Counter()
    for v in vectors:
        total.update(v)
    length = math.sqrt(sum(x * x for x in total.values())) or 1
    return {w: x / length for w, x in total.items()}
