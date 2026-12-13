from pathlib import Path

import pytest

from diligence.reporting.memo import DiligenceMemo, render_markdown, export_docx


def memo_payload():
    return DiligenceMemo(
        case_id="case-storage",
        case_version="m7-v1",
        status="draft",
        executive_summary="Synthetic storage migration review.",
        requirements=("6000 IOPS", "250 MiB/s"),
        findings=("Additional gp3 IOPS: 3000 [ev-gp3-synthetic]",),
        assumptions=("Synthetic pricing fixture only",),
        limitations=("No live vendor evidence",),
        alternatives=("Cost optimized", "Performance maximized", "Balanced resilience"),
        open_issues=("approved evidence snapshot",),
        reviewer_disposition="pending",
    )


def test_markdown_export_preserves_evidence_ids_and_draft_label():
    markdown = render_markdown(memo_payload())
    assert "ev-gp3-synthetic" in markdown
    assert "DRAFT" in markdown
    assert "APPROVED" not in markdown


def test_docx_export_creates_real_file(tmp_path):
    output = tmp_path / "memo.docx"
    export_docx(memo_payload(), output)
    assert Path(output).is_file()
    assert Path(output).stat().st_size > 0


def test_unverified_material_claim_blocks_release():
    from diligence.reporting.release_gate import validate_release

    memo = memo_payload()
    result = validate_release(memo, verified_material_claim_ids=("other-claim",))
    assert result.status == "blocked"


def test_human_approval_is_scoped_to_case_version():
    from diligence.reporting.release_gate import validate_human_approval

    assert validate_human_approval(
        case_id="case-storage",
        case_version="m7-v1",
        approved_case_id="case-storage",
        approved_case_version="m7-v1",
    ) is True

    with pytest.raises(PermissionError):
        validate_human_approval(
            case_id="case-storage",
            case_version="m7-v2",
            approved_case_id="case-storage",
            approved_case_version="m7-v1",
        )
