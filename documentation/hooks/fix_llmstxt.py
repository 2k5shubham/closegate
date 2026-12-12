"""Post-build hook: rewrite locale-prefixed URLs in llms.txt to canonical English.

The mkdocs-llmstxt plugin runs once per i18n locale and the last build
wins, so `site/llms.txt` and `site/llms-full.txt` end up containing
`/ja/...` prefixed URLs (or whichever locale built last in mkdocs-static-i18n).

closegate's canonical answer-discovery surface is the English locale at
the site root. This hook rewrites:

    https://docs.esploro.group/closegate/ja/foo/index.md  →  https://docs.esploro.group/closegate/foo/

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


# Matches <site_url>/<locale>/<rest>  →  groups: (base, locale, rest). Falls
# back to the bare host when site_url is unset. site_url may carry a path
# (https://docs.esploro.group/closegate/), so the base is taken from config.
def _locale_url(base: str | None) -> re.Pattern[str]:
    prefix = re.escape(base.rstrip("/")) if base else r"https?://[^/\s]+"
    return re.compile("(" + prefix + r")/(" + "|".join(_LOCALES) + r")/([^\s)]*)")


# Matches the `/index.md` suffix the plugin tacks on. Strip it so URLs
# resolve to the canonical HTML page.
_INDEX_MD_SUFFIX = re.compile(r"/index\.md(?=\s|$|\))")


class _LocalePassFilter(logging.Filter):
    """Drop warnings that only exist because i18n re-runs every plugin per locale.

    mkdocs-static-i18n builds each locale as a separate pass:

    * only that locale's pages exist in a pass, while the llmstxt
      ``sections`` globs match every locale's source files, so llmstxt warns
      "Page URI ... not found in the generated pages";
    * the rss plugin's ``on_config`` parses ``date_from_meta.default_time``
      in place, so the second pass sees a datetime and warns that the value
      "doesn't match the expected format" (then falls back to the same
      default).

    Both are expected and would otherwise fail ``mkdocs build --strict``.
    Any other warning from these plugins still surfaces.
    """

    def __init__(self, pattern: str):
        super().__init__()
        self._pattern = re.compile(pattern)

    def filter(self, record: logging.LogRecord) -> bool:
        return not self._pattern.search(record.getMessage())


def on_startup(command: str, dirty: bool) -> None:
    """Install the filters before any plugin runs."""
    logging.getLogger("mkdocs.plugins.mkdocs_llmstxt._internal.plugin").addFilter(
        _LocalePassFilter(r"Page URI '[^']+' not found in the generated pages")
    )
    logging.getLogger("mkdocs.plugins.[RSS-plugin]").addFilter(
        _LocalePassFilter(
            r"`date_from_meta\.default_time` value '\d{4}-\d\d-\d\d \d\d:\d\d:\d\d' "
            r"format doesn't match"
        )
    )


def _rewrite(text: str, base: str | None = None) -> tuple[str, int]:
    """Rewrite a single file's content. Returns (new_text, count_changes)."""
    changes = 0

    def _locale_sub(m: re.Match[str]) -> str:
        nonlocal changes
        changes += 1
        host, _locale, rest = m.group(1), m.group(2), m.group(3)
        return f"{host}/{rest}"

    text = _locale_url(base).sub(_locale_sub, text)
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
        rewritten, n = _rewrite(original, config.get("site_url"))
        if n:
            p.write_text(rewritten, encoding="utf-8")
            log.info("fix_llmstxt: rewrote %d URLs in %s", n, p.name)
        else:
            log.info("fix_llmstxt: no changes needed in %s", p.name)
        total_changes += n
    log.info("fix_llmstxt: %d total URL rewrites", total_changes)
