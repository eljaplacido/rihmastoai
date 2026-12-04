# Inspired by nature

Rihmasto's design borrows mechanisms from living things. This page says, for each organism, the mechanism it lends,
and where that mechanism lives in Rihmasto now. A mechanism that is not built yet says so and names its open item:
nothing here claims more than the code does.

The same table is in the cockpit (**Settings, Inspired by nature**, in English or Finnish, each row with **Take me
there**) and in Ask Rihma ("explain the nature-inspired features", "which organisms?", "luonnosta inspiroituneet
ominaisuudet", "mitkä eliöt?"). It is read from `GET /api/organisms` (`?lang=fi` for Finnish); the table itself is
`kernel/organisms.py`. Reading only: nothing is recorded.

## In English

| Organism | The mechanism | Where it lives now |
|---|---|---|
| mycelium | a network that links what grows apart and carries what each part needs | the name Rihmasto and the Live map |
| slime-mould trail | a trail laid down as it moves, never erased, that later moves follow | the ledger: hash-chained, insert-only |
| T-cell priming | act only when two signals agree: it is warranted and it is permitted | the decision gates |
| innate immunity | fast reflexes that need no learning: retry, recall, roll back | self-healing: incidents, causes and remedies |
| immune memory | remember each infection so the next one of its kind is met at once | lessons: partly built (open: a sweep and regression test carried by every fix) |
| octopus arms | arms that act on their own, each with its own task, under one body | the coding agents and Gnomon's cells |
| termites | build together by leaving typed marks in the shared work | the workspace and the canon |
| bees and ants | explore, challenge, then commit, moved on by kinds of evidence | the stages and their gates: partly built (open: choosing the way of working by the kind of problem) |
| harvester ants | forage more when foragers come back with food | not built yet (open: the yield scheduler) |
| reef | many colonies sharing one structure, one writer per place | not built yet (open: the Reef, shared leases and quotas) |

## Suomeksi

| Eliö | Mekanismi | Missä se on nyt |
|---|---|---|
| sienirihmasto | verkko, joka yhdistää erillään kasvavat osat ja kuljettaa kullekin sen tarvitseman | nimi Rihmasto ja Live map |
| limasienen jälki | liikkuessa jätetty jälki, jota ei pyyhitä ja jota myöhemmät liikkeet seuraavat | tapahtumaloki (ledger) |
| T-solujen aktivointi | toimitaan vain kun kaksi signaalia täsmää: on syy ja on lupa | päätösportit |
| synnynnäinen immuniteetti | nopeat refleksit ilman oppimista: yritä uudelleen, palauta, peru | itsekorjautuvuus |
| immuunimuisti | jokainen tartunta muistetaan, jotta seuraava samanlainen torjutaan heti | opit: osittain rakennettu |
| mustekalan lonkerot | lonkerot toimivat itsenäisesti omissa tehtävissään yhden kehon ohjauksessa | koodausagentit ja Gnomonin solut |
| termiitit | rakennetaan yhdessä jättämällä merkkejä yhteiseen työhön, ei puhumalla | työtila ja kaanon |
| mehiläiset ja muurahaiset | tutki, haasta ja sitoudu; eteenpäin vie näytön laji eikä kello | vaiheet ja portit: osittain rakennettu |
| sadonkorjuumuurahaiset | keruuta lisätään kun kerääjät palaavat ruoan kanssa | ei vielä rakennettu (tuottoon perustuva ajoitus) |
| koralliriutta | monta yhdyskuntaa yhteisellä rakenteella, yksi kirjoittaja paikkaa kohden | ei vielä rakennettu (Reef: yhteiset vuokrat ja kiintiöt) |
