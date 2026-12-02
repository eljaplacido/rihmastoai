"""Finnish questions read into the English words Ask Rihma's answerers read (FR-ASK1): the same answer from the same
records, in English or Finnish alike.

Each rule is a Finnish phrasing, matched on word stems so the cases and the spoken forms fit ("testien tila", "testit ei
mene läpi"), and the English question that gets the state-based answer. A request to act ("synkkaa koodi", "korjaa
testit") is read into the English request the same rule answers, so it gets the same proposal. The specific rules
(tests, CI, a machine) come before the catch-all "onko ... kunnossa". A question none of them reads is left as it is.
"""

from __future__ import annotations

import re

RULES: tuple[tuple[str, str], ...] = (
    (r"\bvaati\w* (?:minua|minulta)\b|\bodottaa? minua\b|\bminun (?:pitää|täytyy|pitäisi) päättää\b|\bpäätettävää\b|"
     r"\bpäätöksiä odottaa\b|\bodottaa päätöstä\b", "what is waiting on me?"),
    (r"\bseuraava\w* (?:tehtävä|askel)\w*\b|\bmitä (?:minun )?(?:pitää|pitäisi|kannattaa) tehdä\b|\bmitä seuraavaksi\b",
     "what should I do next?"),
    (r"\bmiksi\b[^?.!]{0,40}\bci\b", "why is CI not working?"),
    (r"\bmiksi\b[^?.!]{0,40}\b(?:testi\w*|tarkistu\w*|skannau\w*)\b[^?.!]{0,30}\b(?:ei|eivät|epäonnistu\w*|punai\w*|"
     r"kaatu\w*)\b", "why are the tests failing?"),
    (r"\bmiksi\b[^?.!]{0,40}\briski\w*\b", "how is this project doing?"),
    (r"\bcompliance\w*|\bvaatimusten mukai\w*|\bsäännösten mukai\w*", "is it compliant?"),
    (r"\bautomaati\w*\b[^?.!]{0,40}\b(?:käynnissä|päällä|on|ajossa)\b|\bmitä automaatioita\b",
     "what runs by itself here?"),
    (r"\b(?:kuinka monta|montako|paljonko)\b[^?.!]{0,40}\blöydö\w*\b|\b(?:vakavi\w*|tärkei\w*|avoime\w*) löydö\w*\b|"
     r"\blöydökset\b", "what are the open findings?"),
    (r"\bmistä\b[^?.!]{0,20}\b(?:koodi|se|tämä|projekti)\b[^?.!]{0,10}\btulee\b|\bmissä (?:koodi|sen koodi) on\b",
     "where does the code come from?"),
    (r"\bonko\b[^?.!]{0,30}\b(?:julkaistu|julki|tuotannossa|käynnissä)\b|\bmissä (?:se|tämä) (?:pyörii|toimii)\b",
     "where is this running?"),
    (r"\bci\b", "is CI set up?"),
    (r"\btestien tila\b|\b(?:menevätkö|meneekö) testit\b|\btestikattavuus\b|\bkattavuus\b|\btestit\b[^?.!]{0,20}"
     r"\b(?:kunnossa|failaa\w*|feilaa\w*|läpi)\b|\bmitkä testit\b", "are the tests passing?"),
    (r"\bkorjaa\b[^?.!]{0,15}\btesti\w*", "fix the tests"),
    (r"\bsalaisuu\w*|\bsalasan\w*", "are there secrets in the code?"),
    (r"\btaulu\w*\b|\btyön alla\b|\bkesken\b", "what is on the board?"),
    (r"\bspe(?:ksi|sifikaatio)\w*|\bvaatimukset\b", "what is in the spec?"),
    (r"\bmikä estää\b|\bestää\w*\b|\bjumissa\b", "what is blocking it?"),
    (r"\bkuka\b[^?.!]{0,15}\b(?:tekee|tehnyt|tekevät|tehneet)\b", "who works on this?"),
    (r"\bajan tasalla\b|\bmikä haara\b|\bviimeisin commit\w*\b|\bmitä (?:\w+ ){0,3}(?:muuttui|tapahtunut|tapahtui)\b|"
     r"\bmitä uutta\b|\bcommitit\b", "what changed lately?"),
    (r"\bprojektin tila\w*\b|\bmikä on (?:sen |tämän )?(?:tila|tilanne)\b|\bmissä mennään\b|\bmiten (?:projekti|se|"
     r"tämä) voi\b", "what's the status of this project?"),
    (r"\bkuka omistaa\b|\bomistaja\w*\b", "who owns this?"),
    (r"\bmitä agentit\b|\bagentit (?:nyt|tekevät|tekee)\b", "which agents worked here"),
    (r"\bskannaa\b", "scan this project"),
    (r"\bsynkkaa\b|\bsynkronoi\w*\b", "sync with upstream"),
    (r"\blisää kone\w*\b", "add the machine this comes from"),
    (r"\bnäytä terveys\b|\bnäytä terveystila\b", "show health"),
    (r"\bkerää\b[^?.!]{0,25}palaut\w*", "collect the user feedback"),
    (r"\bluottamuksellinen\b", "is it confidential?"),
    (r"\b(?:paljonko|mitä) (?:se |tämä )?(?:maksaa|maksoi)\b|\bkustannu\w*\b|\bkulut\b", "what did the agents cost"),
    (r"\bhäiriö\w*\b|\bpoikkeam\w*\b", "any incidents?"),
    (r"\bkoneita\b|\bmitkä koneet\b", "which machines do I have?"),
    (r"\bonko\b[^?.!]{0,20}\b(?:terve|kunnossa|rikki)\b|\brikki\b", "is it healthy?"),
)
# A machine named in the words: "onko gpu1 päällä", "onko gpu1 yhteys kunnossa", "testaa yhteys gpu1",
# "mitä gpu1:llä tapahtuu", "hae uudet commitit gpu1:ltä"
REACH = re.compile(r"\bonko\s+([\w.-]+?)(?::n)?\s+(?:päällä|tavoitettavissa|yhteydessä|ylhäällä|käynnissä|yhteys "
                   r"kunnossa)\b|\btestaa yhteys (?:koneeseen )?([\w.-]+)", re.I)
ON_MACHINE = re.compile(r"\bmitä\s+([\w.-]+?):(?:llä|lla)\s+tapahtuu\b", re.I)
FETCH = re.compile(r"\bhae\b[^?.!]{0,25}\bcommit\w*\s+([\w.-]+?):(?:ltä|lta)\b", re.I)
COMPILED = tuple((re.compile(rx, re.I), en) for rx, en in RULES)
# A Finnish question: its letters or its question and request words. An English question is never read here, so
# "CI" or "compliance" in English words keeps its own answerer.
FINNISH = re.compile(r"[äö]|\b(?:onko|mikä|mitä|miksi|miten|missä|mistä|kuka|mitkä|näytä|korjaa|lisää|kerää|synkkaa|"
                     r"synkronoi|hae|testaa|skannaa|kerro|paljonko|montako|kuinka|tämä|tässä|projektin|testit|koodi)\b",
                     re.I)


def english(question: str) -> str | None:
    """The English words for a Finnish question one of the rules reads, else None."""
    q = str(question or "")
    if FINNISH.search(q) is None:
        return None
    up = REACH.search(q)
    if up:
        return f"is {up.group(1) or up.group(2)} reachable?"
    there = ON_MACHINE.search(q)
    if there:
        return f"what runs on {there.group(1)}?"
    fetch = FETCH.search(q)
    if fetch:
        return f"fetch the new commits from {fetch.group(1)}"
    return next((en for rx, en in COMPILED if rx.search(q)), None)
