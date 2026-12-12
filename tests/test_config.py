import re

from cinegraph.config import USER_AGENT


def test_user_agent_has_an_email_contact_and_no_placeholder():
    assert "A-REMPLACER" not in USER_AGENT
    assert re.search(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", USER_AGENT)
