#!/usr/bin/env python3
"""Regression tests for ApplicationSet image.tag bootstrap safeguard.

Run from repo root:
  python3 scripts/test-image-tag-bootstrap.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
APSET_PLUGIN = REPO_ROOT / "appset-plugin"
AI_AGENT_CHART = REPO_ROOT / "k8s" / "charts" / "ai-agent"
NEXT_APP_CHART = REPO_ROOT / "k8s" / "charts" / "next-app"


def _bootstrap_env() -> None:
    os.environ.setdefault("GITHUB_APP_ID", "1")
    os.environ.setdefault("GITHUB_APP_INSTALLATION_ID", "1")
    os.environ.setdefault(
        "GITHUB_APP_PRIVATE_KEY",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIBogIBAAJBALRiMLAHueA="
        "-----END RSA PRIVATE KEY-----\n",
    )
    os.environ.setdefault("PLUGIN_TOKEN", "test-token")


def test_resolve_bootstrap_image_tag() -> None:
    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    cases = [
        (
            "okta-one-studio-api",
            "dev",
            "ai-agent",
            {"okta-one-studio-api-dev": "ac151a68bdea2479edf6bab46c3f957d8a426f90"},
            "ac151a68bdea2479edf6bab46c3f957d8a426f90",
            {},
        ),
        (
            "okta-one-studio-web",
            "dev",
            "next-app",
            {"okta-one-studio-web-dev": "ac151a68bdea2479edf6bab46c3f957d8a426f90"},
            "ac151a68bdea2479edf6bab46c3f957d8a426f90-dev",
            {},
        ),
        (
            "okta-one-studio-web",
            "dev",
            "next-app",
            {"okta-one-studio-web-dev": "ac151a68bdea2479edf6bab46c3f957d8a426f90-dev"},
            "ac151a68bdea2479edf6bab46c3f957d8a426f90-dev",
            {},
        ),
        (
            "okta-one-api",
            "dev",
            "ai-agent",
            {"okta-one-api": "c322b1a4e64a29a40747b3c71b87f7c4c0cf7450"},
            "c322b1a4e64a29a40747b3c71b87f7c4c0cf7450",
            {},
        ),
        (
            "okta-one-api",
            "dev",
            "ai-agent",
            {"okta-one-api-dev": "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"},
            "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
            {},
        ),
        (
            "okta-one-api",
            "dev",
            "ai-agent",
            {"okta-one-api": "sha-000000-1"},
            "",
            {},
        ),
        (
            "okta-one-studio-api",
            "uat",
            "ai-agent",
            {"okta-one-studio-api-uat": "studio-v1.0.1-rc01"},
            "studio-v1.0.1-rc01",
            {"tagPrefix": "studio-"},
        ),
        (
            "missing-app",
            "dev",
            "ai-agent",
            {},
            "",
            {},
        ),
    ]
    for argo_app, env, chart, pins, expected, product_entry in cases:
        got = main._resolve_bootstrap_image_tag(
            argo_app, env, chart, pins, product_entry
        )
        assert got == expected, f"{argo_app}/{env}/{chart}: got {got!r}, want {expected!r}"
    print(f"PASS resolve_bootstrap_image_tag ({len(cases)} cases)")


def test_bootstrap_ecr_tag_patterns() -> None:
    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    studio = {"tagPrefix": "studio-"}
    assert main._bootstrap_ecr_tag_patterns("next-app", "dev") == (main._SHA_DEV_TAG_RE,)
    assert main._bootstrap_ecr_tag_patterns("ai-agent", "dev") == (main._SHA_TAG_RE,)
    assert main._bootstrap_ecr_tag_patterns("ai-agent", "uat", studio)[0].match(
        "studio-v1.0.1-rc01"
    )
    assert main._bootstrap_ecr_tag_patterns("ai-agent", "uat", {})[0].match("v1.0.1-rc01")
    assert main._bootstrap_ecr_tag_patterns("ai-agent", "prod", studio)[0].match("studio-v1.0.2")
    assert main._bootstrap_ecr_tag_patterns("ai-agent", "prod", {})[0].match("v1.0.2")

    # DPE-567: componentTags prefixes are SERVICE-SCOPED — a scope's prefix is
    # added only for a service it names; an unknown/None service is out of scope
    # (fail closed), because these patterns also validate versions.yaml pins.
    okta_one = {"componentTags": [{"prefix": "ui-", "services": ["frontend"]}]}
    # frontend (in scope) accepts bare + ui-
    fe_uat = main._bootstrap_ecr_tag_patterns("next-app", "uat", okta_one, "frontend")
    assert any(p.match("v1.0.1-rc01") for p in fe_uat)
    assert any(p.match("ui-v1.0.1-rc01") for p in fe_uat)
    fe_prod = main._bootstrap_ecr_tag_patterns("next-app", "prod", okta_one, "frontend")
    assert any(p.match("v1.0.2") for p in fe_prod)
    assert any(p.match("ui-v1.0.2") for p in fe_prod)
    assert not any(p.match("ui-v1.0.2-rc01") for p in fe_prod)  # rc never on prod
    # api (NOT in scope) must reject the ui- prefix — only bare v*
    api_prod = main._bootstrap_ecr_tag_patterns("ai-agent", "prod", okta_one, "api")
    assert any(p.match("v1.0.2") for p in api_prod)
    assert not any(p.match("ui-v1.0.2") for p in api_prod)
    # unknown service (None, e.g. the migrations row) is out of scope — fail closed
    none_prod = main._bootstrap_ecr_tag_patterns("ai-agent", "prod", okta_one, None)
    assert any(p.match("v1.0.2") for p in none_prod)
    assert not any(p.match("ui-v1.0.2") for p in none_prod)

    print("PASS bootstrap_ecr_tag_patterns")


def test_image_updater_allow_tags() -> None:
    """`imageAllowTags` must reproduce the hand-written CR rows it replaced.

    Expected values are PINNED to what was live in argocd-{dev,uat,prod} before
    the ImageUpdater CRs were collapsed onto `useAnnotations: true`, read from:

      kubectl --context k-int-tooling get imageupdater -n argocd-<env> -o json

    Do not "fix" a failure here by editing the expected string — a diff means the
    generated annotation would change what Image Updater accepts on a live
    Application, which is exactly the class of silent drift this replaced.
    """
    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    import yaml as _yaml  # noqa: WPS433

    with open(REPO_ROOT / "products.yaml") as handle:
        registry = {p["slug"]: p for p in _yaml.safe_load(handle)["products"]}
    okta_one = registry["okta-one"]
    studio = registry["okta-one-studio"]

    sha = r"regexp:^[0-9a-f]{40}(-dev)?$"
    # (argoApp, product, ci.yaml service name, is type:job, env) -> live allowTags.
    # The queue tier passes its PARENT service name: both tiers run one image, so
    # they must accept an identical tag set (DPE-629).
    cases = [
        ("okta-one-api", okta_one, "api", False, "dev", sha),
        ("okta-one-frontend", okta_one, "frontend", False, "dev", sha),
        ("okta-one-agent", okta_one, "agent", False, "dev", sha),
        ("okta-one-agent-queue", okta_one, "agent", False, "dev", sha),
        ("okta-one-db-migrations", okta_one, None, True, "dev", sha),
        ("okta-one-studio-api", studio, "api", False, "dev", sha),
        ("okta-one-studio-web", studio, "web", False, "dev", sha),
        ("okta-one-api", okta_one, "api", False, "uat",
         r"regexp:^(api-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"),
        ("okta-one-frontend", okta_one, "frontend", False, "uat",
         r"regexp:^(ui-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"),
        ("okta-one-agent", okta_one, "agent", False, "uat",
         r"regexp:^(agent-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"),
        ("okta-one-agent-queue", okta_one, "agent", False, "uat",
         r"regexp:^(agent-)?v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"),
        ("okta-one-studio-api", studio, "api", False, "uat",
         r"regexp:^studio-v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"),
        ("okta-one-studio-web", studio, "web", False, "uat",
         r"regexp:^studio-v[0-9]+\.[0-9]+\.[0-9]+-rc[0-9]+$"),
        ("okta-one-api", okta_one, "api", False, "prod",
         r"regexp:^(api-)?v[0-9]+\.[0-9]+\.[0-9]+$"),
        ("okta-one-frontend", okta_one, "frontend", False, "prod",
         r"regexp:^(ui-)?v[0-9]+\.[0-9]+\.[0-9]+$"),
        ("okta-one-agent", okta_one, "agent", False, "prod",
         r"regexp:^(agent-)?v[0-9]+\.[0-9]+\.[0-9]+$"),
        ("okta-one-agent-queue", okta_one, "agent", False, "prod",
         r"regexp:^(agent-)?v[0-9]+\.[0-9]+\.[0-9]+$"),
        ("okta-one-studio-api", studio, "api", False, "prod",
         r"regexp:^studio-v[0-9]+\.[0-9]+\.[0-9]+$"),
        ("okta-one-studio-web", studio, "web", False, "prod",
         r"regexp:^studio-v[0-9]+\.[0-9]+\.[0-9]+$"),
    ]
    for argo_app, product, service, is_job, env, expected in cases:
        got = main._image_updater_allow_tags(
            env, product, service, all_component_scopes=is_job
        )
        assert got == expected, (
            f"{argo_app} [{env}]: allow-tags drifted from the live CR value\n"
            f"  live: {expected}\n  got : {got}"
        )

    # Migrations (type: job) take the UNION of every componentTags prefix, because
    # DPE-654 exempted jobs from the deploy pipeline's services-scope filter — a
    # migration is built and tagged on every scoped release as well as bare v*.
    # Asserted behaviorally: the exact alternation order follows products.yaml.
    import re as _re  # noqa: WPS433

    for env, suffix in (("uat", "-rc01"), ("prod", "")):
        pattern = main._image_updater_allow_tags(
            env, okta_one, None, all_component_scopes=True
        ).removeprefix("regexp:")
        for prefix in ("", "api-", "agent-", "ui-"):
            tag = f"{prefix}v1.2.3{suffix}"
            assert _re.match(pattern, tag), f"migrations [{env}] must accept {tag}"
        # Another product's prefix must NOT match: okta-one-studio has no
        # type:job service, so studio-v* never lands on okta-one/migrations.
        assert not _re.match(pattern, f"studio-v1.2.3{suffix}"), (
            f"migrations [{env}] must reject studio-v* (different product)"
        )
        # Wrong env's tag shape must not match either.
        wrong = "v1.2.3" if env == "uat" else "v1.2.3-rc01"
        assert not _re.match(pattern, wrong), (
            f"migrations [{env}] must reject {wrong} (wrong env tag shape)"
        )

    # A metacharacter in a prefix would silently widen matching — the Helm render
    # guards this too (_helpers.tpl::componentScopeId); fail closed here as well.
    try:
        main._image_updater_allow_tags(
            "prod", {"componentTags": [{"prefix": "ui.*-", "services": ["frontend"]}]},
            "frontend",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("a regex metacharacter in a tag prefix must raise")

    print(f"PASS image_updater_allow_tags ({len(cases)} rows pinned to live CRs)")


def test_appset_annotations_render() -> None:
    """Every `{{ .imageAllowTags }}` reference must have a plugin row that sets it.

    `goTemplateOptions: missingkey=error` means a key referenced by an AppSet
    template but absent from a plugin row fails Application generation outright —
    so a services row gaining the key while the migrations row does not (or vice
    versa) breaks that env silently until the AppSet next reconciles.
    """
    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    overlays = REPO_ROOT / "k8s" / "overlays" / "tooling"
    referenced = []
    for env in ("dev", "uat", "prod"):
        for appset in ("services-appset.yaml", "migrations-appset.yaml"):
            path = overlays / f"manages-{env}" / appset
            body = path.read_text()
            if ".imageAllowTags" in body:
                referenced.append(f"{env}/{appset}")
                # The alias must be templated, not a literal, or two products'
                # rows would collide on one annotation key.
                assert "{{ .argoApp }}.allow-tags" in body, (
                    f"{path}: allow-tags annotation must be keyed on .argoApp"
                )
                assert "{{ .argoApp }}.helm.image-tag" in body, (
                    f"{path}: helm.image-tag annotation must be keyed on .argoApp"
                )
                assert "image-list: '{{ .argoApp }}=" in body, (
                    f"{path}: image-list alias must be .argoApp"
                )
    assert len(referenced) == 6, (
        f"expected all 6 products-driven AppSets to consume .imageAllowTags, "
        f"got {len(referenced)}: {referenced}"
    )

    # The default MUST be a backtick raw string when it contains a backslash.
    # Go template string literals follow Go escape rules, so `default "...\....$"`
    # fails to PARSE ("invalid syntax") and takes down Application generation for
    # the whole AppSet — not just the one row. Backticks take the regex verbatim.
    for env in ("dev", "uat", "prod"):
        for appset in ("services-appset.yaml", "migrations-appset.yaml"):
            path = overlays / f"manages-{env}" / appset
            for line in path.read_text().splitlines():
                if 'default "' not in line or "imageAllowTags" not in line:
                    continue
                quoted = line.split('default "', 1)[1].rsplit('"', 1)[0]
                assert "\\" not in quoted, (
                    f"{path}: `default \"{quoted}\"` contains a backslash — Go "
                    "template string literals reject \\. as an invalid escape and "
                    "the AppSet fails to parse. Use a backtick raw string."
                )

    # And the plugin must actually emit the key on a service row.
    row = main._build_service_params_for_env(
        {"name": "api", "type": "service", "port": 8080},
        env="prod",
        product_entry={"slug": "p", "componentTags": [
            {"prefix": "api-", "services": ["api"]},
        ]},
        manifest={},
        versions_pins={},
    )
    assert "imageAllowTags" in row, "service rows must carry imageAllowTags"
    assert row["imageAllowTags"] == r"regexp:^(api-)?v[0-9]+\.[0-9]+\.[0-9]+$", row[
        "imageAllowTags"
    ]

    print("PASS appset annotations reference imageAllowTags (6 AppSets)")


def test_image_updater_crs_are_annotation_driven() -> None:
    """The collapsed CRs must select by label and carry no per-service rows.

    Guards the two failure modes of `useAnnotations: true`:
      - `namePattern: "*"` with no labelSelectors makes the controller consider
        EVERY Application in the namespace (upstream performance warning).
      - An Application matched by two CRs is processed twice with different
        settings, so udp-rag must stay outside the products selector.
    """
    import yaml as _yaml  # noqa: WPS433

    # Phased rollout, now complete: dev was flipped first (#157) and verified
    # against the live controller (`products-dev apps=7 considered=7 errors=0`,
    # zero image.tag drift across all 21 okta-one/studio rows) before uat and
    # prod were promoted. The annotations themselves landed inert in #157 —
    # upstream reads them only when useAnnotations is true
    # (pkg/argocd/argocd.go:296, a strict if/else) — so promoting an env is
    # purely the CR flip in this file.
    #
    # Promoting an env = collapsing its okta-one* CRs into products-<env> and
    # adding it here. Keep this set honest: it is what distinguishes
    # "not promoted yet" from "promoted and broken". An env whose static rows
    # vanish without being added here fails below rather than silently losing
    # image updates.
    FLIPPED = {"dev", "uat", "prod"}
    overlays = REPO_ROOT / "k8s" / "overlays" / "tooling"
    for env in ("dev", "uat", "prod"):
        path = overlays / f"manages-{env}" / "image-updater-cr.yaml"
        with open(path) as handle:
            docs = [d for d in _yaml.safe_load_all(handle) if d]
        names = {d["metadata"]["name"] for d in docs}

        if env not in FLIPPED:
            # Not yet promoted: static rows must still be present and intact, or
            # this env has no image updating at all.
            assert f"products-{env}" not in names, (
                f"{path}: products-{env} CR present but {env} is not in FLIPPED — "
                "either promote it in the test or revert the CR"
            )
            assert any(n.startswith("okta-one") for n in names), (
                f"{path}: okta-one static CR rows are gone but {env} has not been "
                f"promoted to useAnnotations — image updates would stop. Found "
                f"{sorted(names)}"
            )
            assert f"udp-rag-{env}" in names, f"{path}: udp-rag-{env} CR went missing"
            continue

        assert f"products-{env}" in names, f"{path}: missing products-{env} CR"
        assert not any(n.startswith("okta-one") for n in names), (
            f"{path}: per-product okta-one CRs should be collapsed into "
            f"products-{env}, found {sorted(names)}"
        )

        # A promoted env's products CR must ACTUALLY be annotation-driven. Without
        # this, the CR could regress to explicit images[] rows (or drop
        # useAnnotations) while the env stays in FLIPPED, and every check below
        # would be skipped — the env would silently be back to hand-maintained
        # allowTags, which is the state this change exists to remove.
        products_cr = next(d for d in docs if d["metadata"]["name"] == f"products-{env}")
        products_refs = products_cr["spec"]["applicationRefs"]
        assert products_refs, f"products-{env}: no applicationRefs"
        for ref in products_refs:
            assert ref.get("useAnnotations") is True, (
                f"products-{env}: {env} is in FLIPPED but this ref does not set "
                "useAnnotations: true — image config would be read from the CR, "
                f"not the Applications' annotations. ref={ref}"
            )

        for doc in docs:
            name = doc["metadata"]["name"]
            assert doc["metadata"]["namespace"] == f"argocd-{env}", name
            for ref in doc["spec"]["applicationRefs"]:
                if not ref.get("useAnnotations"):
                    # Static rows (udp-rag) must still carry explicit images.
                    assert ref.get("images"), f"{name}: {ref} has neither"
                    continue
                assert ref.get("labelSelectors"), (
                    f"{name}: useAnnotations with no labelSelectors would process "
                    "every Application in the namespace"
                )
                assert not ref.get("images"), (
                    f"{name}: images[] is ignored when useAnnotations is true — "
                    "remove it so the CR does not look authoritative"
                )
                # Must select on the label the generic AppSets set, NOT a list of
                # product slugs — enumerating slugs makes onboarding a product a
                # platform-repo edit again.
                selectors = ref["labelSelectors"]
                match_labels = selectors.get("matchLabels") or {}
                assert match_labels.get("image-updater") == "annotations", (
                    f"{name}: expected matchLabels image-updater=annotations (the "
                    "label both generic AppSets set on every generated "
                    f"Application), got {selectors}"
                )
                slug_exprs = [
                    e for e in (selectors.get("matchExpressions") or [])
                    if e.get("key") == "product"
                ]
                assert not slug_exprs, (
                    f"{name}: selecting on a `product` slug allowlist reintroduces "
                    "a per-product platform edit — select the image-updater label "
                    f"instead. Found {slug_exprs}"
                )

        # udp-rag keeps its static CR in every env.
        assert f"udp-rag-{env}" in names, f"{path}: udp-rag-{env} CR went missing"

    # Every Application the generic AppSets generate must carry the label the
    # products CR selects on — AND the annotations that label promises. The two
    # must travel together: an Application carrying the label but no `image-list`
    # is SELECTED by the CR, then skipped with only a warning
    # (`Could not create image list, skipping` — pkg/argocd/argocd.go:301), so its
    # image silently stops updating. Parse the YAML rather than substring-matching
    # the file, so a mention in a comment cannot satisfy this.
    for env in ("dev", "uat", "prod"):
        for appset in ("services-appset.yaml", "migrations-appset.yaml"):
            path = overlays / f"manages-{env}" / appset
            with open(path) as handle:
                meta = _yaml.safe_load(handle)["spec"]["template"]["metadata"]
            labels = meta.get("labels") or {}
            annotations = meta.get("annotations") or {}
            has_label = labels.get("image-updater") == "annotations"
            iu_keys = {
                k.split("/", 1)[1]
                for k in annotations
                if k.startswith("argocd-image-updater.argoproj.io/")
            }
            has_list = "image-list" in iu_keys
            # Bidirectional: label without image-list is the silent-skip trap;
            # image-list without the label means the CR never selects it at all.
            assert has_label == has_list, (
                f"{path}: label/annotation mismatch — "
                f"image-updater label={has_label}, image-list annotation={has_list}. "
                "They must be set together on template.metadata."
            )
            assert has_label, (
                f"{path}: generated Applications must carry the "
                "`image-updater: annotations` label that products-<env> selects on"
            )
            # The per-alias settings the label implies are all present.
            for suffix in ("allow-tags", "update-strategy", "helm.image-name",
                           "helm.image-tag"):
                assert any(k.endswith(suffix) for k in iu_keys), (
                    f"{path}: missing .{suffix} annotation — an Application "
                    "selected by the products CR needs the full set or Image "
                    "Updater falls back to defaults for what is absent"
                )

    unflipped = sorted({"dev", "uat", "prod"} - FLIPPED)
    print(
        f"PASS image-updater CRs: {sorted(FLIPPED)} annotation-driven, "
        f"{unflipped} still static images[], udp-rag static in all 3"
    )


def test_resolve_workload_account_id() -> None:
    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    product = {"nonprodAccountId": "111", "prodAccountId": "222"}
    assert main._resolve_workload_account_id("dev", product) == "111"
    assert main._resolve_workload_account_id("uat", product) == "111"
    assert main._resolve_workload_account_id("prod", product) == "222"
    assert main._resolve_workload_account_id("dev", {}) == main.WORKLOAD_NONPROD_ACCOUNT_ID
    print("PASS resolve_workload_account_id")


def test_invalid_versions_pin_falls_through_to_ecr() -> None:
    import asyncio
    from unittest.mock import AsyncMock, patch

    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    rows = [
        {
            "product": "okta-one",
            "argoApp": "okta-one-api",
            "ecr": "okta-one/api",
            "helmChart": "ai-agent",
        }
    ]
    registry = {"okta-one": {"nonprodAccountId": "814562774165"}}
    pins = {"okta-one-api": "sha-000000-1"}

    async def _run() -> None:
        with patch.object(
            main,
            "_fetch_ecr_bootstrap_tag",
            new=AsyncMock(return_value="c322b1a4e64a29a40747b3c71b87f7c4c0cf7450"),
        ) as ecr_mock:
            await main._fill_bootstrap_image_tags(rows, pins, registry, "dev")
        ecr_mock.assert_awaited_once()

    asyncio.run(_run())
    assert rows[0]["bootstrapImageTag"] == "c322b1a4e64a29a40747b3c71b87f7c4c0cf7450"
    print("PASS invalid versions.yaml pin falls through to ECR")


def test_fill_bootstrap_image_tags_ecr_fallback() -> None:
    import asyncio
    from unittest.mock import AsyncMock, patch

    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    rows = [
        {
            "product": "okta-one-studio",
            "argoApp": "okta-one-studio-api",
            "ecr": "okta-one-studio/api",
            "helmChart": "ai-agent",
        }
    ]
    registry = {
        "okta-one-studio": {
            "nonprodAccountId": "814562774165",
            "prodAccountId": "334360387253",
        }
    }

    async def _run() -> None:
        with patch.object(
            main,
            "_fetch_ecr_bootstrap_tag",
            new=AsyncMock(return_value="ac151a68bdea2479edf6bab46c3f957d8a426f90"),
        ):
            await main._fill_bootstrap_image_tags(rows, {}, registry, "dev")

    asyncio.run(_run())
    assert rows[0]["bootstrapImageTag"] == "ac151a68bdea2479edf6bab46c3f957d8a426f90"
    print("PASS fill_bootstrap_image_tags ECR fallback")


def test_fill_bootstrap_image_tags_versions_override_wins() -> None:
    import asyncio
    from unittest.mock import AsyncMock, patch

    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    rows = [
        {
            "product": "okta-one-studio",
            "argoApp": "okta-one-studio-api",
            "ecr": "okta-one-studio/api",
            "helmChart": "ai-agent",
        }
    ]
    registry = {"okta-one-studio": {"nonprodAccountId": "814562774165"}}
    pins = {"okta-one-studio-api-dev": "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"}

    async def _run() -> None:
        ecr_mock = AsyncMock(return_value="ac151a68bdea2479edf6bab46c3f957d8a426f90")
        with patch.object(main, "_fetch_ecr_bootstrap_tag", new=ecr_mock):
            await main._fill_bootstrap_image_tags(rows, pins, registry, "dev")

    asyncio.run(_run())
    assert rows[0]["bootstrapImageTag"] == "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"
    print("PASS fill_bootstrap_image_tags versions.yaml override wins")


def test_build_service_params_for_env_includes_bootstrap() -> None:
    import asyncio
    from unittest.mock import AsyncMock, patch

    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    product = {
        "slug": "okta-one-studio",
        "repo": "atko-bt/okta-one",
        "namespace": "okta-one-studio",
        "publicSubdomain": ["studio"],
        "nonprodAccountId": "814562774165",
    }
    svc = {
        "name": "api",
        "type": "service",
        "port": 8000,
        "helmChart": "ai-agent",
        "ingress": True,
    }
    pins = {"okta-one-studio-api-dev": "ac151a68bdea2479edf6bab46c3f957d8a426f90"}
    row = main._build_service_params_for_env(
        svc, env="dev", product_entry=product, manifest={}, versions_pins=pins
    )
    assert row["argoApp"] == "okta-one-studio-api"
    assert "bootstrapImageTag" not in row

    async def _run() -> None:
        with patch.object(main, "_fetch_ecr_bootstrap_tag", new=AsyncMock(return_value="")):
            await main._fill_bootstrap_image_tags([row], pins, {"okta-one-studio": product}, "dev")

    asyncio.run(_run())
    assert row["bootstrapImageTag"] == "ac151a68bdea2479edf6bab46c3f957d8a426f90"
    print("PASS _build_service_params_for_env + fill emits bootstrapImageTag")


def _helm_template(chart: Path, values: str, expect_ok: bool) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
        fh.write(values)
        fh.flush()
        values_file = fh.name
    try:
        proc = subprocess.run(
            [
                "helm",
                "template",
                "test-release",
                str(chart),
                "-f",
                values_file,
                "--namespace",
                "okta-one-studio",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        os.unlink(values_file)

    if expect_ok:
        assert proc.returncode == 0, proc.stderr or proc.stdout
        assert "kind: Rollout" in proc.stdout or "kind: Deployment" in proc.stdout
    else:
        assert proc.returncode != 0, "expected helm template failure"
        assert "image.tag must be set" in (proc.stderr + proc.stdout)


def test_helm_charts_with_bootstrap_tag() -> None:
    values_with_tag = """
