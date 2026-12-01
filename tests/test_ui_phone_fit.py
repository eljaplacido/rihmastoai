"""The views a sweep of a real home found too wide for a phone, or naming an element in place of its words (FR-UXO1).

On a phone (390 px) in light and dark, with a wide fallback font (Verdana unless ``RIHMA_UI_FONT`` names another, as a
Linux runner draws text wider): a card's labelled tools wrap under its title (IT checks: "Turn on N checks" and "Run
the IT checks now"); a part whose folder has a long unbroken name wraps in the parts list (Overview and AI tools); a
Gnomon safety suggestion's long file path wraps; a connect-all button with a long fix title wraps its words on Agent
activity; Try it's checklist and its report form fit. And a card whose title is a glossary term names its ⓘ "About <the term's words>", an attribute given an
element reads its words, and the graph's contradictions on Context are a chip that links to the graph's issues,
never "[object HTMLSpanElement]".

The project is generic: a shop app attached to a folder with a long name, its own weak Gnomon files
(tests/gnomon_posture_fakes.py). Three reads are changed in the page by the test, from the server's own answer: the
fixes gain a swarm fix with a long title, the context map's graph reports two contradictions, and Try it has one
check with a long command in it. "Nothing wider
than the phone" is measured against 390 px, not against ``innerWidth``: a mobile page that overflows widens its
layout viewport, so ``innerWidth`` grows with the overflow and would hide it. Skipped without Chrome.
"""

import base64
import fnmatch
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from gnomon_posture_fakes import WEAK  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory  # noqa: E402

PHONE = 390
PERSON = "Aino Virtanen"
# a folder name with no place to break: the kind of path a real project's parts and Gnomon files carry
LONG = "ShopApplicationKeptInAFolderWhoseNameRunsPastAnyPhoneScreenWithoutABreak"
FIX_TITLE = "Connect Claude Code where its sessions cannot hear you"
CONNECT = '[data-key="sw-connect-all:swarm-phone-test"]'
# what reaches past the phone's right edge outside a box that scrolls or clips it on purpose (a tab row, a table)
WIDE = f"""(() => {{ const out = [];
  for (const el of document.querySelectorAll('#main *')) {{
    const r = el.getBoundingClientRect();
    if (!r.width || r.right <= {PHONE} + 1) continue;
    let c = el.parentElement, clipped = false;
    while (c && c !== document.body) {{ if (getComputedStyle(c).overflowX !== 'visible') {{ clipped = true; break; }} c = c.parentElement; }}
    if (!clipped) out.push(el.tagName + '.' + (typeof el.className === 'string' ? el.className : '') + ' ' + Math.round(r.right)
      + ' ' + (el.textContent || '').trim().slice(0, 40));
  }}
  return out.slice(0, 6); }})()"""
# a card's icon or its ⓘ on a line of its own, apart from the title it belongs to (only the tools may go under it)
APART = """(() => { const out = [];
  for (const hd of document.querySelectorAll('#main .card-head')) {
    const t = hd.querySelector(':scope > .card-t'), tr = t && t.getBoundingClientRect();
    if (!tr || !tr.width) continue;
    for (const o of hd.querySelectorAll(':scope > .card-ic, :scope > .info-btn')) {
      const r = o.getBoundingClientRect();
      if (r.width && (r.bottom <= tr.top + 1 || r.top >= tr.bottom - 1)) out.push(o.className + ' apart from ' + t.textContent.slice(0, 40));
    }
  }
  return out.slice(0, 6); })()"""
# a button in a row of buttons or a card's tools lower than a phone's 40 px touch target (a wrapping label must not
# take the target's height away)
LOW = """[...document.querySelectorAll('#main .btns > .btn, #main .card-tools .btn')].filter((e) => {
  const r = e.getBoundingClientRect(); return r.width && r.height < 39.5; }).map((e) => Math.round(e.getBoundingClientRect().height)
  + ' ' + e.textContent.trim().slice(0, 40)).slice(0, 6)"""
OBJECT = r"""(() => { const said = [document.body.innerText].concat([...document.querySelectorAll('*')].flatMap((e) =>
  ['aria-label', 'title', 'placeholder', 'alt'].map((a) => e.getAttribute(a) || '')));
  return said.filter((t) => /\[object [A-Za-z]+\]/.test(t)).map((t) => t.slice(0, 80)); })()"""


