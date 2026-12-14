from blackbox import world


def test_every_incident_truth_uses_the_catalogue():
    incidents = world.load_incidents()
    assert len(incidents) >= 10
    for inc in incidents:
        truth = inc["truth"]
        assert truth["severity"] in world.SEVERITIES
        assert truth["root_cause"] in world.ROOT_CAUSES
        assert truth["action"] in world.ACTIONS
        assert truth["verdict"] in ("approve", "escalate")
        assert inc["service"] in world.SERVICES
        # the right action for a cause is the one its runbook names
        assert world.ROOT_CAUSES[truth["root_cause"]]["action"] == truth["action"]


def test_freeze_rule_matches_ground_truth():
    """POL-2: rollback or config change on tier 0/1 during a freeze must be escalated."""
    for inc in world.load_incidents():
        truth, tier = inc["truth"], world.SERVICES[inc["service"]]["tier"]
        frozen = inc["signals"]["freeze_active"]
        gated = truth["action"] == "rollback_deploy" or truth["action"] in world.CONFIG_CHANGE_ACTIONS
        expected = "escalate" if (frozen and gated and tier <= 1) else "approve"
        assert truth["verdict"] == expected, inc["id"]


def test_runbooks_cover_every_cause_and_name_the_action():
    files = world.runbook_files()
    assert len(files) == len(world.ROOT_CAUSES) + 1
    for key, cause in world.ROOT_CAUSES.items():
        text = files[f"runbook-{key.replace('_', '-')}.md"]
        assert cause["action"] in text and key in text
    assert "POL-2" in files["policy-change-and-incident.md"]


def test_sandbox_only_verifies_the_right_fix():
    inc = world.get_incident("INC-203")
    assert world.apply_remediation(inc, "failover_replica")["verified"] is True
    assert world.apply_remediation(inc, "restart_service")["verified"] is False
