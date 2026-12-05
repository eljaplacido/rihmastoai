"""A table of the page's scripts read as data: an object literal of JSON values, with the build areas' marked
blocks in it (``// >>> key`` ... ``// <<< key`` comment lines) and a trailing comma before its end."""

import json
import re


def js_object(text: str) -> dict:
    """The object literal ``text`` (``{...}``) as a dict, once comment lines and trailing commas are dropped."""
    plain = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    return json.loads(re.sub(r",(\s*)\}\s*\Z", r"\1}", plain.strip()))


def page_routes(js: str) -> dict:
    """cockpit/static/core.js ``PAGE_ROUTES``: view -> route."""
    return js_object(re.search(r"PAGE_ROUTES = (\{.*?\});", js, re.S).group(1))
