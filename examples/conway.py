"""Conway's common audioactive elements, from seed 1. Python 3.10+, ASCII.
Run python conway.py for a report, or python conway.py --export for CSV files.
No imports outside the standard library. No floating point is used.
"""
import sys
from collections import Counter
from decimal import Decimal, getcontext
from fractions import Fraction
from functools import lru_cache
from itertools import groupby
from math import comb, gcd

getcontext().prec = 80
DIGITS = "123"
WIDTH = 16  # A proposed sufficient prefix length, checked exhaustively below.


def say(s):
    return "".join(str(len(list(g))) + digit for digit, g in groupby(s))


def valid(s):
    return bool(s) and set(s) <= set(DIGITS) and all(d * 4 not in s for d in DIGITS)


# In this domain, say(s) consists of (count,digit) pairs with counts <= 3.
# A run of four in the output would contain two consecutive identical
# source-run digits. Adjacent source runs have distinct digits, so this
# domain is invariant.
@lru_cache(None)
def prefix_heads(p):
    """Prove all future first digits for every completion of p, or return None.

    A final run shorter than three may be incomplete, so we discard it.
    Every remaining run has an exact encoding, giving another guaranteed
    prefix. If the finite prefix state repeats, all future first digits
    are determined, even though the full strings need never repeat.
    """
    seen = set()
    while p and p not in seen:
        seen.add(p)
        known = p if p.endswith(p[-1] * 3) else p.rstrip(p[-1])
        p = say(known)[:WIDTH]
    return frozenset(q[0] for q in seen) if p else None


@lru_cache(None)
def heads(s):
    """s is the entire right word if shorter than WIDTH, else a known prefix."""
    seen = set()
    digits = set()
    while s not in seen:
        seen.add(s)
        proof = prefix_heads(s[:WIDTH])
        if proof is not None:
            return frozenset(digits | proof)
        assert len(s) < WIDTH, "Need a longer prefix certificate"
        digits.add(s[0])
        s = say(s)
    return frozenset(digits)  # An exact finite word has repeated.


def prove_rule():
    # Grow only the prefixes with an unresolved extension. Treat stopping
    # exactly here as a separate case. An empty frontier proves coverage.
    frontier = [""]
    checked = 0
    masks = set()
    for length in range(1, WIDTH + 1):
        pending = []
        for parent in frontier:
            for d in DIGITS:
                if parent.endswith(d * 3):
                    continue
                p = parent + d
                checked += 1
                masks.add("".join(sorted(heads(p))))
                if prefix_heads(p) is None:
                    pending.append(p)
        frontier = pending
        if not frontier:
            break
    assert not frontier
    print("Prefix proof:", checked, "cases, maximum depth", length, "unresolved 0")
    print("Possible future head sets:", ", ".join(sorted(masks)))
    print("Cut iff the last digit on the left is absent from the right head set.")


def split(s):
    # The final digit of a nonempty left word never changes. A boundary
    # lasts forever iff the initial digit of the right word never equals it.
    # All such cuts coexist: truncate from right to left at permanent cuts.
    start = 0
    for i in range(1, len(s)):
        if s[i-1] != s[i] and s[i-1] not in heads(s[i:i+WIDTH]):
            yield s[start:i]
            start = i
    yield s[start:]


def children(x):
    t = say(x)
    pieces = tuple(split(t))
    assert valid(t) and "".join(pieces) == t
    assert all(tuple(split(y)) == (y,) for y in pieces)
    return pieces


def discover(seed):
    # Breadth-first closure with no arbitrary iteration cutoff.
    todo = list(split(seed))
    graph = {}
    for x in todo:
        if x not in graph:
            graph[x] = children(x)
            todo.extend(graph[x])
    return graph


def reach(start, graph):
    seen = set()
    stack = [start]
    while stack:
        x = stack.pop()
        if x not in seen:
            seen.add(x)
            stack.extend(graph[x])
    return seen


def components(graph):
    reverse = {x: [] for x in graph}
    for x, row in graph.items():
        for y in row:
            reverse[y].append(x)
    left = set(graph)
    while left:
        x = min(left)
        part = reach(x, graph) & reach(x, reverse)
        left -= part
        yield part


def period(block, graph):
    # On a strongly connected directed graph the gcd of the distance
    # discrepancies on edges is the gcd of cycle lengths.
    root = min(block)
    dist, queue, g = {root: 0}, [root], 0
    for x in queue:
        for y in graph[x]:
            if y in block:
                if y not in dist:
                    dist[y] = dist[x] + 1
                    queue.append(y)
                g = gcd(g, dist[x] + 1 - dist[y])
    assert set(dist) == block
    return g


