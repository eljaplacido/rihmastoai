"""The nature-inspired features, explained (FR-NAT1): each organism Rihmasto's design borrows a mechanism from, in
English and Finnish, what the mechanism is, and where it lives in Rihmasto now, or the open item it waits on.

The design page (docs/gnomon-factory.html) labels its parts with organisms in italics; this table is the lasting
answer the cockpit (Settings, Inspired by nature) and Ask Rihma give. Honest by rule: a mechanism not built yet says
so and names its open item, never a view that does not do it. ``view`` is a view id of cockpit/ui_map.json, so each
row has its Take me there.

Pure data; reading only.
"""

from __future__ import annotations

from typing import Any

BUILT, PARTLY, NOT_YET = "built", "partly", "not built yet"
ROWS: tuple[dict[str, Any], ...] = (
    {"key": "mycelium", "en": "mycelium", "fi": "sienirihmasto",
     "mechanism": "a network that links what grows apart and carries what each part needs",
     "mekanismi": "verkko, joka yhdistää erillään kasvavat osat ja kuljettaa kullekin sen tarvitseman",
     "where": "the name Rihmasto and the Live map: agents, Rihmasto's core and where things run, linked",
     "missa": "nimi Rihmasto ja Live map: agentit, Rihmaston ydin ja ajoympäristöt yhdessä kartassa",
     "view": "map", "module": "cockpit/static/mycelium.js", "status": BUILT},
    {"key": "slime_mould", "en": "slime-mould trail", "fi": "limasienen jälki",
     "mechanism": "a trail laid down as it moves, never erased, that later moves follow",
     "mekanismi": "liikkuessa jätetty jälki, jota ei pyyhitä ja jota myöhemmät liikkeet seuraavat",
     "where": "the ledger: hash-chained and insert-only, every view a projection of it",
     "missa": "tapahtumaloki (ledger): ketjutettu tiivisteillä, vain lisäyksiä, jokainen näkymä luetaan siitä",
     "view": "ledger", "module": "kernel/ledgerstore.py", "status": BUILT},
    {"key": "t_cell", "en": "T-cell priming", "fi": "T-solujen aktivointi",
     "mechanism": "act only when two signals agree: it is warranted and it is permitted",
     "mekanismi": "toimitaan vain kun kaksi signaalia täsmää: on syy ja on lupa",
     "where": "the decision gates: a named person decides, bound to exactly what was decided",
     "missa": "päätösportit: nimetty ihminen päättää, ja päätös sidotaan juuri siihen mistä päätettiin",
     "view": "decide", "module": "kernel/gate.py", "status": BUILT},
    {"key": "innate_immunity", "en": "innate immunity", "fi": "synnynnäinen immuniteetti",
     "mechanism": "fast reflexes that need no learning: retry, recall, roll back",
     "mekanismi": "nopeat refleksit ilman oppimista: yritä uudelleen, palauta, peru",
     "where": "self-healing: incidents opened by rule, their causes and remedies, work going on with every model down",
     "missa": "itsekorjautuvuus: häiriöt avautuvat säännöillä, syyt ja korjaukset, työ jatkuu vaikka mallit "
              "ovat alhaalla",
     "view": "incidents_all", "module": "kernel/heal_fix.py", "status": BUILT},
    {"key": "immune_memory", "en": "immune memory", "fi": "immuunimuisti",
     "mechanism": "remember each infection so the next one of its kind is met at once",
     "mekanismi": "jokainen tartunta muistetaan, jotta seuraava samanlainen torjutaan heti",
     "where": "lessons: an incident's fix leaves a check behind, and Health's causes are judged once for all",
     "missa": "opit: häiriön korjaus jättää jälkeensä tarkistuksen, ja Healthin syyt arvioidaan kerran kaikille",
     "view": "health_all", "module": "kernel/health_causes.py", "status": PARTLY,
     "open": "a sweep and regression test carried by every fix"},
    {"key": "octopus", "en": "octopus arms", "fi": "mustekalan lonkerot",
     "mechanism": "arms that act on their own, each with its own task, under one body",
     "mekanismi": "lonkerot toimivat itsenäisesti omissa tehtävissään yhden kehon ohjauksessa",
     "where": "the coding agents and Gnomon's cells: scout, builder, verifier, each in its own lane",
     "missa": "koodausagentit ja Gnomonin solut: tiedustelija, rakentaja, tarkastaja, kukin omalla kaistallaan",
     "view": "swarm", "module": "kernel/swarm.py", "status": BUILT},
    {"key": "termites", "en": "termites", "fi": "termiitit",
     "mechanism": "build together by leaving typed marks in the shared work, never by talking",
     "mekanismi": "rakennetaan yhdessä jättämällä merkkejä yhteiseen työhön, ei puhumalla",
     "where": "the workspace and the canon: typed records pinned to a revision, the one channel between agents",
     "missa": "työtila ja kaanon: tyypitetyt tietueet sidottuna versioon, agenttien ainoa yhteinen kanava",
     "view": "console", "module": "kernel/workspace.py", "status": BUILT},
    {"key": "bees_ants", "en": "bees and ants", "fi": "mehiläiset ja muurahaiset",
     "mechanism": "explore, challenge, then commit, moved on by kinds of evidence rather than a clock",
     "mekanismi": "tutki, haasta ja sitoudu; eteenpäin vie näytön laji eikä kello",
     "where": "the stages a project moves through, each gate needing its kind of evidence",
     "missa": "vaiheet, joiden läpi projekti etenee; jokainen portti vaatii omanlaisensa näytön",
     "view": "overview", "module": "kernel/pipeline.py", "status": PARTLY,
     "open": "choosing the way of working by the kind of problem (Cynefin)"},
    {"key": "harvester_ants", "en": "harvester ants", "fi": "sadonkorjuumuurahaiset",
     "mechanism": "forage more when foragers come back with food: capacity follows verified progress per euro",
     "mekanismi": "keruuta lisätään kun kerääjät palaavat ruoan kanssa: kapasiteetti seuraa todennettua edistystä "
                  "euroa kohden",
     "where": "the yield scheduler is not built yet; budgets and tracking say what was spent",
     "missa": "tuottoon perustuvaa ajoitusta ei ole vielä rakennettu; budjetit ja seuranta kertovat kulutuksen",
     "view": "track", "module": "kernel/track.py", "status": NOT_YET, "open": "the yield scheduler"},
    {"key": "reef", "en": "reef", "fi": "koralliriutta",
     "mechanism": "many colonies sharing one structure: one writer per place, quotas from live pressure",
     "mekanismi": "monta yhdyskuntaa yhteisellä rakenteella: yksi kirjoittaja paikkaa kohden, kiintiöt kuormasta",
     "where": "leases and quotas across factories (the Reef) are not built yet; one machine's lanes are",
     "missa": "tehtaiden yhteiset vuokrat ja kiintiöt (Reef) puuttuvat vielä; yhden koneen kaistat on tehty",
     "view": "runners", "module": "kernel/lanes.py", "status": NOT_YET, "open": "the Reef: shared leases and quotas"},
)
STATUS_FI = {BUILT: "rakennettu", PARTLY: "osittain", NOT_YET: "ei vielä rakennettu"}


