"""tools/run_sql.ps1 -Only: '-File' passes "026,027" as one string, '-Command' turns 026 into 26 (fixed in 9.5).
Dry run on the test database only: nothing is executed."""
import re
import subprocess

import pytest

from src.common.config import ROOT


def _dry_run(*args: str) -> str:
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *args]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120).stdout


@pytest.mark.parametrize("call", [
    ["-File", r"tools\run_sql.ps1", "-Only", "026,027", "-DryRun", "-Database", "CreditRiskDW_test"],
    ["-Command", r"& .\tools\run_sql.ps1 -Only 026,027 -DryRun -Database CreditRiskDW_test"],
    ["-File", r"tools\run_sql.ps1", "-Only", "26,27", "-DryRun", "-Database", "CreditRiskDW_test"],
])
def test_only_accepts_lists_and_numbers(call):
    out = _dry_run(*call)
    listed = sorted(set(re.findall(r"\d{3}_\w+\.sql", out)))
    assert listed == ["026_history_previous_application.sql", "027_customer_prev_features.sql"], out