def atoms_from_one():
    graph = discover("1")
    cyclic = [c for c in components(graph)
              if len(c) > 1 or any(x in graph[x] for x in c)]
    atoms = set().union(*cyclic)
    assert all(y in atoms for x in atoms for y in graph[x])
    assert all(tuple(split(x)) == (x,) for x in atoms)
    print("Reachable words:", len(graph), "transient:", len(graph)-len(atoms))
    print("Transient words:", ", ".join(sorted(set(graph)-atoms, key=lambda s: (len(s), s))))
    print("Closed recurring set:", len(atoms), "atomic words")
    assert len(atoms) == 92
    block, fixed = sorted(cyclic, key=len, reverse=True)
    hydrogen, = fixed
    assert graph[hydrogen] == (hydrogen,)
    assert len(block) == 91 and reach(min(block), graph) == atoms
    g = period(block, graph)
    print("SCC sizes:", len(block), len(fixed), "growth period:", g)
    print("Full matrix reducible:", hydrogen, "->", hydrogen)
    assert g == 1
    for seed in ("1", "3", "13", "22", "312"):
        s = seed
        day = 0
        while True:
            parts = tuple(split(s))
            if set(parts) <= atoms:
                break
            day += 1
            s = say(s)
            assert day <= len(graph)
        reached = set().union(*(reach(x, graph) for x in parts))
        assert reached == (fixed if seed == hydrogen else atoms)
        print("Seed", seed, "enters on day", day, "reaches", len(reached), "atoms")
    return {x: graph[x] for x in atoms}, hydrogen


def naming_order(graph, h):
    # Labels are conventional. Enumerate all paths starting at the fixed
    # word where each new word produces its predecessor. Break ties to
    # reproduce the usual ordering: maximize first-child links, then the
    # length of the second word. This is presentation only.
    parents = {x: [] for x in graph}
    for a in sorted(graph):
        for b in set(graph[a]):
            parents[b].append(a)
    path, used = [h], {h}

    def extend():
        if len(path) == len(graph):
            yield tuple(path)
        for a in parents[path[-1]]:
            if a not in used:
                path.append(a)
                used.add(a)
                yield from extend()
                used.remove(a)
                path.pop()

    def score(seq):
        return sum(graph[y][0] == x for x, y in zip(seq, seq[1:])), len(seq[1])

    paths = list(extend())
    best = max(map(score, paths))
    order, = [p for p in paths if score(p) == best]
    print("Possible predecessor paths:", len(paths), "selected by naming convention")
    return order


SYMBOLS = """
H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni
Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I
Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt
Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U
""".split()


def matrix(graph, order):
    index = {x: i for i, x in enumerate(order)}
    n = len(order)
    assert len(SYMBOLS) == n
    M = []
    for x in order:
        counts = Counter(graph[x])
        M.append([counts[y] for y in order])
    assert all(min(row) >= 0 and sum(row) > 0 for row in M)
    assert all(sum(m * len(y) for y, m in zip(order, row)) == len(say(x))
               for x, row in zip(order, M))
    rows = [[index[y] for y in graph[x]] for x in order]
    assert all(Counter(r) == Counter({j: m for j, m in enumerate(row) if m})
               for r, row in zip(rows, M))
    print("Matrix:", n, "x", n, "negative entries 0, zero rows 0, max entry",
          max(map(max, M)))
    return M, rows


def mv(rows, v):
    # Sparse multiplication M v. Repeated indices count multiplicities.
    return [sum(v[j] for j in row) for row in rows]


def charpoly(rows):
    # Exact traces from powers applied to every basis vector. Newton's
    # identities give the monic characteristic polynomial, descending.
    n = len(rows)
    cols = [[int(i == j) for i in range(n)] for j in range(n)]
    coeffs, tr = [1], [0]
    for k in range(1, n + 1):
        cols = [mv(rows, v) for v in cols]
        tr.append(sum(col[i] for i, col in enumerate(cols)))
        total = -sum(coeffs[k-j] * tr[j] for j in range(1, k+1))
        c, remainder = divmod(total, k)
        assert remainder == 0
        coeffs.append(c)
    return coeffs


def peel(p):
    mult = {}
    for root in (0, 1, -1):
        mult[root] = 0
        while len(p) > 1:
            q = [p[0]]
            for a in p[1:]:
                q.append(root*q[-1] + a)
            if q[-1]:
                break
            p = q[:-1]
            mult[root] += 1
    print("det(xI-M) = x^%d (x-1)^%d (x+1)^%d P_%d(x)" %
          (mult[0], mult[1], mult[-1], len(p)-1))
    assert len(p)-1 == 71
    return p


def show_poly(p):
    terms = []
    for i, a in enumerate(p):
        if not a:
            continue
        k = len(p)-1-i
        symbol = ("x" if k == 1 else "x^" + str(k)) if k else ""
        coeff = "" if symbol and abs(a) == 1 else str(abs(a))
        sign = " - " if a < 0 else (" + " if terms else "")
        terms.append(sign + coeff + ("*" if coeff and symbol else "") + symbol)
    return "".join(terms)


