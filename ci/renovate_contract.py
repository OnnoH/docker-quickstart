#!/usr/bin/env python3
"""Check that renovate.json still matches the acceptance criteria it carries.

Run it from the repository root:

    python3 ci/renovate_contract.py

The ci-contract job reaches it through ci/ci_contract.py; the workflow itself
is the board's and stays untouched. Each check carries the issue and the
number of the criterion it covers:

  ONN-23  AC-1  renovate.json sits at the repository root and holds the
                configuration the board agreed on.
  ONN-23  AC-2  renovate-config-validator accepts that file.
  ONN-23  AC-4  nothing under .github/ changes along with it; the workflows,
                CODEOWNERS and the Dependabot configuration are the board's.
  ONN-627 AC-1  every GitHub Actions update comes as one pull request.
  ONN-627 AC-2  Renovate opens pull requests once a week, security updates at
                any time.
  ONN-627 AC-3  there is no Dependency Dashboard issue.
  ONN-627 AC-4  nothing automerges: the ruleset on main wants QA's approval,
                so automerge never worked.
  ONN-627 AC-6  the validator check above is the same in all seven OnnoH
                repositories.

ONN-23 AC-4 is about a change to renovate.json, so it is only checked on a
pull request that changes renovate.json (ONN-600). A pull request that leaves
renovate.json alone - a Renovate bump of an action pin, say - is outside this
criterion, and .github/ there is the board's through .github/CODEOWNERS, which
makes the board the required reviewer. ci/test_renovate_contract.py pins that
scope and the ONN-627 checks below.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = ROOT / "renovate.json"

# The configuration as the issues spell it out. This duplication is the point:
# the expected value lives in the check, not in the file under test.
EXPECTED = {
    "$schema": "https://docs.renovatebot.com/renovate-schema.json",
    "extends": ["config:recommended"],
    "timezone": "Europe/Amsterdam",
    "schedule": ["before 6am on monday"],
    "dependencyDashboard": False,
    "vulnerabilityAlerts": {
        "description": "A security update does not wait for the weekly window.",
        "schedule": ["at any time"],
    },
    "packageRules": [
        {
            "description": (
                "Every GitHub Actions update in one pull request, majors "
                "included."
            ),
            "matchManagers": ["github-actions"],
            "groupName": "github-actions",
            "separateMajorMinor": False,
        }
    ],
}

failures = []


def check(issue, ac, description, ok):
    status = "PASS" if ok else "FAIL"
    print(f"{status} [{issue} {ac}] {description}")
    if not ok:
        failures.append(f"[{issue} {ac}] {description}")


def git(*args):
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True
    )


# --------------------------------------------------------------------------
# ONN-627: what the configuration has to say, as predicates the tests drive
# with a config of their own, so a check that passes anything cannot hide.
# --------------------------------------------------------------------------


def actions_group_rule(config):
    """The package rule that puts every GitHub Actions update in one PR.

    AC-1 asks for a packageRules entry with matchManagers ["github-actions"]
    and a groupName, majors included. separateMajorMinor is false in it, so a
    major does not split off into a branch of its own.
    """
    for rule in config.get("packageRules") or []:
        if rule.get("matchManagers") != ["github-actions"]:
            continue
        if not rule.get("groupName"):
            continue
        if rule.get("separateMajorMinor") is not False:
            continue
        return rule
    return None


def opens_pull_requests_weekly(config):
    """AC-2: a schedule, read in the board's own timezone."""
    return bool(config.get("schedule")) and config.get("timezone") == "Europe/Amsterdam"


def security_updates_at_any_time(config):
    """AC-2: a vulnerability fix does not wait for the weekly window."""
    alerts = config.get("vulnerabilityAlerts")
    if not isinstance(alerts, dict):
        return False
    return alerts.get("schedule") == ["at any time"]


def dependency_dashboard_disabled(config):
    """AC-3: no Dependency Dashboard issue."""
    return config.get("dependencyDashboard") is False


def automerge_mentioned(config):
    """AC-4: automerge appears nowhere, whatever it is set to."""

    def walk(node):
        if isinstance(node, dict):
            return "automerge" in node or any(walk(value) for value in node.values())
        if isinstance(node, list):
            return any(walk(item) for item in node)
        return False

    return walk(config)


# --------------------------------------------------------------------------
# ONN-23 AC-4: which paths a change to renovate.json may touch
# --------------------------------------------------------------------------


