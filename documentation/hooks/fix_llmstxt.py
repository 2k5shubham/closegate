"""Post-build hook: rewrite locale-prefixed URLs in llms.txt to canonical English.

The mkdocs-llmstxt plugin runs once per i18n locale and the last build
wins, so `site/llms.txt` and `site/llms-full.txt` end up containing
`/ja/...` prefixed URLs (or whichever locale built last in mkdocs-static-i18n).

closegate's canonical answer-discovery surface is the English locale at
the site root. This hook rewrites:

    https://docs.closegate.dev/ja/foo/index.md  →  https://docs.closegate.dev/foo/

…across both llms.txt and llms-full.txt. The transformation is
idempotent — running it twice is safe.

Wired via the `hooks:` key in mkdocs.yml.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

log = logging.getLogger("mkdocs.fix_llmstxt")

# Locales that mkdocs-static-i18n builds besides default `en`. If you
# add new locales, add them here so the rewrite catches them.
_LOCALES = ("de", "fr", "ja", "es", "it", "zh", "ko", "pt")

# Matches https://<host>/<locale>/<rest>  →  groups: (host, locale, rest)
_LOCALE_URL = re.compile(
    r"(https?://[^/\s]+)/(" + "|".join(_LOCALES) + r")/([^\s)]*)"
)

# Matches the `/index.md` suffix the plugin tacks on. Strip it so URLs
# resolve to the canonical HTML page.
_INDEX_MD_SUFFIX = re.compile(r"/index\.md(?=\s|$|\))")


def _rewrite(text: str) -> tuple[str, int]:
    """Rewrite a single file's content. Returns (new_text, count_changes)."""
    changes = 0

    def _locale_sub(m: re.Match[str]) -> str:
        nonlocal changes
        changes += 1
        host, _locale, rest = m.group(1), m.group(2), m.group(3)
        return f"{host}/{rest}"

    text = _LOCALE_URL.sub(_locale_sub, text)
    text, n = _INDEX_MD_SUFFIX.subn("/", text)
    changes += n
    return text, changes


def on_post_build(config: dict, **kwargs) -> None:
    """mkdocs post-build hook entry point."""
    site_dir = Path(config["site_dir"])
    targets = [site_dir / "llms.txt", site_dir / "llms-full.txt"]
    total_changes = 0
    for p in targets:
        if not p.is_file():
            log.warning("fix_llmstxt: %s not present, skipping", p)
            continue
        original = p.read_text(encoding="utf-8")
        rewritten, n = _rewrite(original)
        if n:
            p.write_text(rewritten, encoding="utf-8")
            log.info("fix_llmstxt: rewrote %d URLs in %s", n, p.name)
        else:
            log.info("fix_llmstxt: no changes needed in %s", p.name)
        total_changes += n
    log.info("fix_llmstxt: %d total URL rewrites", total_changes)
