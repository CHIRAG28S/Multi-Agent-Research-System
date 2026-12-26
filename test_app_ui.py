import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest


class Mock429(Exception):
    status_code = 429

    def __init__(self, message, retry_after=2):
        super().__init__(message)
        self.retry_after = retry_after


def agent_result(content):
    return {"messages": [SimpleNamespace(content=content)]}


class RateLimitUITests(unittest.TestCase):
    def run_rate_limit_scenario(self, failing_stage, retry_after=2):
        search_agent = Mock()
        search_agent.invoke.return_value = agent_result(
            "Search result URL: https://example.com/research"
        )
        reader_agent = Mock()
        reader_agent.invoke.return_value = agent_result(
            "Source: https://example.com/research"
        )
        writer_chain = Mock()
        writer_chain.invoke.return_value = "Sample report"
        critic_chain = Mock()
        critic_chain.invoke.return_value = "Sample critique"

        if failing_stage == "search":
            search_agent.invoke.side_effect = Mock429("rate limited", retry_after)
        elif failing_stage == "reader":
            reader_agent.invoke.side_effect = Mock429("rate limited", retry_after)
        elif failing_stage == "writer":
            writer_chain.invoke.side_effect = Mock429("rate limited", retry_after)
        else:
            critic_chain.invoke.side_effect = Mock429("rate limited", retry_after)

        fake_agents = ModuleType("agents")
        fake_agents.build_search_agent = Mock(return_value=search_agent)
        fake_agents.build_reader_agent = Mock(return_value=reader_agent)
        fake_agents.writer_chain = writer_chain
        fake_agents.critic_chain = critic_chain
        fake_tools = ModuleType("tools")
        fake_tools.web_search = Mock()
        fake_tools.scrape_url = Mock()
        fake_tools.scrape_sources = Mock()
        fake_tools.scrape_sources.invoke.return_value = (
            "Source [1]\nURL: https://example.com/research\nContent:\nResearch details"
        )

        with ExitStack() as stack:
            stack.enter_context(
                patch.dict(
                    sys.modules,
                    {"agents": fake_agents, "tools": fake_tools},
                )
            )

            app = AppTest.from_file(
                str(Path(__file__).with_name("app.py"))
            ).run()
            app.text_input(key="topic_input").set_value("UI error test")
            app.run()
            app.button[0].click().run()

            for _ in range(8):
                if app.error:
                    break
                app.run()

        message = " ".join(error.value for error in app.error)
        self.assertIn("service is temporarily busy", message)
        if retry_after == 2:
            self.assertIn("2s", message)
        else:
            self.assertIn("1h", message)
            self.assertIn("2min", message)
            self.assertNotIn(" second", message)
        self.assertNotIn("Groq", message)
        self.assertNotIn("Nimble", message)
        self.assertEqual(len(app.selectbox), 0)
        self.assertTrue(app.text_input(key="topic_input").disabled)
        self.assertTrue(app.button[0].disabled)

    def test_search_rate_limit_keeps_ui_and_shows_generic_message(self):
        self.run_rate_limit_scenario("search")

    def test_reader_rate_limit_keeps_ui_and_shows_generic_message(self):
        self.run_rate_limit_scenario("reader")

    def test_writer_rate_limit_keeps_ui_and_shows_generic_message(self):
        self.run_rate_limit_scenario("writer")

    def test_critic_rate_limit_keeps_ui_and_shows_generic_message(self):
        self.run_rate_limit_scenario("critic")

    def test_long_rate_limit_shows_abbreviated_hours_and_minutes(self):
        self.run_rate_limit_scenario("writer", retry_after=3725)


if __name__ == "__main__":
    unittest.main()