name: okta-one-studio-api
namespace: okta-one-studio
product: okta-one-studio
image:
  repository: 814562774165.dkr.ecr.us-west-2.amazonaws.com/okta-one-studio/api
  tag: ac151a68bdea2479edf6bab46c3f957d8a426f90
service:
  port: 8000
ingress:
  enabled: false
createNamespace: false
secretKey: ai-platform-internal/dev/okta-one-studio/api
networkPolicy:
  enabled: true
"""
    values_without_tag = values_with_tag.replace(
        "  tag: ac151a68bdea2479edf6bab46c3f957d8a426f90\n", ""
    )
    _helm_template(AI_AGENT_CHART, values_with_tag, True)
    _helm_template(AI_AGENT_CHART, values_without_tag, False)

    web_values = """
name: okta-one-studio-web
namespace: okta-one-studio
product: okta-one-studio
image:
  repository: 814562774165.dkr.ecr.us-west-2.amazonaws.com/okta-one-studio/web
  tag: ac151a68bdea2479edf6bab46c3f957d8a426f90-dev
service:
  port: 3000
ingress:
  enabled: true
  host: studio.one.dev.atko.ai
createNamespace: false
secretKey: ai-platform-internal/dev/okta-one-studio/web
networkPolicy:
  enabled: true
