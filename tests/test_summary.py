from flowsentinel.agent.llm import template_summary


def _r(status, found, needs, rounds=1, unseen=()):
    return {"status": status, "found": [{"fault": f} for f in found], "needs_human": list(needs),
            "rounds": rounds, "unseen_elements": list(unseen)}


def test_clean_summary():
    assert "No faults" in template_summary(_r("clean", [], []))


def test_fixed_and_unresolved_summaries():
    fixed = template_summary(_r("fixed", ["missing_timeout"], []))
    assert "missing timeout" in fixed and "fixed automatically" in fixed
    stuck = template_summary(_r("needs_human", ["schema_mismatch"], ["schema_mismatch"]))
    assert "None could be fixed" in stuck and "schema mismatch" in stuck