def rows(lang: str = "en") -> list[dict[str, Any]]:
    """Every organism, said in ``lang`` (``en`` or ``fi``): its name in both, the mechanism, where it lives."""
    fi = lang == "fi"
    out = []
    for r in ROWS:
        out.append({"key": r["key"], "name": r["fi"] if fi else r["en"], "en": r["en"], "fi": r["fi"],
                    "mechanism": r["mekanismi"] if fi else r["mechanism"], "where": r["missa"] if fi else r["where"],
                    "view": r["view"], "module": r["module"], "status": r["status"],
                    "status_said": STATUS_FI[r["status"]] if fi else r["status"], "open": r.get("open")})
    return out


def view(lang: str = "en") -> dict[str, Any]:
    """The table with its counts, for the cockpit's card and its route."""
    rs = rows(lang)
    built = sum(1 for r in rs if r["status"] == BUILT)
    line = (f"{built}/{len(rs)} on rakennettu; loput kertovat avoimen kohdan." if lang == "fi"
            else f"{built} of {len(rs)} are built; the rest name their open item.")
    return {"lang": lang, "rows": rs, "built": built, "total": len(rs), "line": line,
            "guide": "docs/guides/nature-inspired.md"}


__all__ = ["BUILT", "NOT_YET", "PARTLY", "ROWS", "rows", "view"]
