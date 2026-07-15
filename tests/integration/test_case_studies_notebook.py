from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path


def test_case_studies_notebook_writes_auditable_outputs() -> None:
    project_root = Path(__file__).parents[2]
    output_dir = Path("outputs") / "notebooks" / f"pytest-{uuid.uuid4().hex}"

    completed = subprocess.run(
        [
            "uv",
            "run",
            str(project_root / "notebooks" / "02_chicago_case_studies.py"),
            "--output-dir",
            output_dir.as_posix(),
        ],
        cwd=project_root,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )

    expected = {
        "primary_community_model_frame.csv",
        "community_ols_summary.csv",
        "tract_concordance_frame.csv",
        "community_life_expectancy_scatter.png",
        "tract_hypertension_concordance.png",
        "table_1_dataset_shape.html",
        "table_2_primary_model_frame.html",
        "table_3_community_ols.html",
        "table_4_tract_concordance.html",
    }
    try:
        assert completed.returncode == 0, completed.stderr
        for name in expected:
            path = project_root / output_dir / name
            assert path.is_file(), name
            assert path.stat().st_size > 0, name
    finally:
        for path in (project_root / output_dir).glob("*"):
            path.unlink()
        (project_root / output_dir).rmdir()
