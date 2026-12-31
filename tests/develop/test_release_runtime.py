"""Check that publication depends on the inspected build and the release checks."""

from pathlib import Path

import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[2]
    / ".github/workflows/pypi-publish-and-github-release-on-tag.yml"
)


def test_publish_waits_for_pr_proof_build_inspection_and_install():
    # Arrange
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    # Act
    publish = workflow["jobs"]["publish"]
    # Assert
    assert (publish["environment"]["name"], set(publish["needs"])) == (
        "pypi",
        {"prove", "build", "inspect", "install"},
    )


def test_build_waits_for_release_pr_checks():
    # Arrange
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    # Act
    proof = workflow["jobs"]["prove"]
    build = workflow["jobs"]["build"]
    # Assert
    assert (proof["runs-on"], build["needs"]) == ("ubuntu-24.04", "prove")