def ac4_applies(changed_paths):
    """Whether AC-4 has anything to say about this set of changed paths.

    The criterion guards a change to renovate.json: nothing under .github/
    may ride along with it. A change that leaves renovate.json alone is not
    what AC-4 is about, and .github/CODEOWNERS already makes the board the
    reviewer there.
    """
    return "renovate.json" in changed_paths


def changed_under_github(changed_paths):
    """The changed paths that live under .github/, in the order given."""
    return [path for path in changed_paths if path.startswith(".github/")]


# Which files changed is a property of the pull request, so the base of the
# comparison comes from the event payload on a pull_request run and from
# origin/main when run by hand on a branch.
def comparison_base():
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if event_path and pathlib.Path(event_path).is_file():
        payload = json.loads(pathlib.Path(event_path).read_text())
        base_sha = ((payload.get("pull_request") or {}).get("base") or {}).get("sha")
        if not base_sha:
            return None  # a push run; the pull_request run does this check
        if git("cat-file", "-e", f"{base_sha}^{{commit}}").returncode != 0:
            git("fetch", "--no-tags", "--depth=1", "origin", base_sha)
        return base_sha
    if git("rev-parse", "--verify", "HEAD").returncode != 0:
        return None
    if git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "main":
        return None  # on main itself there is nothing to compare against
    shallow = git("rev-parse", "--is-shallow-repository").stdout.strip() == "true"
    git("fetch", "--no-tags", *(["--depth=50"] if shallow else []), "origin", "main")
    return "origin/main"


def main():
    # ONN-23 AC-1 the file is there and says what it is supposed to say.
    check("ONN-23", "AC-1", "renovate.json sits at the repository root",
          CONFIG.is_file())

    config = None
    if CONFIG.is_file():
        try:
            config = json.loads(CONFIG.read_text())
        except json.JSONDecodeError as error:
            print(f"renovate.json is not valid JSON: {error}")
        check("ONN-23", "AC-1",
              "renovate.json holds the configuration the board agreed on",
              config == EXPECTED)
        if config is not None and config != EXPECTED:
            print("  expected:", json.dumps(EXPECTED, sort_keys=True))
            print("  found:   ", json.dumps(config, sort_keys=True))

    # ONN-627 the four things that make Renovate quieter.
    if config is not None:
        rule = actions_group_rule(config)
        check("ONN-627", "AC-1",
              "a package rule groups every GitHub Actions update, majors "
              "included", rule is not None)
        check("ONN-627", "AC-2",
              "Renovate opens pull requests on a schedule, in Europe/Amsterdam",
              opens_pull_requests_weekly(config))
        check("ONN-627", "AC-2",
              "a security update does not wait for that window",
              security_updates_at_any_time(config))
        check("ONN-627", "AC-3", "the Dependency Dashboard is off",
              dependency_dashboard_disabled(config))
        check("ONN-627", "AC-4", "nothing automerges",
              not automerge_mentioned(config))

    # ONN-23 AC-2 and ONN-627 AC-6: Renovate's own validator accepts the file.
    # The validator is the only thing that can say whether Renovate will read
    # it at all, and the same command runs in all seven OnnoH repositories.
    if shutil.which("npx") is None:
        check("ONN-23", "AC-2",
              "npx is available to run renovate-config-validator", False)
    else:
        validator = subprocess.run(
            ["npx", "--yes", "--package", "renovate",
             "renovate-config-validator", "renovate.json"],
            cwd=ROOT, capture_output=True, text=True,
        )
        check("ONN-23", "AC-2", "renovate-config-validator accepts renovate.json",
              validator.returncode == 0)
        if validator.returncode != 0:
            print(validator.stdout)
            print(validator.stderr)

    # ONN-23 AC-4 a change to renovate.json leaves .github/ alone.
    base = comparison_base()
    if base is None:
        print("NOTE [ONN-23 AC-4] no pull request to compare against, "
              "not checked here")
    else:
        diff = git("diff", "--name-only", base, "HEAD")
        if diff.returncode != 0:
            check("ONN-23", "AC-4", f"the tree can be compared against {base}",
                  False)
            print(diff.stderr)
        else:
            changed = [path for path in diff.stdout.splitlines() if path]
            if not ac4_applies(changed):
                print("NOTE [ONN-23 AC-4] this change leaves renovate.json "
                      "alone, so AC-4 does not apply to it")
            else:
                touched = changed_under_github(changed)
                check("ONN-23", "AC-4", "no file under .github/ changes along "
                      "with renovate.json" +
                      (": " + ", ".join(touched) if touched else ""),
                      not touched)

    if failures:
        print(f"\n{len(failures)} check(s) failed:")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    print("\nrenovate.json matches the acceptance criteria.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
