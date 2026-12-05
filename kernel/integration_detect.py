"""What a project's code connects to, compared with the integrations it declares (FR-ITD1-AC-9).

Declared integrations are the plan's (spec.json ``integrations``, kernel/integration_decl.py). The code says more
than the plan: a database in its Compose file, a setting's name in its example environment, a driver in its
dependencies. ``detected`` reads the project's own files where they are (kernel/project_origin.py folders and
trees, kernel/origin_files.py ``Tree``), by rule and reading only:

- (a) Compose services' images: postgres, mysql or mariadb, mssql, mongo, redis, rabbitmq, kafka, minio,
  elasticsearch; each guesses an integration kind where one is declarable (postgres, mysql, sqlserver, s3 for minio),
  else says it is not a declarable kind yet;
- (b) setting NAMES, never values, in ``.env.example``, ``.env.sample`` and Compose ``environment``: ``*_URL``,
  ``*_DSN``, ``DATABASE_URL``, ``S3_*``, ``SNOWFLAKE_*``, ``BIGQUERY_*`` and the like, grouped by their prefix
  (``ORDERS_DB_URL`` and ``ORDERS_DB_PASSWORD`` are ``ORDERS_DB``). A real ``.env`` is never read;
- (c) drivers in the dependency manifests (requirements*.txt, pyproject.toml, package.json): psycopg, pymysql,
  pyodbc, boto3, the Snowflake connector, Google Cloud BigQuery or Storage, Azure Blob storage, pg, mysql2, mongodb,
  redis;
- (d) the project's own faces: the HTTP routes the latest assessment found, and its containers
  (kernel/insights_infra.py). These are what it serves, said beside, never proposed as an integration.

Each item: ``{key, what, kind_guess, evidence: [file:line], declared: name | None, proposal}``. ``compare`` sorts them
into detected but not declared, declared but not seen, and matched (on the kind, and on the name's prefix:
``ORDERS_DB_URL`` is ``orders_db``), with what could not be measured and why. ``declare_from`` declares an item's
proposal while the plan is open (integration_decl.declare: read access, internal data, its credentials by name), and
files a change once the plan is compiled (kernel/change.py ``submit``: the loop a compiled plan's integrations take).
``dismiss`` keeps a person's "not an integration" in ``integrations_dismissed.json`` and the ledger.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

DISMISSED = "integrations_dismissed.json"
MAX_EVIDENCE = 6
NO_FILES = "none of the project's folders is on this machine and it has no mirror: its files are not measured"
# (a word in the image's name, what it is, the declarable kind or None)
IMAGES = (("postgis", "a PostgreSQL database", "postgres"), ("postgres", "a PostgreSQL database", "postgres"),
          ("mariadb", "a MariaDB database", "mysql"), ("mysql", "a MySQL database", "mysql"),
          ("mssql", "a SQL Server database", "sqlserver"), ("sqlserver", "a SQL Server database", "sqlserver"),
          ("mongo", "a MongoDB database", None), ("valkey", "a Valkey (Redis) store", None),
          ("redis", "a Redis store", None), ("rabbitmq", "a RabbitMQ broker", None), ("kafka", "a Kafka broker", None),
          ("redpanda", "a Kafka (Redpanda) broker", None), ("minio", "MinIO object storage", "s3"),
          ("elasticsearch", "an Elasticsearch index", None), ("opensearch", "an OpenSearch index", None))
DRIVERS = {"psycopg": "postgres", "psycopg2": "postgres", "psycopg2-binary": "postgres", "psycopg-binary": "postgres",
           "asyncpg": "postgres", "pg": "postgres", "postgres": "postgres", "pymysql": "mysql", "mysqlclient": "mysql",
           "mysql-connector-python": "mysql", "aiomysql": "mysql", "mysql2": "mysql", "pyodbc": "sqlserver",
           "pymssql": "sqlserver", "mssql": "sqlserver", "tedious": "sqlserver", "boto3": "s3", "aioboto3": "s3",
           "@aws-sdk/client-s3": "s3", "snowflake-connector-python": "snowflake", "snowflake-sdk": "snowflake",
           "google-cloud-bigquery": "bigquery", "@google-cloud/bigquery": "bigquery", "google-cloud-storage": "gcs",
           "@google-cloud/storage": "gcs", "azure-storage-blob": "azure_blob", "@azure/storage-blob": "azure_blob",
           "pymongo": "mongo", "motor": "mongo", "mongodb": "mongo", "mongoose": "mongo", "redis": "redis",
           "ioredis": "redis"}
DECLARABLE = ("postgres", "mysql", "sqlserver", "sqlite", "snowflake", "bigquery", "databricks", "s3", "azure_blob",
              "gcs")
# A setting's prefix word and the kind it names (None: a system that is not a declarable kind yet).
FAMILY = {"S3": "s3", "MINIO": "s3", "SNOWFLAKE": "snowflake", "BIGQUERY": "bigquery", "GCS": "gcs",
          "AZURE_STORAGE": "azure_blob", "DATABRICKS": "databricks", "POSTGRES": "postgres", "POSTGRESQL": "postgres",
          "PG": "postgres", "MYSQL": "mysql", "MARIADB": "mysql", "MSSQL": "sqlserver", "SQLSERVER": "sqlserver",
          "MONGO": "mongo", "MONGODB": "mongo", "REDIS": "redis", "KAFKA": "kafka", "RABBITMQ": "rabbitmq",
          "ELASTICSEARCH": "elasticsearch"}
GROUPERS = ("S3", "MINIO", "SNOWFLAKE", "BIGQUERY", "GCS", "AZURE_STORAGE", "DATABRICKS")   # S3_BUCKET is S3's
_URL_NAME = re.compile(r"^([A-Z][A-Z0-9_]*?)_(?:URL|URI|DSN|CONNECTION_STRING|CONN_STR|ENDPOINT)$")
_NOT_A_SYSTEM = {"PUBLIC", "BASE", "SITE", "APP", "FRONTEND", "CALLBACK", "REDIRECT", "HOME", "HOMEPAGE", "NEXT",
                 "VITE", "REACT", "CORS", "ALLOWED", "LOGIN", "LOGOUT", "AUTH", "OAUTH", "SERVER", "HOST", "PORT"}
_DB_WORD = re.compile(r"(?:^|_)(?:DB|DATABASE|SQL|STORE)(?:_|$)")
_SETTING = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]{1,63})\s*=")
_COMPOSE_ENV = re.compile(r"^\s+-\s*([A-Z][A-Z0-9_]{1,63})\s*[=:]|^\s{4,}([A-Z][A-Z0-9_]{1,63})\s*:")
_IMAGE = re.compile(r"^\s+image:\s*[\"']?([^\s\"'#]+)")
_SERVICE = re.compile(r"^ {2}([A-Za-z0-9][A-Za-z0-9_.-]*):\s*(?:#.*)?$")
_REQ = re.compile(r"^\s*([A-Za-z0-9@][A-Za-z0-9@/._-]*)")
_QUOTED = re.compile(r"[\"']([A-Za-z0-9@][A-Za-z0-9@/._-]*)\s*(?:[<>=~!;\[\] ]|[\"'])")
_PKG_KEY = re.compile(r"^\s*\"([@A-Za-z0-9/._-]+)\"\s*:\s*\"")
ENV_FILES = (".env.example", ".env.sample")
SECRETISH = re.compile(r"PASSWORD|PASSWD|SECRET|TOKEN|ACCESS_KEY|SECRET_KEY|API_KEY|PRIVATE_KEY|CREDENTIAL")


def _compose(rel: str) -> bool:
    name = PurePosixPath(rel).name.lower()
    return name.endswith((".yml", ".yaml")) and (name.startswith("docker-compose") or name.startswith("compose"))


def _manifest(rel: str) -> str | None:
    name = PurePosixPath(rel).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        return "requirements"
    return name if name in ("pyproject.toml", "package.json") else None


def _add(found: dict[str, dict[str, Any]], key: str, what: str, kind: str | None, where: str, **more: Any) -> None:
    item = found.setdefault(key, {"key": key, "what": what, "kind_guess": kind, "evidence": [], **more})
    if where not in item["evidence"] and len(item["evidence"]) < MAX_EVIDENCE:
        item["evidence"].append(where)
    for k, v in more.items():
        if isinstance(v, list):
            item[k] = sorted(set(item.get(k) or []) | set(v))


def _image(found: dict[str, dict[str, Any]], image: str, where: str) -> None:
    full = image.split("@")[0].rsplit(":", 1)[0].lower() if "/" in image or ":" in image else image.lower()
    for word, what, kind in IMAGES:
        if word in full:
            _add(found, f"image:{word}", f"{what} (Compose image {image.split('@')[0]})", kind, where)
            return


def _names(tree: Any, rel: str) -> list[tuple[str, int]]:
    """The setting names an example environment file lists, with their lines; never a value."""
    return [(m.group(1), n) for n, line in enumerate(tree.text(rel).splitlines(), 1) if (m := _SETTING.match(line))]


def _services(text: str) -> list[dict[str, Any]]:
    """A Compose file's services: each one's image and the names its environment sets (never their values)."""
    out: list[dict[str, Any]] = []
    for n, line in enumerate(text.splitlines(), 1):
        if m := _SERVICE.match(line):
            out.append({"name": m.group(1), "image": None, "env": []})
        elif out and (m := _IMAGE.match(line)):
            out[-1]["image"] = (m.group(1), n)
        elif out and (m := _COMPOSE_ENV.match(line)):
            out[-1]["env"].append((m.group(1) or m.group(2), n))
    return out


def _system_image(image: str) -> bool:
    return any(word in image.lower() for word, _, _ in IMAGES)


def _drivers(found: dict[str, dict[str, Any]], tree: Any, rel: str, label: str) -> None:
    kind = _manifest(rel)
    for n, line in enumerate(tree.text(rel).splitlines(), 1):
        text = line.split("#", 1)[0] if kind != "package.json" else line
        if kind == "requirements":
            names = [m.group(1)] if (m := _REQ.match(text)) else []
        elif kind == "package.json":
            names = [m.group(1)] if (m := _PKG_KEY.match(text)) else []
        else:
            names = _QUOTED.findall(text) + ([m.group(1)] if (m := _REQ.match(text)) and "=" in text else [])
        for raw in names:
            system = DRIVERS.get(raw.lower().replace("_", "-"))
            if system:
                kind_guess = system if system in DECLARABLE else None
                _add(found, f"driver:{system}", f"a {system} driver in the dependencies", kind_guess,
                     f"{label}/{rel}:{n}", drivers=[raw])
                break


def _group(settings: list[tuple[str, str]]) -> dict[str, list[tuple[str, str]]]:
    """Setting names by the system's prefix: ORDERS_DB_URL and ORDERS_DB_PASSWORD are ORDERS_DB."""
    prefixes: set[str] = set()
    for name, _ in settings:
        m = _URL_NAME.match(name)
        pre = m.group(1) if m else "DATABASE"
        if (m or name == "DATABASE_URL") and pre.split("_")[0] not in _NOT_A_SYSTEM:
            prefixes.add(pre)
        fam = next((f for f in GROUPERS if name.startswith(f + "_")), None)
        if fam:
            prefixes.add(fam)
    out: dict[str, list[tuple[str, str]]] = {}
    for name, where in settings:
        pre = max((p for p in prefixes if name == p or name.startswith(p + "_")), key=len, default=None)
        if pre:
            out.setdefault(pre, []).append((name, where))
    return out


