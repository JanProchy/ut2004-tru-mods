"""Small exact and rank tests, stdlib only."""
import math


def wilson(k, n, z=1.96):
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def _lchoose(n, k):
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher(k1, n1, k2, n2):
    """Two-sided Fisher exact p for k1/n1 against k2/n2 (sum of tables no more likely than the observed one)."""
    if n1 <= 0 or n2 <= 0:
        return None
    k = k1 + k2
    lo, hi = max(0, k - n2), min(k, n1)
    den = _lchoose(n1 + n2, k)
    lp = lambda x: _lchoose(n1, x) + _lchoose(n2, k - x) - den
    obs = lp(k1)
    p = sum(math.exp(lp(x)) for x in range(lo, hi + 1) if lp(x) <= obs + 1e-9)
    return min(1.0, p)


def binom_two_sided(k, n, p):
    """Exact two-sided binomial test (probability of outcomes no more likely than k)."""
    if n == 0:
        return 1.0
    if p <= 0 or p >= 1:
        return 1.0
    lp = lambda x: _lchoose(n, x) + x * math.log(p) + (n - x) * math.log(1 - p)
    obs = lp(k)
    return min(1.0, sum(math.exp(lp(x)) for x in range(n + 1) if lp(x) <= obs + 1e-9))


def poisson2(k1, t1, k2, t2):
    """Two Poisson counts over exposures t1, t2: conditional exact test (k1 of k1+k2 at share t1/(t1+t2))."""
    if t1 <= 0 or t2 <= 0:
        return None
    return binom_two_sided(k1, k1 + k2, t1 / (t1 + t2))


def _phi(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))


def mannwhitney(a, b):
    """Two-sided Mann-Whitney U, normal approximation with tie correction. Returns (p, P(a > b) + 0.5 P(a = b))."""
    n1, n2 = len(a), len(b)
    if n1 < 3 or n2 < 3:
        return None, None
    allv = sorted([(x, 0) for x in a] + [(x, 1) for x in b])
    r1, ties, i = 0.0, 0.0, 0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        rank = (i + j + 1) / 2
        r1 += rank * sum(1 for x in allv[i:j] if x[1] == 0)
        t = j - i
        ties += t ** 3 - t
        i = j
    u1 = r1 - n1 * (n1 + 1) / 2
    n = n1 + n2
    var = n1 * n2 / 12 * ((n + 1) - ties / (n * (n - 1)))
    cl = u1 / (n1 * n2)
    if var <= 0:
        return 1.0, cl
    z = (abs(u1 - n1 * n2 / 2) - 0.5) / math.sqrt(var)
    return min(1.0, 2 * (1 - _phi(max(z, 0)))), cl


def signed_rank(d):
    """Two-sided Wilcoxon signed-rank on paired differences d: exact for up to 20 non-zero pairs, normal beyond."""
    d = [x for x in d if x != 0]
    n = len(d)
    if n < 5:
        return None
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks, i = [0.0] * n, 0
    while i < n:
        j = i
        while j < n and abs(d[order[j]]) == abs(d[order[i]]):
            j += 1
        for q in range(i, j):
            ranks[order[q]] = (i + j + 1) / 2
        i = j
    w = sum(r for r, x in zip(ranks, d) if x > 0)
    tot = n * (n + 1) / 2
    if n <= 20:
        # distribution of the positive rank sum over all sign patterns (ranks doubled to stay integer with ties)
        r2 = [int(round(2 * r)) for r in ranks]
        dist = {0: 1}
        for r in r2:
            nd = {}
            for s, c in dist.items():
                nd[s] = nd.get(s, 0) + c
                nd[s + r] = nd.get(s + r, 0) + c
            dist = nd
        dev = abs(2 * w - tot)
        return min(1.0, sum(c for s, c in dist.items() if abs(s - tot) >= dev - 1e-9) / 2 ** n)
    var = sum(r * r for r in ranks) / 4
    z = (abs(w - tot / 2) - 0.5) / math.sqrt(var)
    return min(1.0, 2 * (1 - _phi(max(z, 0))))


def holm(ps):
    """Holm step-down adjusted p values (family-wise error)."""
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run, m = [0.0] * len(ps), 0.0, len(ps)
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        adj[i] = run
    return adj


def bh(ps):
    """Benjamini-Hochberg adjusted p values (false discovery rate)."""
    order = sorted(range(len(ps)), key=lambda i: ps[i], reverse=True)
    adj, run, m = [0.0] * len(ps), 1.0, len(ps)
    for pos, i in enumerate(order):
        rank = m - pos
        run = min(run, ps[i] * m / rank)
        adj[i] = run
    return adj


def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    a = int(math.floor(k))
    b = min(a + 1, len(xs) - 1)
    return xs[a] + (xs[b] - xs[a]) * (k - a)


def dist(xs):
    """n, mean, p5, p25, p50, p75, p95, max of xs as a short text."""
    xs = [x for x in xs if x is not None]
    if not xs:
        return "n=0"
    q = lambda p: quantile(xs, p)
    return (f"n={len(xs):5d} mean={sum(xs) / len(xs):7.2f} p5={q(.05):6.1f} p25={q(.25):6.1f} p50={q(.5):6.1f} "
            f"p75={q(.75):6.1f} p95={q(.95):6.1f} max={max(xs):6.1f}")


def permutation_mean(a, b):
    """Exact two-sided permutation test of mean(a) - mean(b), every split of the pooled values (small samples)."""
    import itertools
    pool = list(a) + list(b)
    n, k = len(pool), len(a)
    if k == 0 or k == n or n > 22:
        return None
    total = sum(pool)
    obs = abs(sum(a) / k - (total - sum(a)) / (n - k))
    hits = count = 0
    for idx in itertools.combinations(range(n), k):
        s = sum(pool[i] for i in idx)
        count += 1
        if abs(s / k - (total - s) / (n - k)) >= obs - 1e-12:
            hits += 1
    return hits / count