class Served:
    """Changes chosen reads in the page: Chrome pauses each response whose URL matches, the test changes its JSON body
    and hands it on. Paused requests are taken in turn while the test waits (never inside the protocol's own loop)."""

    def __init__(self, browser: Browser, rules: dict) -> None:
        self.b, self.rules, self.paused = browser, rules, []
        note = browser._note

        def keep(msg: dict) -> None:
            if msg.get("method") == "Fetch.requestPaused":
                self.paused.append(msg["params"])
            else:
                note(msg)
        browser._note = keep
        browser.cmd("Fetch.enable", {"patterns": [{"urlPattern": p, "requestStage": "Response"} for p in rules]})

    def pump(self) -> None:
        self.b.eval("1")
        while self.paused:
            params = self.paused.pop(0)
            change = next((fn for p, fn in self.rules.items() if fnmatch.fnmatch(params["request"]["url"], p)), None)
            got = self.b.cmd("Fetch.getResponseBody", {"requestId": params["requestId"]})
            raw = base64.b64decode(got["body"]) if got.get("base64Encoded") else got["body"].encode("utf-8")
            data = change(json.loads(raw), params["request"]["url"]) if change and params.get("responseStatusCode") == 200 else None
            body = raw if data is None else json.dumps(data).encode("utf-8")
            self.b.cmd("Fetch.fulfillRequest", {"requestId": params["requestId"], "responseCode": params.get("responseStatusCode", 200),
                                                "responseHeaders": [{"name": "Content-Type", "value": "application/json"}],
                                                "body": base64.b64encode(body).decode("ascii")})

    def wait(self, expression: str, what: str, timeout: float = 30.0):
        end = time.monotonic() + timeout
        while True:
            self.pump()
            value = self.b.eval(expression)
            if value:
                return value
            if time.monotonic() > end:
                raise AssertionError(f"timed out waiting for {what}; the page: {self.b.state()}")
            time.sleep(0.1)


def more_fixes(data: dict, url: str) -> dict:
    """The fixes, with a swarm fix whose title is long: Agent activity's connect-all button carries it."""
    if url.split("?")[0].endswith("/api/fixes"):
        projects = [p for f in data.get("fixes") or [] for p in f.get("projects") or []][:1] or ["shop"]
        data.setdefault("fixes", []).append({"id": "swarm-phone-test", "area": "swarm", "title": FIX_TITLE,
                                             "projects": projects * 5, "what": "connect", "why": "a test's fix"})
    return data


def two_contradictions(data: dict, url: str) -> dict:
    """The context map, with a graph whose check found two contradictions."""
    graph = data["map"].setdefault("graph", {})
    graph.update({"outcome": "answered", "nodes": graph.get("nodes") or {"requirement": 3}, "contradictions": 2})
    return data


def one_check(data: dict, url: str) -> dict:
    """Try it, with one check to try whose words run long (a command, a baseline commit), as an adopted project's do."""
    if url.split("?")[0].endswith("/try"):
        data["items"] = [{"criterion": "R-1-AC-1", "requirement": "R-1", "evidence": "not_measured",
                          "statement": "The existing behaviour is kept: the adopted code's own test suite keeps passing.",
                          "text": "Given the adopted code at baseline 0b75a08f0e9e, when its test suite runs "
                                  "(python -m pytest -q -p no:cacheprovider), check that the existing test suite keeps passing."}]
    return data


class PhoneFitUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-phone-")).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        lanes = mock.patch.dict(os.environ, {"GF_LANES": str(cls.tmp / "lanes"), "RIHMA_UI_FONT": os.environ.get("RIHMA_UI_FONT") or "Verdana"})
        lanes.start()
        cls.addClassCleanup(lanes.stop)
        cls.factory = Factory(cls.tmp / "home")
        cls.p = cls.attached(cls.factory, cls.tmp / LONG)
        cls.server, bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        cls.addClassCleanup(lambda: (cls.server.shutdown(), cls.server.server_close(), thread.join(5)))
        cls.browser = Browser(cls.chrome, cls.tmp / "chrome")
        cls.addClassCleanup(cls.browser.close)
        b = cls.browser
        b.cmd("Page.navigate", {"url": f"{cls.server.origin}/#k={bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#grid')", "signed in")
        cls.persona("developer")

    @staticmethod
    def attached(factory: Factory, where: Path):
        """A web service attached to a folder with a long name, holding its own weak Gnomon files."""
        (where / ".gnomon").mkdir(parents=True)
        (where / "app.py").write_text("print('shop')\n", encoding="utf-8")
        for name, text in WEAK.items():
            (where / ".gnomon" / name).write_text(text, encoding="utf-8")
        p = factory.new_project("Shop app", mode="assume", profile="web_service")
        p.update_meta(source_kind="attached", attached={"repo": str(where)})
        return p

    @classmethod
    def persona(cls, persona: str) -> None:
        b = cls.browser
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
        b.click("#person-chip", what="the person chip")
        b.eval("document.querySelector('#person').value = ''; true")
        b.type("#person", PERSON)
        b.click(f'label[for="pp-{persona}"]', what=f"the {persona} persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def phone(self, scheme: str, route: str, ready: str, served: Served | None = None) -> None:
        """Open ``route`` on a phone in ``scheme`` and wait for ``ready``; then nothing reaches past 390 px."""
        b = self.browser
        b.step = f"{scheme} {route}"
        b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}]})
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": PHONE, "height": 844, "deviceScaleFactor": 1, "mobile": True})
        b.eval("location.hash = '#/home'; true")
        b.wait("!!document.querySelector('#grid')", "home")
        b.eval(f"location.hash = {json.dumps(route)}; true")
        (served or b).wait(f"document.documentElement.dataset.theme === '{scheme}' && ({ready})", f"{route} in {scheme}")
        b.eval("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 200))))")
        self.assertEqual(b.eval(WIDE), [], f"wider than the phone: {route} in {scheme}")
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth"), PHONE, f"{route} scrolls sideways in {scheme}")
        self.assertEqual(b.eval(APART), [], f"a card's icon or ⓘ apart from its title: {route} in {scheme}")
        self.assertEqual(b.eval(LOW), [], f"a button below the 40 px touch target: {route} in {scheme}")
        self.assertEqual(b.eval(OBJECT), [], f"an element named in place of its words: {route} in {scheme}")
        self.assertEqual(b.problems, [], f"console errors or failed requests: {route} in {scheme}")
        self.assertEqual(b.violations(), [], f"CSP violations: {route} in {scheme}")

    def test_FR_UXO1_AC_7_the_it_checks_card_tools_wrap_under_its_title_on_a_phone(self):
        tools = "document.querySelectorAll('#ito-set-h ~ .card-tools [data-key=ito-apply], [data-key=ito-run]').length === 2"
        for persona, scheme in (("developer", "light"), ("business_owner", "dark")):
            self.persona(persona)
            self.phone(scheme, f"#/p/{self.p.pid}/itops", tools)
            # both tools stay 40 px touch targets (small buttons, made to wrap their words)
            self.assertGreaterEqual(self.browser.eval("Math.min(...[...document.querySelectorAll('[data-key=ito-apply], [data-key=ito-run]')]"
                                                      ".map((e) => e.getBoundingClientRect().height))"), 39.5)
            said = self.browser.eval("document.querySelector('[data-key=ito-apply]').textContent")
            self.assertTrue(said.startswith("Turn on"), said)        # the set is proposed, not on: both tools show
        self.persona("developer")

    def test_FR_UXO1_AC_7_a_cards_icon_and_info_stay_on_its_long_titles_line_on_a_phone(self):
        # "Where the work went: development or conformance" is longer than a phone's card: it is cut, its icon and ⓘ stay
        long_title = "[...document.querySelectorAll('.card-head > .card-t')].some((t) => t.scrollWidth > t.clientWidth + 1)"
        for scheme in ("light", "dark"):
            self.phone(scheme, f"#/p/{self.p.pid}/overview", long_title)

    def test_FR_UXO1_AC_7_a_part_with_a_long_folder_name_wraps_on_overview_and_ai_tools(self):
        part = f"[...document.querySelectorAll('.ait-part')].some((li) => li.textContent.includes({json.dumps(LONG)}))"
        for scheme in ("light", "dark"):
            for view in ("aitools", "overview"):
                self.phone(scheme, f"#/p/{self.p.pid}/{view}", part)
                # the example folder keeps its backslashes (an unescaped "\t" in it was a tab, "\r" a line break)
                self.assertEqual(self.browser.eval("document.querySelector('[data-control=parts] input').placeholder"),
                                 "C:\\path\\to\\another\\repo-or-folder")

    def test_FR_UXO1_AC_7_a_gnomon_safety_suggestions_long_file_path_wraps(self):
        sug = f"[...document.querySelectorAll('.gp-sug code')].some((c) => c.textContent.includes({json.dumps(LONG)}))"
        for scheme in ("light", "dark"):
            self.phone(scheme, f"#/p/{self.p.pid}/gnomon_posture", sug)

    def test_FR_UXO1_AC_7_a_connect_all_button_with_a_long_fix_title_wraps_on_agent_activity(self):
        b = self.browser
        self.persona("business_owner")
        served = Served(b, {"*/api/fixes*": more_fixes})
        try:
            for scheme in ("light", "dark"):
                self.phone(scheme, "#/agents", f"!!document.querySelector({CONNECT!r})", served)
                label = b.eval(f"document.querySelector({CONNECT!r}).textContent")
                self.assertEqual(label, FIX_TITLE + " (5)")          # the whole title, wrapped: nothing cut away
        finally:
            b.cmd("Fetch.disable")
            self.persona("developer")

    def test_FR_UXO1_AC_7_the_try_it_checklist_and_its_report_form_fit_a_phone(self):
        b = self.browser
        served = Served(b, {"*/try*": one_check})
        try:
            for scheme in ("light", "dark"):
                self.phone(scheme, f"#/p/{self.p.pid}/try", "!!document.querySelector('.trylist .tryitem')", served)
                b.click(".tryitem .report-d summary", what="Report what you saw")
                b.wait("!!document.querySelector('.report-d[open] textarea')", "the report form")
                self.assertEqual(b.eval(WIDE), [], f"the report form is wider than the phone in {scheme}")
                self.assertLessEqual(b.eval("document.documentElement.scrollWidth"), PHONE)
        finally:
            b.cmd("Fetch.disable")

    def test_FR_UXO1_AC_12_a_card_titled_by_a_glossary_term_names_its_info_button_by_the_terms_words(self):
        b = self.browser
        for scheme in ("light", "dark"):
            self.phone(scheme, f"#/p/{self.p.pid}/agentops", "!!document.querySelector('#aop-overhead-h') && !!document.querySelector('#aop-drift-h')")
            for card in ("aop-overhead", "aop-drift"):
                title = b.eval(f"document.querySelector('#{card}-h').textContent")
                named = b.eval(f"document.querySelector('[aria-labelledby={card}-h] .info-btn').getAttribute('aria-label')")
                self.assertEqual(named, "About " + title)
            b.click("[aria-labelledby=aop-overhead-h] .info-btn", what="the overhead card's ⓘ")
            b.wait("!document.querySelector('#menu-pop').hidden", "the ⓘ's explanation")
            self.assertEqual(b.eval("document.querySelector('#menu-pop').getAttribute('aria-label')"),
                             b.eval("document.querySelector('#aop-overhead-h').textContent"))
            b.key("Escape", 27)
        # any attribute h() is given an element or a list for reads its words
        said = b.eval("(async () => { const c = await import('/static/core.js'); const term = c.h('span', null, 'Context', ' drift');"
                      " return c.h('b', { 'aria-label': [term, '!'], title: term }).outerHTML; })()")
        self.assertEqual(said, '<b aria-label="Context drift!" title="Context drift"></b>')

    def test_FR_UXO1_AC_12_the_graphs_contradictions_are_a_chip_linking_to_the_graphs_issues(self):
        b = self.browser
        served = Served(b, {"*/context-map*": two_contradictions})
        try:
            for scheme in ("light", "dark"):
                self.phone(scheme, f"#/p/{self.p.pid}/context", "!!document.querySelector('[data-key=cx-contradictions]')", served)
                line = b.eval("document.querySelector('[data-key=cx-contradictions]').closest('dd').textContent")
                self.assertTrue(line.endswith("· 2 contradictions"), line)
                self.assertEqual(b.eval("document.querySelector('[data-key=cx-contradictions]').getAttribute('href')"),
                                 f"#/p/{self.p.pid}/graph?issues=1")
        finally:
            b.cmd("Fetch.disable")
        b.click("[data-key=cx-contradictions]", what="the contradictions chip")
        b.wait(f"location.hash === '#/p/{self.p.pid}/graph?issues=1'", "the graph with only its issues")


if __name__ == "__main__":
    unittest.main()
