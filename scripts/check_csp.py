#!/usr/bin/env python3
"""Check that CloudFront's Content-Security-Policy header covers the site's own.

The policy is written in config.toml (allowed_domains; tabi adds the Umami and
giscus domains itself) and tabi puts it in a <meta> tag on every page.
CloudFront sends a copy as a header (response headers policy
idle-ti-me-security-headers), plus frame-ancestors, which a <meta> tag can't
carry. Browsers enforce both: a source the pages need and the header lacks is
blocked on the live site, even though the page's own policy allows it.

This compares the policy of the built pages with the header the live site sends:
- a source the build needs and the header lacks: error. Add it to the header
  first, then deploy (--print gives the value to paste);
- a source only in the header, or no header at all, or the site unreachable:
  warning.

validate.yml runs it on pull requests, publish.yml on each deploy. Stdlib only.
Usage: python3 scripts/check_csp.py [public_dir] [url]
       python3 scripts/check_csp.py --print [public_dir]
       (defaults: public  https://idle-ti.me/)
"""

import html
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Directives a <meta> tag can't carry: only the header has them.
HEADER_ONLY = {"frame-ancestors", "report-uri", "report-to", "sandbox"}
# Added to the build's policy to make the header.
HEADER_EXTRA = {"frame-ancestors": ["'self'"]}


def parse(policy):
    """{directive: [sources]}, in order, without duplicates."""
    directives = {}
    for part in policy.split(";"):
        words = part.split()
        if words:
            sources = directives.setdefault(words[0].lower(), [])
            sources.extend(w for w in words[1:] if w not in sources)
    return directives


def build_policy(public):
    """Every source of every directive the built pages' <meta> CSPs use."""
    policy = {}
    for page in sorted(public.rglob("*.html")):
        text = page.read_text(encoding="utf-8", errors="replace")
        tag = re.search(r"<meta[^>]*Content-Security-Policy[^>]*>", text, re.I)
        content = tag and re.search(r'content="([^"]*)"', tag.group(0))
        if content:
            for directive, sources in parse(html.unescape(content.group(1))).items():
                merged = policy.setdefault(directive, [])
                merged.extend(s for s in sources if s not in merged)
    return policy


def serialise(policy):
    return "; ".join(" ".join([directive, *sources]) for directive, sources in policy.items())


def main():
    args = sys.argv[1:]
    printing = "--print" in args
    args = [a for a in args if a != "--print"]
    public = Path(args[0]) if args else ROOT / "public"
    url = args[1] if len(args) > 1 else "https://idle-ti.me/"

    built = build_policy(public)
    if not built:
        print(f"::warning::No Content-Security-Policy <meta> in {public}: nothing to compare.")
        return 0
    if printing:
        print(serialise({**built, **HEADER_EXTRA}))
        return 0

    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as response:
            header = response.headers.get("Content-Security-Policy")
    except (urllib.error.URLError, TimeoutError) as error:
        print(f"::warning::Could not read the CSP header of {url}: {error}")
        return 0
    if not header:
        print(f"::warning::{url} sends no Content-Security-Policy header: only the <meta> tag applies.")
        return 0

    live = parse(header)
    status = 0
    for directive, sources in built.items():
        missing = [s for s in sources if s not in live.get(directive, [])]
        if missing:
            print(f"::error::The CSP header lacks {directive} {' '.join(missing)}, which the build needs: "
                  "update the response headers policy idle-ti-me-security-headers (scripts/check_csp.py --print).")
            status = 1
    for directive, sources in live.items():
        extra = [s for s in sources if s not in built.get(directive, [])]
        if extra and directive not in HEADER_ONLY:
            print(f"::warning::The CSP header allows {directive} {' '.join(extra)}, which the build no longer uses.")
    if status == 0:
        print("The CSP header covers the build's policy.")
    return status


if __name__ == "__main__":
    sys.exit(main())
