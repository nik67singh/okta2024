from pathlib import Path

import yaml

WF = Path(__file__).resolve().parent.parent / ".github/workflows/locust-deploy.yml"


def _load():
    d = yaml.safe_load(WF.read_text())
    # PyYAML parses the bare key `on` as boolean True.
    return d, d.get("on", d.get(True))


def test_locust_base_dir_required_input():
    _, on = _load()
    inp = on["workflow_dispatch"]["inputs"]["locust_base_dir"]
    assert inp["required"] is True
    assert "default" not in inp


def test_forwarded_and_existing_inputs_kept():
    d, on = _load()
    w = d["jobs"]["deploy"]["with"]
    assert w["i_LOCUST_BASE_DIR"] == "${{ inputs.locust_base_dir }}"
    assert "package_version" in w and "image_tag" in w
    assert "package_version" in on["workflow_dispatch"]["inputs"]
    assert set(on) == {"workflow_dispatch"}
