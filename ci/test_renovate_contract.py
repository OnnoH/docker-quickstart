#!/usr/bin/env python3
"""Tests for the checks in ci/renovate_contract.py.

Run them from the repository root:

    python3 ci/test_renovate_contract.py

The ci-contract job reaches them through ci/ci_contract.py.

ONN-23 AC-4 reads "nothing under .github/ changes along with it": it is a
property of a change to renovate.json, not of every pull request. These tests
pin that scope, so the check cannot grow back into a blanket ban on .github/
(ONN-600).

  ONN-600 AC-1  When a pull request changes renovate.json, the check shall
                report every file it changes under .github/.
  ONN-600 AC-2  Where a pull request does not change renovate.json, the check
                shall not apply: .github/ there is the board's through
                CODEOWNERS.

The ONN-627 checks are driven here with a configuration of their own, both the
one the issue asks for and one with the old setting still in it, so a check
that passes anything cannot make a criterion look satisfied.

  ONN-627 AC-1  every GitHub Actions update comes as one pull request.
  ONN-627 AC-2  pull requests once a week, security updates at any time.
  ONN-627 AC-3  no Dependency Dashboard issue.
  ONN-627 AC-4  nothing automerges.
"""

import copy
import unittest

from renovate_contract import (
    EXPECTED,
    ac4_applies,
    actions_group_rule,
    automerge_mentioned,
    changed_under_github,
    dependency_dashboard_disabled,
    opens_pull_requests_weekly,
    security_updates_at_any_time,
)


class Ac4Scope(unittest.TestCase):
    """ONN-600 AC-1: renovate.json plus .github/ in one change is the failure."""

    def test_ac1_renovate_change_is_in_scope(self):
        changed = ["renovate.json"]
        self.assertTrue(ac4_applies(changed))
        self.assertEqual(changed_under_github(changed), [])

    def test_ac1_renovate_change_reports_every_github_file(self):
        changed = [
            "README.md",
            "renovate.json",
            ".github/workflows/ci.yml",
            ".github/CODEOWNERS",
        ]
        self.assertTrue(ac4_applies(changed))
        self.assertEqual(
            changed_under_github(changed),
            [".github/workflows/ci.yml", ".github/CODEOWNERS"],
        )

    def test_ac2_workflow_only_change_is_out_of_scope(self):
        # The case this repository ran into: a Renovate bump of
        # actions/checkout touches the workflow and nothing else.
        changed = [".github/workflows/ci.yml"]
        self.assertFalse(ac4_applies(changed))

    def test_ac2_change_without_renovate_json_is_out_of_scope(self):
        changed = ["exercises/exercise-6/index.html", ".github/CODEOWNERS"]
        self.assertFalse(ac4_applies(changed))

    def test_ac2_a_file_merely_named_like_it_is_not_renovate_json(self):
        changed = ["ci/renovate_contract.py", "docs/renovate.json"]
        self.assertFalse(ac4_applies(changed))


class QuieterRenovate(unittest.TestCase):
    """ONN-627: the configuration the issue asks for, and what it rules out."""

    def test_ac1_the_expected_config_groups_the_actions_updates(self):
        rule = actions_group_rule(EXPECTED)
        self.assertIsNotNone(rule)
        self.assertEqual(rule["groupName"], "github-actions")

    def test_ac1_a_group_that_splits_majors_off_is_not_one_pull_request(self):
        config = copy.deepcopy(EXPECTED)
        del config["packageRules"][0]["separateMajorMinor"]
        self.assertIsNone(actions_group_rule(config))

    def test_ac1_a_rule_without_a_group_name_is_not_one_pull_request(self):
        config = copy.deepcopy(EXPECTED)
        del config["packageRules"][0]["groupName"]
        self.assertIsNone(actions_group_rule(config))

    def test_ac2_the_expected_config_has_a_schedule_and_a_timezone(self):
        self.assertTrue(opens_pull_requests_weekly(EXPECTED))
        self.assertTrue(security_updates_at_any_time(EXPECTED))

    def test_ac2_a_schedule_without_a_timezone_is_not_a_window(self):
        config = copy.deepcopy(EXPECTED)
        del config["timezone"]
        self.assertFalse(opens_pull_requests_weekly(config))

    def test_ac2_security_updates_may_not_wait_for_the_window(self):
        config = copy.deepcopy(EXPECTED)
        config["vulnerabilityAlerts"]["schedule"] = ["before 6am on monday"]
        self.assertFalse(security_updates_at_any_time(config))

    def test_ac3_the_dependency_dashboard_is_off(self):
        self.assertTrue(dependency_dashboard_disabled(EXPECTED))
        config = copy.deepcopy(EXPECTED)
        config["dependencyDashboard"] = True
        self.assertFalse(dependency_dashboard_disabled(config))

    def test_ac4_the_expected_config_mentions_automerge_nowhere(self):
        self.assertFalse(automerge_mentioned(EXPECTED))

    def test_ac4_automerge_in_a_package_rule_is_found(self):
        config = copy.deepcopy(EXPECTED)
        config["packageRules"][0]["automerge"] = True
        self.assertTrue(automerge_mentioned(config))

    def test_ac4_automerge_turned_off_is_still_a_mention(self):
        # The rule is gone, not set to false: the ruleset on main wants QA's
        # approval, so Renovate can never merge anything itself.
        config = copy.deepcopy(EXPECTED)
        config["automerge"] = False
        self.assertTrue(automerge_mentioned(config))


if __name__ == "__main__":
    unittest.main()