def _kind_of_prefix(pre: str, db_kinds: set[str]) -> str | None:
    words = pre.split("_")
    fam = next((FAMILY[w] for w in (pre, *words) if w in FAMILY), None)
    if fam:
        return fam if fam in DECLARABLE else None
    if _DB_WORD.search(pre):
        return next(iter(db_kinds)) if len(db_kinds) == 1 else None
    return "rest"


def _read_trees(project: Any) -> tuple[dict[str, dict[str, Any]], list[tuple[str, str]], list[str]]:
    from kernel import project_origin as po

    found: dict[str, dict[str, Any]] = {}
    settings: list[tuple[str, str]] = []
    trees = po.trees(po.folders(project), po.mirror(project))
    why = [] if trees else [NO_FILES]
    for label, tree in trees:
        for rel in tree.files:
            name = PurePosixPath(rel).name
            if _compose(rel):
                for svc in _services(tree.text(rel)):
                    if svc["image"]:
                        _image(found, svc["image"][0], f"{label}/{rel}:{svc['image'][1]}")
                    if not (svc["image"] and _system_image(svc["image"][0])):   # a database's own settings: not
                        settings += [(s, f"{label}/{rel}:{n}") for s, n in svc["env"]]   # the app's integration
            elif name in ENV_FILES:
                settings += [(s, f"{label}/{rel}:{n}") for s, n in _names(tree, rel)]
            elif _manifest(rel):
                _drivers(found, tree, rel, label)
    return found, settings, why


