# The live acid test's harness

The files here are what [tools/live_acid.py](../../tools/live_acid.py) runs the live acid test with
([docs/acceptance.md](../acceptance.md), "The live acid test"): L0 (before the first run), L7 (the identity test with
Keycloak and oauth2-proxy) and L8 (PostgreSQL).

- `images.json`: the three images, each pulled **by digest only**. The digests are empty in the repository: the
  person who runs the test fills each one (`docker buildx imagetools inspect <image>:<tag>`) and records it on the
  run sheet. `up` refuses an image without one.
- `keycloak-realm.json`: the realm `rihmasto-test`: groups `owners`, `it` and `developers`; users `test-owner`,
  `test-it`, `test-dev` and `test-outsider`; the confidential client `rihmasto-cockpit` with the audience mapper and
  the `groups` scope. It holds **no password and no secret**: `realm` sets them from environment variables inside
  the container.

## The order

```sh
python tools/live_acid.py plan                         # L0: what is ready and what is missing
export KC_BOOTSTRAP_ADMIN_PASSWORD=... OAUTH2_PROXY_CLIENT_SECRET=... OAUTH2_PROXY_COOKIE_SECRET=...
export RIHMA_LIVE_PASSWORD_TEST_OWNER=... RIHMA_LIVE_PASSWORD_TEST_IT=... RIHMA_LIVE_PASSWORD_TEST_DEV=...
export RIHMA_LIVE_PASSWORD_TEST_OUTSIDER=... POSTGRES_PASSWORD=...
python tools/live_acid.py up idp --certs ./certs --run # Keycloak (TLS on 127.0.0.1:8443) and oauth2-proxy (127.0.0.1:4180)
python tools/live_acid.py realm --run                  # the realm, the passwords and the client secret
python tools/live_acid.py idp-setup --home <a throwaway home> --subjects subjects.json --pid <the G1 project>
python tools/live_acid.py sheet --out <a folder outside the repository>
RIHMA_LIVE_IDP=1 RIHMA_LIVE_ISSUER=https://127.0.0.1:8443/realms/rihmasto-test \
  RIHMA_LIVE_PROXY=http://127.0.0.1:4180 RIHMA_LIVE_COCKPIT=http://127.0.0.1:8787 \
  python -m unittest tests.test_live_idp -v            # L7's checks
python tools/live_acid.py up postgres --run            # L8: tests.test_connectors_live with RIHMA_LIVE_POSTGRES=1
python tools/live_acid.py down --run
```

Every container publishes on 127.0.0.1 only. `subjects.json` maps each test user to its Keycloak user id
(`{"test-owner": "<id>", ...}`, from the realm's Users page): the access file binds them by `issuer#id`. The
throwaway home's `projects/_factory/access/` gets `access.json` (owners business owner everywhere, test-it IT
everywhere, test-dev developer on the G1 project) and `jwks.json`, fetched from the realm's own certs endpoint;
`idp-setup` refuses the live home and any issuer or origin that is not loopback. The browser part of L7 (the header
says "enforced: signed in as", dark and light, 1440 and 390 px) is `tests/test_ui_live_idp.py`, gated the same way.
