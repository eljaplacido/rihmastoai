"""Signals collected by themselves, in a real browser (FR-SIG1-AC-11; M-166).

The Square has no 'Log a signal by hand' in its header: hand entry is only the small Add one by hand at the bottom of
the needs. As a product owner, the game's Telegram find shows IT's steps and Ask Rihma; as IT, Read this Telegram
group takes the chat id, the source is collected and the Chat and community cell reads ok. Checked at 1440 and 390
pixels, dark too: nothing sideways, every control named, no console error, failed request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_tools import CHAT, SquareToolsUi  # noqa: E402

CHATS = "Chat and community"


class SquareCollectUiTest(SquareToolsUi):
    def test_FR_SIG1_AC_11_no_hand_entry_in_the_header_and_it_reads_the_telegram_group(self):
        b = self.browser
        self.sign_in()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square"})
        b.wait("!!document.querySelector('#needs-h')", "the Square for all projects", 60)
        self.assertFalse(b.eval("!!document.querySelector('.page-head [data-control=\"log_signal\"]')"))
        self.assertTrue(b.eval("!!document.querySelector('details.sq-hand #log-signal')"))   # folded at the bottom
        self.assertIn("only when it came in some other way", b.eval("document.querySelector('details.sq-hand').textContent"))
        self.square()
        text = self.open_tile(CHATS)
        self.assertIn("Telegram", text)
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"sq-tg-ask:{self.game.pid}\"]')"))   # not IT
        self.check("the telegram find as a product owner")
        self.close_drawer()
        self.sign_in(persona="it", person="Ilkka Example")
        self.square()
        self.open_tile(CHATS)
        b.type(f'[data-key="sq-tg-chat:{self.game.pid}"]', CHAT)
        b.click(f'[data-key="sq-tg-set:{self.game.pid}"]', what="Read this Telegram group")
        self.toast("collected")
        b.wait(self.tile(CHATS) + ".classList.contains('s-ok') || " + self.tile(CHATS) + ".dataset.state === 'ok'",
               "the chat cell ok", 60)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square?project={self.ferry.pid}"})
        b.wait("!!document.querySelector('[data-key=\"sq-tg-open\"]')", "Feedback chat button on ferry without t.me/", 60)
        b.click('[data-key="sq-tg-open"]', what="Feedback chat")
        panel = b.wait("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !d.innerText.includes('Reading the records') ? d.innerText : ''; })()", "ferry feedback chat drawer")
        self.assertIn("Feedback chat on Telegram", panel)
        self.assertIn("TG_BOT_TOKEN", panel)
        self.assertIn("TG_WEBHOOK_SEC", panel)
        b.type(f'[data-key="sq-tg-chat:{self.ferry.pid}"]', "-1002222222222")
        b.click(f'[data-key="sq-tg-set:{self.ferry.pid}"]', what="Read this Telegram group on ferry")
        self.toast("collected")
        b.click('[data-key="sq-tg-open"]', what="Reopen ferry feedback chat")
        b.wait(f"!!document.querySelector('[data-key=\"sq-tg-clear:{self.ferry.pid}\"]')", "Stop reading this chat")
        b.click(f'[data-key="sq-tg-clear:{self.ferry.pid}"]', what="Stop reading this chat")
        self.toast("no longer reads its Telegram feedback chat")
        self.dark()
        self.phone("the square after the telegram group")


if __name__ == "__main__":
    unittest.main()