def prove_polynomial(p):
    n = len(p)-1
    a = p[::-1]
    # Map (0,1) and (1,infinity) separately to the positive ray.
    # Inspect (1+t)^n P(t/(1+t)) and P(1+t) in ascending powers of t.
    below = [sum(a[j]*comb(n-j, k-j) for j in range(k+1)) for k in range(n+1)]
    above = [sum(a[j]*comb(j, k) for j in range(k, n+1)) for k in range(n+1)]
    signs = [x > 0 for x in above if x]
    assert max(below) < 0 and above[0] < 0 and above[-1] > 0
    assert sum(x != y for x, y in zip(signs, signs[1:])) == 1
    print("Descartes: no positive root <= 1 and exactly one root > 1.")

    # Irreducibility certificate over F_5. A prime degree n suffices:
    # divisibility into x^(5^n)-x permits only degrees 1 or n. Exclude 1.
    assert n > 1 and all(n % d for d in range(2, n) if d*d <= n)
    assert all(horner(p, i) % 5 for i in range(5))
    x = [0, 1] + [0]*(n-2)
    h = x
    for _ in range(n):
        t = [0]*(5*(n-1)+1)
        t[::5] = h  # Frobenius: (sum c_i*x^i)^5 = sum c_i*x^(5i)
        for k in range(len(t)-1, n-1, -1):
            c = t[k] % 5
            if c:
                for j in range(n):
                    t[k-n+j] -= c*a[j]
        h = [c % 5 for c in t[:n]]
    assert h == x
    print("P_%d irreducible over Q by reduction modulo 5." % n)


def horner(p, x):
    y = 0
    for c in p:
        y = y*x + c
    return y


def dec(q):
    return Decimal(q.numerator) / Decimal(q.denominator)


def growth(rows, p):
    # Hydrogen is first and fixed. A zero first coordinate stays zero,
    # so the other coordinates evolve by the 91 x 91 principal block.
    assert rows[0] == [0]
    v = [0] + [1]*(len(rows)-1)
    for k in range(1001):
        w = mv(rows, v)
        assert not w[0] and min(w[1:]) > 0
        if k in (250, 500, 1000):
            ratios = [Fraction(y, x) for x, y in zip(v[1:], w[1:])]
            lo, hi = min(ratios), max(ratios)
            print(f"k={k} Collatz-Wielandt width {dec(hi-lo):.4E}")
        v = w
    assert 1 < lo < hi and hi-lo < Fraction(1, 10**48)
    assert horner(p, lo) < 0 < horner(p, hi)
    scale = 10**48
    lower = (lo*scale).__floor__()
    upper = (hi*scale).__ceil__()
    print("Outward-rounded lower:", Decimal(lower)/scale)
    print("Outward-rounded upper:", Decimal(upper)/scale)
    mid = (lo+hi)/2
    residual = abs(horner(p, mid))
    assert residual < Fraction(1, 10**13)
    print("Absolute P(midpoint) residual (exact rational test):", format(dec(residual), ".5E"))
    return lo, hi


def verify_lengths(order, rows, lo, hi):
    # Independent direct evolution, no matrix or splitting. Compare it
    # with the additive length prediction at every step after entry.
    s = "1"
    lengths = [len(s)]
    for _ in range(48):
        s = say(s)
        lengths.append(len(s))
    seed = "1"
    day = 0
    while not set(split(seed)) <= set(order):
        seed = say(seed)
        day += 1
    initial = [order.index(a) for a in split(seed)]
    v = list(map(len, order))
    for k in range(day, 1002):
        size = sum(v[i] for i in initial)
        if k < len(lengths):
            assert size == lengths[k]
        v = mv(rows, v)
        ratio = Fraction(sum(v[i] for i in initial), size)
        if k in (10, 20, 30, 40, 47):
            actual = Fraction(lengths[k+1], lengths[k])
            assert ratio == actual
            print("Direct day %d: %d / %d = %s" %
                  (k, lengths[k+1], lengths[k], format(dec(actual), ".15f")))
        if k == 1000:
            print("Exact length recurrence, day 1000:", format(dec(ratio), ".40f"))
            assert abs(ratio-(lo+hi)/2) < Fraction(1, 10**40)
    print("All directly generated lengths through day 48 agree.")


def main():
    prove_rule()
    graph, hydrogen = atoms_from_one()
    order = naming_order(graph, hydrogen)
    M, rows = matrix(graph, order)
    p = peel(charpoly(rows))
    print("P(x) =", show_poly(p))
    prove_polynomial(p)
    lo, hi = growth(rows, p)
    verify_lengths(order, rows, lo, hi)
    table = [(i+1, SYMBOLS[i], x, ".".join(SYMBOLS[j] for j in rows[i]))
             for i, x in enumerate(order)]
    print(" Z El Word                                       Decay")
    for line in table:
        print("%2d %-2s %-42s %s" % line)
    if "--export" in sys.argv:
        import csv
        for filename, header, data in [
            ("elements.csv", ["Z", "Symbol", "Word", "Decay"], table),
            ("matrix.csv", ["Source"] + SYMBOLS, [[s]+row for s, row in zip(SYMBOLS, M)])
        ]:
            with open(filename, "w", encoding="ascii", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(data)
        with open("polynomial.txt", "w", encoding="ascii") as f:
            print(show_poly(p), file=f)
        with open("bounds.txt", "w", encoding="ascii") as f:
            print("lower =", lo, "\nupper =", hi, file=f)
    print("All checks passed.")


if __name__ == "__main__":
    main()
