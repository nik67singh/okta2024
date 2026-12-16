import eval_routes


def test_ls_url_self_hosted_with_api_v1_suffix(monkeypatch):
    monkeypatch.setattr(
        eval_routes, "LANGSMITH_ENDPOINT", "https://langsmith.dev.atko.ai/api/v1"
    )
    assert (
        eval_routes._ls_url("/datasets")
        == "https://langsmith.dev.atko.ai/api/v1/datasets"
    )


def test_ls_url_self_hosted_api_base(monkeypatch):
    monkeypatch.setattr(
        eval_routes, "LANGSMITH_ENDPOINT", "https://langsmith.dev.atko.ai/api"
    )
    assert (
        eval_routes._ls_url("/datasets")
        == "https://langsmith.dev.atko.ai/api/v1/datasets"
    )


def test_ls_url_saas_default(monkeypatch):
    monkeypatch.setattr(
        eval_routes, "LANGSMITH_ENDPOINT", "https://api.smith.langchain.com"
    )
    assert (
        eval_routes._ls_url("/datasets")
        == "https://api.smith.langchain.com/v1/datasets"
    )
