"""Finnish questions read into the English words Ask Rihma's answerers read (FR-ASK1): the same answer from the same
records, in English or Finnish alike.

Each rule is a Finnish phrasing, matched on word stems so the cases and the spoken forms fit ("testien tila", "testit ei
mene läpi"), and the English question that gets the state-based answer. A question none of them reads is left as it is.
"""

from __future__ import annotations

import re

RULES: tuple[tuple[str, str], ...] = (
    (r"\bvaati\w* (?:minua|minulta)\b|\bodottaa? minua\b|\bminun (?:pitää|täytyy|pitäisi) päättää\b|\bpäätettävää\b",
     "what is waiting on me?"),
    (r"\bseuraava\w* (?:tehtävä|askel)\w*\b|\bmitä (?:minun )?(?:pitää|pitäisi|kannattaa) tehdä\b|\bmitä seuraavaksi\b",
     "what should I do next?"),
    (r"\bmiksi\b[^?.!]{0,40}\b(?:testi\w*|tarkistu\w*|skannau\w*)\b[^?.!]{0,30}\b(?:ei|eivät|epäonnistu\w*|punai\w*|"
     r"kaatu\w*)\b", "why are the tests failing?"),
    (r"\bmiksi\b[^?.!]{0,40}\briski\w*\b", "how is this project doing?"),
    (r"\bautomaati\w*\b[^?.!]{0,40}\b(?:käynnissä|päällä|on|ajossa)\b|\bmitä automaatioita\b",
     "what runs by itself here?"),
    (r"\b(?:kuinka monta|montako|paljonko)\b[^?.!]{0,40}\blöydö\w*\b|\b(?:vakavi\w*|tärkei\w*|avoime\w*) löydö\w*\b|"
     r"\blöydökset\b", "what are the open findings?"),
    (r"\bmistä\b[^?.!]{0,20}\b(?:koodi|se|tämä|projekti)\b[^?.!]{0,10}\btulee\b|\bmissä (?:koodi|sen koodi) on\b",
     "where does the code come from?"),
    (r"\bonko\b[^?.!]{0,30}\b(?:julkaistu|julki|tuotannossa|käynnissä)\b|\bmissä (?:se|tämä) (?:pyörii|toimii)\b",
     "where is this running?"),
    (r"\btestien tila\b|\b(?:menevätkö|meneekö) testit\b|\btestikattavuus\b|\bkattavuus\b",
     "what is the state of the tests?"),
    (r"\bajan tasalla\b|\bmikä haara\b|\bviimeisin commit\w*\b|\bmitä (?:koodissa )?muuttui\b", "what changed lately?"),
    (r"\bprojektin tila\w*\b|\bmikä on (?:sen |tämän )?(?:tila|tilanne)\b|\bmissä mennään\b",
     "what's the status of this project?"),
    (r"\bkuka omistaa\b|\bomistaja\w*\b", "who owns this?"),
    (r"\bmitä agentit\b|\bagentit (?:nyt|tekevät|tekee)\b", "which agents worked here"),
    (r"\bskannaa\b", "scan this project"),
    (r"\bluottamuksellinen\b", "is it confidential?"),
    (r"\b(?:paljonko|mitä) (?:se |tämä )?(?:maksaa|maksoi)\b|\bkustannu\w*\b|\bkulut\b", "what did the agents cost"),
    (r"\bhäiriö\w*\b|\bpoikkeam\w*\b", "any incidents?"),
    (r"\bonko\b[^?.!]{0,20}\b(?:terve|kunnossa)\b", "is it healthy?"),
)
REACH = re.compile(r"\bonko\s+([\w.-]+)\s+(?:päällä|tavoitettavissa|yhteydessä|ylhäällä|käynnissä)\b", re.I)
COMPILED = tuple((re.compile(rx, re.I), en) for rx, en in RULES)


def english(question: str) -> str | None:
    """The English words for a Finnish question one of the rules reads, else None."""
    q = str(question or "")
    up = REACH.search(q)
    if up:
        return f"is {up.group(1)} reachable?"
    return next((en for rx, en in COMPILED if rx.search(q)), None)
