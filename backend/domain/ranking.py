from collections import defaultdict
from math import log1p


def rank(documents, postings, *, serial):
    if not documents:
        return []
    k1, b = 1.2, 0.75
    total = len(documents)
    average = sum(item["document_length"] for item in documents) / total
    by_id = {item["id"]: item for item in documents}
    scores = defaultdict(float)
    evidence = defaultdict(list)
    terms = defaultdict(list)
    for posting in postings:
        terms[posting["term"]].append(posting)
    for term, hits in sorted(terms.items()):
        df = len(hits)
        idf = log1p((total - df + 0.5) / (df + 0.5))
        for row in hits:
            doc = by_id[row["revision_id"]]
            if not doc["serial_from"] <= serial <= doc["serial_through"]:
                continue
            tf = row["term_frequency"]
            normalizer = k1 * (1 - b + b * doc["document_length"] / average)
            scores[doc["id"]] += idf * tf * (k1 + 1) / (tf + normalizer)
            evidence[doc["id"]].append(term)
    ordered = sorted(scores, key=lambda key: (-scores[key], by_id[key]["bulletin_code"]))
    return [
        {
            **{field: value for field, value in by_id[key].items() if field != "document_length"},
            "score": round(scores[key], 6),
            "matched_terms": evidence[key],
        }
        for key in ordered
    ]