"""
    _helm_template(NEXT_APP_CHART, web_values, True)
    print("PASS helm template with/without image.tag (ai-agent + next-app)")


def test_appset_yaml_structure() -> None:
    import yaml

    paths = [
        REPO_ROOT / "k8s/overlays/tooling/manages-dev/services-appset.yaml",
        REPO_ROOT / "k8s/overlays/tooling/manages-uat/services-appset.yaml",
        REPO_ROOT / "k8s/overlays/tooling/manages-prod/services-appset.yaml",
    ]
    for path in paths:
        doc = yaml.safe_load(path.read_text())
        assert doc["kind"] == "ApplicationSet"
        ignore = doc["spec"].get("ignoreApplicationDifferences", [])
        assert any(
            "/spec/source/helm/parameters" in item.get("jsonPointers", [])
            for item in ignore
        ), f"{path.name} must ignore helm/parameters drift"
        template = doc["spec"]["template"]["spec"]["source"]["helm"]
        params = template.get("parameters", [])
        names = {p["name"] for p in params}
        assert names == {"image.repository", "image.tag"}, path.name
        tag_param = next(p for p in params if p["name"] == "image.tag")
        assert tag_param["value"] == "{{ .bootstrapImageTag }}"
        assert "{{ .bootstrapImageTag }}" in path.read_text()
    print(f"PASS ApplicationSet YAML structure ({len(paths)} envs)")


def test_versions_fetch_integration() -> None:
    import asyncio
    from unittest.mock import AsyncMock, patch

    _bootstrap_env()
    sys.path.insert(0, str(APSET_PLUGIN))
    import main  # noqa: WPS433

    content = (REPO_ROOT / "versions.yaml").read_text()

    async def _run() -> None:
        with patch.object(main, "_get_installation_token", new=AsyncMock(return_value="fake")), patch.object(
            main, "_fetch_repo_file", new=AsyncMock(return_value=content)
        ), patch.object(
            main,
            "_fetch_ecr_bootstrap_tag",
            new=AsyncMock(return_value="ac151a68bdea2479edf6bab46c3f957d8a426f90-dev"),
        ):
            main._versions_cache["pins"] = None
            main._versions_cache["expires_at"] = 0
            pins = await main._fetch_versions_pins()
            row = main._build_service_params_for_env(
                {
                    "name": "web",
                    "type": "service",
                    "port": 3000,
                    "helmChart": "next-app",
                    "ingress": True,
                },
                env="dev",
                product_entry={
                    "slug": "okta-one-studio",
                    "namespace": "okta-one-studio",
                    "publicSubdomain": ["studio"],
                    "repo": "atko-bt/okta-one",
                },
                manifest={},
                versions_pins=pins,
            )
            await main._fill_bootstrap_image_tags(
                [row],
                pins,
                {
                    "okta-one-studio": {
                        "slug": "okta-one-studio",
                        "nonprodAccountId": "814562774165",
                    }
                },
                "dev",
            )
            assert row["bootstrapImageTag"].endswith("-dev")

    asyncio.run(_run())
    print("PASS versions.yaml fetch + next-app row integration")


def test_live_studio_apps_still_synced() -> None:
    """Read-only cluster check — skip if kubectl unavailable."""
    proc = subprocess.run(
        [
            "kubectl",
            "--context",
            "k-int-tooling",
            "-n",
            "argocd-dev",
            "get",
            "application",
            "okta-one-studio-api",
            "okta-one-studio-web",
            "-o",
            "jsonpath={range .items[*]}{.metadata.name}:{.status.sync.status}:{.status.health.status}:{.spec.source.helm.parameters[1].value}{\"\\n\"}{end}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(f"SKIP live cluster check ({proc.stderr.strip()})")
        return
    lines = [ln for ln in proc.stdout.strip().splitlines() if ln]
    assert len(lines) == 2, proc.stdout
    for line in lines:
        name, sync, health, tag = line.split(":", 3)
        assert sync == "Synced", f"{name} sync={sync}"
        assert health == "Healthy", f"{name} health={health}"
        assert tag, f"{name} missing image.tag parameter"
    print("PASS live okta-one-studio dev apps Synced/Healthy with image.tag")


def main() -> int:
    tests = [
        test_resolve_bootstrap_image_tag,
        test_bootstrap_ecr_tag_patterns,
        test_image_updater_allow_tags,
        test_appset_annotations_render,
        test_image_updater_crs_are_annotation_driven,
        test_resolve_workload_account_id,
        test_invalid_versions_pin_falls_through_to_ecr,
        test_fill_bootstrap_image_tags_ecr_fallback,
        test_fill_bootstrap_image_tags_versions_override_wins,
        test_build_service_params_for_env_includes_bootstrap,
        test_versions_fetch_integration,
        test_helm_charts_with_bootstrap_tag,
        test_appset_yaml_structure,
        test_live_studio_apps_still_synced,
    ]
    failed = 0
    for test in tests:
        try:
            test()
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {test.__name__}: {exc}", file=sys.stderr)
    print(f"\n{'ALL TESTS PASSED' if not failed else f'{failed} TEST(S) FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
