from __future__ import annotations

import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.config import PROJECT_ROOT_ENV
from chicagohealthmap.governance.s4_dictionary import build_s4_dictionary_packet


ROOT = Path(__file__).parents[2]


def _copy_s4_fixture(tmp_path: Path) -> Path:
    root = tmp_path / "fixture"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'fixture'\n", encoding="utf-8")
    for relative in [
        "config/first_party_schemas.yml",
        "sources/literature/web/snapshots/2026-07-14/chicagohealthmap_data_glossary.json",
    ]:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return root


def test_s4_dictionary_packet_treats_website_glossary_as_authoritative() -> None:
    packet = build_s4_dictionary_packet(ROOT)

    assert packet.status == "website_dictionary_authoritative"
    assert packet.authority["url"] == "https://chicagohealthmap.com/data-glossary"
    assert packet.authority["decision"] == "accepted_for_s4_methods_dictionary"
    assert set(packet.concepts) == {
        "capture_rate",
        "capture_rate_metric",
        "geography",
        "small_cell_suppression",
        "standardized_mean_difference",
    }
    assert packet.candidate_mappings["geography"]["candidate_tables"]
    assert (
        "fact_tract_condition_stats.text"
        in packet.candidate_mappings["geography"]["candidate_tables"]
    )
    assert packet.analysis_authorized is False


def test_s4_dictionary_packet_cli_writes_json(tmp_path: Path, monkeypatch) -> None:
    root = _copy_s4_fixture(tmp_path)
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(root))
    output = root / "docs/analysis/s4_methods_mapping.json"

    result = CliRunner().invoke(
        app, ["governance", "s4-dictionary", "build", "--output", str(output)]
    )

    assert result.exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "website_dictionary_authoritative"
    assert payload["candidate_mappings"]["small_cell_suppression"]["dictionary_support"] == "direct"
    assert json.loads(result.stdout)["output_path"].endswith(
        "docs/analysis/s4_methods_mapping.json"
    )
