"""Matching a client's product name to a competitor's product title.

Local and scored, not a search per product: discovery pulls a target's own catalogue (Shopify's
products.json or its sitemap), and this decides which of those titles is which of the client's products.
The rules, in order (NOTES §38):

  * a numeric token in the product (40L, 2L, 75cm, pack of 3) must appear in the candidate, because
    2L and 3L are different products and a score that lets one match the other is worse than no match;
  * an SKU or code that appears in the candidate title is an exact answer;
  * otherwise the score is the share of the product's words that appear in the candidate's words.

Nothing is accepted on a score alone: a candidate at or above the threshold is a *suggestion* the client
confirms once (platform /grid), and below it the row is recorded not found and retried on the weekly
refresh. Never guessed.
"""
import functools
import re

STOP = {"the", "a", "an", "and", "with", "of", "for", "in", "to", "on", "by", "at", "or", "from",
        "new", "edition", "x"}

# a size or pack count: 40L, 2 litre, 75cm, 3 pack, 12.5kg, 500ml. The unit is normalised (litre -> l).
_SIZE = re.compile(r"(?<![a-z0-9])(\d+(?:\.\d+)?)\s*(litres?|ltrs?|l|ml|kg|g|cm|mm|m|pk|packs?|pcs|pieces?|w|watt)(?![a-z])")
_BARE = re.compile(r"(?<![a-z0-9])(\d+(?:\.\d+)?)(?![a-z0-9])")
_UNIT = {"litre": "l", "litres": "l", "ltr": "l", "ltrs": "l", "l": "l", "ml": "ml", "kg": "kg", "g": "g",
         "cm": "cm", "mm": "mm", "m": "m", "pk": "pk", "pack": "pk", "packs": "pk", "pcs": "pk",
         "piece": "pk", "pieces": "pk", "w": "w", "watt": "w"}


def _num(v):
    v = v.rstrip("0").rstrip(".") if "." in v else v
    return v.lstrip("0") or "0"


@functools.lru_cache(maxsize=200000)
def _tok(text):
    """frozensets, cached: the same catalogue title is scored against every product in the list, and at
    500 products x 10,862 titles that was 5.4 million re-tokenisations for one week's discovery (NOTES §95)."""
    t = (text or "").lower()
    nums = set()
    for m in _SIZE.finditer(t):
        nums.add(_num(m.group(1)) + _UNIT.get(m.group(2), m.group(2)))
    for m in _BARE.finditer(t):
        nums.add(_num(m.group(1)))
    t = _SIZE.sub(" ", t)
    words = set()
    for w in re.split(r"[^a-z0-9]+", t):
        if not w or len(w) < 2 or w in STOP or w.isdigit():
            continue
        words.add(w)
    return frozenset(words), frozenset(nums)


def tokens(text):
    """(words, numbers) for a product name or a candidate title.

    Numbers are glued to their unit ('40l'), and a bare number is kept too so a pack count still counts.
    Copies of the cached frozensets, so a caller that mutates its result cannot poison the cache."""
    w, n = _tok(text)
    return set(w), set(n)


def score(product_name, candidate_title, code=None):
    """0..1, or None when the numeric tokens rule the candidate out."""
    return _score(_tok(product_name), _tok(candidate_title), candidate_title, code)


def _score(ptok, ctok, candidate_title, code=None):
    pw, pn = ptok
    cw, cn = ctok
    if pn and not pn.issubset(cn):
        return None
    title_l = (candidate_title or "").lower()
    c = (code or "").strip().lower()
    if c and len(c) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(c) + r"(?![a-z0-9])", title_l):
        return 1.0
    if not pw:
        return None
    return len(pw & cw) / len(pw)


def best(product_name, candidates, code=None, threshold=0.8):
    """(suggestion, alternatives) for one product against a list of candidates.

    `candidates` are dicts with at least title and url. A suggestion is the top candidate when it clears
    the threshold; alternatives are the next two distinct titles, for a person to pick from."""
    ptok = _tok(product_name)
    pw, pn = ptok
    c = (code or "").strip().lower()
    scored = []
    for cand in candidates:
        title = cand.get("title", "")
        ctok = _tok(title)
        # a cheap way past most of the catalogue before any scoring: the score is the share of the
        # product's words found in the title, so a title sharing none of them can only win on the code.
        # Without this every product still tokenised (and scored) every title on the site.
        if pw and not (ctok[0] & pw) and not (c and len(c) >= 3 and c in (title or "").lower()):
            continue
        s = _score(ptok, ctok, title, code)
        if s and s >= 0.4:
            scored.append((s, cand))
    scored.sort(key=lambda x: (-x[0], len(x[1].get("title", ""))))
    if not scored:
        return None, []
    top_s, top = scored[0]
    alts = []
    seen = {top.get("url") or top.get("title")}
    for s, cand in scored[1:]:
        key = cand.get("url") or cand.get("title")
        if key in seen:
            continue
        seen.add(key)
        alts.append({"title": cand.get("title", ""), "url": cand.get("url", ""), "score": round(s, 3),
                     "price": cand.get("price")})
        if len(alts) == 2:
            break
    if top_s >= threshold:
        return {"title": top.get("title", ""), "url": top.get("url", ""), "price": top.get("price"),
                "sku": top.get("sku"), "score": round(top_s, 3)}, alts
    return None, alts


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
