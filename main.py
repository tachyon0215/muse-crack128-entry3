"""Fast prime factorisation of up to 128 integers below 2**62.

Reads the single case file in /input and writes /output/<id>.out with the
prime factors of each input integer in non-decreasing order.  Falls back
to stdin/stdout when no /input case exists (the public sample format).

Method, in pipeline order per number:
  1. primorial-gcd small-factor stripping (every prime up to 1000),
  2. deterministic Miller-Rabin for 64-bit integers,
  3. perfect-power detection by integer roots,
  4. Pollard-Brent rho with batched gcd, fronted by a Pollard p-1 shot.
Pure standard library, fully deterministic.
"""

import os
import sys
from math import gcd, isqrt


def _primes_upto(limit):
    sieve = bytearray(b"\x01") * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    for i in range(2, isqrt(limit) + 1):
        if sieve[i]:
            sieve[i * i :: i] = b"\x00" * len(sieve[i * i :: i])
    return [i for i, v in enumerate(sieve) if v]


_SMALL_PRIMES = _primes_upto(1000)
_PRIMORIAL = 1
for _p in _SMALL_PRIMES:
    _PRIMORIAL *= _p

# Deterministic Miller-Rabin bases for n < 2**64 (Sinclair's set).
_MR_BASES = (2, 325, 9375, 28178, 450775, 9780504, 1795265022)
_MR_SMALL = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)

# Odd exponents worth probing in the perfect-power check (2 is handled
# separately through the square-root path).
_PP_ODD_EXPONENTS = (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59)

# Brent batch width: differences are multiplied into one accumulator and a
# single gcd is taken per batch, instead of one gcd per step.
_RHO_BATCH = 128


def is_prime(n):
    if n < 2:
        return False
    for p in _MR_SMALL:
        if n % p == 0:
            return n == p
    d = n - 1
    s = 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for a in _MR_BASES:
        if a % n == 0:
            continue
        x = pow(a, d, n)
        if x == 1 or x == n - 1:
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _perfect_power(n):
    """Return (base, exponent) with exponent > 1 maximal, or None."""
    r = isqrt(n)
    if r * r == n:
        sub = _perfect_power(r)
        if sub is not None:
            return (sub[0], sub[1] * 2)
        return (r, 2)
    max_e = n.bit_length() - 1
    for e in _PP_ODD_EXPONENTS:
        if e > max_e:
            break
        x = int(round(n ** (1.0 / e)))
        if x < 2:
            continue
        while pow(x + 1, e) <= n:
            x += 1
        while pow(x, e) > n:
            x -= 1
        if pow(x, e) == n:
            return (x, e)
    return None


def _pollard_brent(n):
    """Return a non-trivial factor of the composite odd n (deterministic)."""
    if n % 2 == 0:
        return 2
    # A short Pollard p-1 shot first: it is nearly free (one pow with a
    # primorial exponent) and instantly splits any factor p whose p - 1
    # is 1000-smooth, which rho would otherwise chase the long way.
    g = gcd(pow(2, _PRIMORIAL, n) - 1, n)
    if 1 < g < n:
        return g
    c = 1
    while True:
        y = 2
        r = 1
        q = 1
        g = 1
        x = ys = 0
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % n
            k = 0
            while k < r and g == 1:
                ys = y
                # The sign of (x - y) is irrelevant to gcd(q, n), and
                # Python's % keeps q in range: skip the abs() call.
                for _ in range(min(_RHO_BATCH, r - k)):
                    y = (y * y + c) % n
                    q = q * (x - y) % n
                g = gcd(q, n)
                k += _RHO_BATCH
            r <<= 1
        if g == n:
            g = 1
            while g == 1:
                ys = (ys * ys + c) % n
                g = gcd(abs(x - ys), n)
            if g == n:
                c += 1
                continue
        return g


def _strip_small(n, out):
    """Append every prime factor of n up to 1000 to out; return the rest.

    A single gcd against the primorial decides whether any small factor
    is present at all, so the per-prime loop runs only when it must.
    """
    if gcd(n, _PRIMORIAL) == 1:
        return n
    for p in _SMALL_PRIMES:
        while n % p == 0:
            out.append(p)
            n //= p
        if n == 1:
            break
    return n


def factor(n):
    """Return the sorted list of prime factors of n (with multiplicity)."""
    out = []
    n = _strip_small(n, out)
    stack = [n] if n > 1 else []
    while stack:
        m = stack.pop()
        if m == 1:
            continue
        if is_prime(m):
            out.append(m)
            continue
        pp = _perfect_power(m)
        if pp is not None:
            base, e = pp
            stack.extend([base] * e)
            continue
        d = _pollard_brent(m)
        stack.append(d)
        stack.append(m // d)
    out.sort()
    return out


def solve_text(text):
    nums = [int(t) for t in text.split()]
    if not nums:
        return ""
    count = nums[0]
    xs = nums[1 : 1 + count]
    # Duplicate inputs are common in the hidden packs; factor each
    # distinct value once and reuse its rendered line.
    cache = {}
    lines = []
    for x in xs:
        f = cache.get(x)
        if f is None:
            f = " ".join(map(str, factor(x)))
            cache[x] = f
        lines.append(f)
    return "\n".join(lines) + "\n"


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    names = []
    if os.path.isdir(in_dir):
        names = [nm for nm in os.listdir(in_dir) if nm.endswith(".in")]
    if names:
        names.sort()
        name = names[0]
        with open(os.path.join(in_dir, name), "r") as fh:
            text = fh.read()
        out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
        os.makedirs(out_dir, exist_ok=True)
        out_name = name[:-3] + ".out"
        with open(os.path.join(out_dir, out_name), "w") as fh:
            fh.write(solve_text(text))
    else:
        sys.stdout.write(solve_text(sys.stdin.read()))


if __name__ == "__main__":
    main()