def _settings(found: dict[str, dict[str, Any]], settings: list[tuple[str, str]]) -> None:
    db_kinds = {i["kind_guess"] for i in found.values() if i["kind_guess"] in ("postgres", "mysql", "sqlserver")}
    for pre, rows in sorted(_group(settings).items()):
        kind = _kind_of_prefix(pre, db_kinds)
        names = sorted({n for n, _ in rows})
        for _, where in rows:
            _add(found, f"setting:{pre}", f"the settings {', '.join(names)}", kind, where, settings=names)


def _proposal(item: dict[str, Any], found: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    from kernel import integration_decl as idecl

    kind = item["kind_guess"]
    if kind not in idecl.KINDS:
        return None
    name = _name_for(item, found, kind)
    return {"name": name, "kind": kind, "via": idecl.KINDS[kind]["vias"][0], "access": "read",
            "data_classes": ["internal"], "credentials": _credentials(found, name),
            "purpose": f"detected in the code: {item['what']}"[:300]}


def _name_for(item: dict[str, Any], found: dict[str, dict[str, Any]], kind: str) -> str:
    """The name a declaration takes: the setting's prefix (ORDERS_DB is orders_db), the one setting group of the same
    kind when the item is an image or a driver, else the kind's own (postgres_db, s3_store)."""
    from kernel import integration_decl as idecl

    own = f"{kind}_db" if idecl.KINDS[kind]["family"] == "database" else f"{kind}_store"
    named = [i["key"].split(":", 1)[1] for i in found.values()
             if i["key"].startswith("setting:") and i["kind_guess"] == kind]
    if item["key"].startswith("setting:"):
        named = [item["key"].split(":", 1)[1]]
    name = named[0].lower() if len(named) == 1 else own
    return name if idecl.NAME.match(name) and name.upper().split("_")[0] not in idecl.RESERVED else own


def _credentials(found: dict[str, dict[str, Any]], name: str) -> list[str]:
    """The secret-looking setting NAMES of the declaration's own prefix (never its URL, ACCESS or KIND setting)."""
    from kernel import integration_decl as idecl

    pre = name.upper()
    group = found.get(f"setting:{pre}") or {}
    plain = {f"{pre}_{x}" for x in idecl.SETTINGS}
    return sorted(s for s in group.get("settings") or [] if SECRETISH.search(s) and s.startswith(pre + "_")
                  and s not in plain)


def _faces(project: Any, why: list[str]) -> list[dict[str, Any]]:
    from kernel import assess, insights_infra

    out = []
    try:
        routes = (assess.load(project).get("inventory") or {}).get("routes") or []
        out.append({"key": "faces:routes", "what": f"it serves {len(routes)} HTTP route(s) of its own",
                    "kind_guess": None, "evidence": [f"{r.get('file') or r.get('path')}" for r in routes[:3]],
                    "face": True})
    except (LookupError, OSError, ValueError):
        why.append("no assessment yet: the HTTP routes it serves are not measured (Assess it now)")
    try:
        boxes = [c for c in insights_infra.components(project) if c["kind"] in ("container", "compose", "multiplayer")]
    except (OSError, ValueError, KeyError):
        boxes = []
    if boxes:
        out.append({"key": "faces:containers", "what": f"it runs in {len(boxes)} container set(s)",
                    "kind_guess": None, "evidence": [c["label"] for c in boxes[:3]], "face": True})
    return out


def declared(project: Any) -> list[dict[str, Any]]:
    """The plan's declared integrations."""
    spec = project.read("spec.json") or {}
    return [d for d in spec.get("integrations") or [] if isinstance(d, dict) and d.get("name")]


def dismissed(project: Any) -> dict[str, dict[str, Any]]:
    got = project.read(DISMISSED, {}) or {}
    rows = got.get("dismissed") if isinstance(got, dict) else None
    return rows if isinstance(rows, dict) else {}


def _match(item: dict[str, Any], decls: list[dict[str, Any]]) -> str | None:
    """The declaration that covers the item: by its setting prefix or its proposed name. Only an item with no name of
    its own (an image or a driver named by its kind, as no single setting group of that kind names it) falls back on
    the kind, so a declared orders_db never hides a second database such as BILLING_DB."""
    pre = item["key"].split(":", 1)[1] if item["key"].startswith("setting:") else None
    prop = item.get("proposal") or {}
    for d in decls:
        if (pre and pre == str(d["name"]).upper()) or prop.get("name") == d["name"]:
            return str(d["name"])
    kind = item.get("kind_guess")
    nameless = pre is None and prop.get("name") in (None, f"{kind}_db", f"{kind}_store")
    return next((str(d["name"]) for d in decls if nameless and kind and d.get("kind") == kind), None)


def detected(project: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """Every item the code shows it connects to, and its own faces; with what could not be measured and why."""
    found, settings, why = _read_trees(project)
    _settings(found, settings)
    decls = declared(project)
    items = []
    for item in sorted(found.values(), key=lambda i: i["key"]):
        item["proposal"] = _proposal(item, found)
        item["declarable"] = item["proposal"] is not None
        if not item["declarable"]:
            item["note"] = "not a declarable kind yet"
        item["declared"] = _match(item, decls)
        items.append(item)
    return items + _faces(project, why), why


def compare(project: Any) -> dict[str, Any]:
    """Detected but not declared, declared but not seen, matched; dismissed ones apart; and what is not measured."""
    items, why = detected(project)
    gone = dismissed(project)
    systems = [i for i in items if not i.get("face")]
    matched = [i for i in systems if i["declared"]]
    seen = {i["declared"] for i in matched}
    return {"project": project.pid,
            "detected_not_declared": [i for i in systems if not i["declared"] and i["key"] not in gone],
            "declared_not_seen": [{"name": d["name"], "kind": d.get("kind")} for d in declared(project)
                                  if d["name"] not in seen],
            "matched": matched, "faces": [i for i in items if i.get("face")],
            "dismissed": [i | {"dismissed": gone[i["key"]]} for i in systems if i["key"] in gone],
            "not_measured_why": why, "measured": NO_FILES not in why,     # no file read: nothing is said to be fine
            "plan_open": not project.path("contract.json").exists()}


def _item(project: Any, key: str) -> dict[str, Any]:
    items, _ = detected(project)
    hit = next((i for i in items if i["key"] == key and not i.get("face")), None)
    if hit is None:
        raise KeyError(f"nothing detected as {key!r} in {project.pid}'s code")
    return hit


def declare_from(project: Any, key: str, *, person: str, persona: str, reason: str = "",
                 name: str | None = None) -> dict[str, Any]:
    """Declare a detected item's proposal: on the open plan, or as a change once the plan is compiled."""
    from kernel import change, integration_decl
    from kernel.canon import DecisionRefused
    from kernel.people import is_person

    item = _item(project, key)
    if item["proposal"] is None:
        raise ValueError(f"{item['what']} is not a declarable kind yet: say so on the plan, or dismiss it")
    decl = dict(item["proposal"]) | ({"name": name} if name else {})
    if not project.path("contract.json").exists():
        d = integration_decl.declare(project, decl, person=person, persona=persona,
                                     reason=reason or f"detected in the code ({', '.join(item['evidence'][:2])})")
        return {"key": key, "how": "declared", "declared": d, "requirement": integration_decl.requirement_id(d["name"])}
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a declaration is signed by a named person")
    text = (f"Declare the integration {decl['name']}: {decl['kind']} via {decl['via']}, {decl['access']}, "
            f"{', '.join(decl['data_classes'])} data" + (f"; credentials {', '.join(decl['credentials'])}"
                                                          if decl["credentials"] else "")
            + f". Detected in the code: {item['what']} ({', '.join(item['evidence'][:3])}).")
    card = change.submit(project, persona=persona, person=person, text=text, kind_hint="change_request")
    return {"key": key, "how": "change", "card": card["id"], "proposal": decl}


def dismiss(project: Any, key: str, *, reason: str, person: str, persona: str) -> dict[str, Any]:
    """A person says a detected item is not an integration to declare: kept and logged, remembered across reads."""
    from kernel.canon import DecisionRefused
    from kernel.people import PERSONAS, is_person
    from kernel.store import updating_json

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a dismissal is signed by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"{persona!r} is not a persona")
    if not str(reason or "").strip():
        raise ValueError("dismissing a detected integration needs a reason")
    _item(project, key)
    row = {"by": person, "persona": persona, "reason": str(reason).strip()[:300], "at": project.factory.clock.stamp()}
    with updating_json(project.path(DISMISSED), {}) as doc:
        doc.setdefault("dismissed", {})[key] = row
    project.log("integration_detected_dismissed", {"key": key, **row})
    return {"key": key, "dismissed": row}


__all__ = ["compare", "declare_from", "declared", "detected", "dismiss", "dismissed"]
