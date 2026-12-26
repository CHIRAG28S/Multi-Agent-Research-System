import os
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

import llm_provider
import pipeline
import tools
from rate_limiter import is_rate_limit_error, retry_after_seconds, run_with_retry


class Mock429(Exception):
    status_code = 429
    retry_after = 0.01


class Mock503(Exception):
    status_code = 503
    retry_after = 0.01


def agent_result(text):
    return {"messages": [SimpleNamespace(content=text)]}


class RetryScenarioTests(unittest.TestCase):
    def test_openai_model_disables_reasoning_effort_for_tool_calls(self):
        with (
            patch.dict(
                os.environ,
                {"LLM_PROVIDER": "openai", "LLM_MODEL": "test-openai-model"},
                clear=True,
            ),
            patch("llm_provider.ChatOpenAI") as chat_openai,
        ):
            llm_provider.create_llm()

        chat_openai.assert_called_once_with(
            model="test-openai-model",
            temperature=0.7,
            reasoning_effort="none",
        )

    def test_transient_failure_retries_once_then_succeeds(self):
        operation = Mock(side_effect=[Mock503("temporarily unavailable"), "ok"])

        result = run_with_retry(operation, "test operation", max_attempts=2)

        self.assertEqual(result, "ok")
        self.assertEqual(operation.call_count, 2)

    def test_non_transient_failure_is_not_retried(self):
        operation = Mock(side_effect=ValueError("invalid credentials"))

        with self.assertRaises(ValueError):
            run_with_retry(operation, "test operation", max_attempts=2)

        self.assertEqual(operation.call_count, 1)

    def test_scrape_sources_deduplicates_and_caps_at_three(self):
        search_results = "\n----\n".join(
            f"Title: Article {index}\nURL: https://example.com/{index}\n"
            for index in (1, 2, 3, 4)
        )
        search_results += "\n----\nTitle: Duplicate\nURL: https://example.com/2"
        with patch.object(
            tools,
            "_scrape_url",
            side_effect=lambda url: f"Content for {url}",
        ) as scrape:
            result = tools.scrape_sources.invoke(
                {"search_results": search_results}
            )

        self.assertEqual(
            [call.args[0] for call in scrape.call_args_list],
            [
                "https://example.com/1",
                "https://example.com/2",
                "https://example.com/3",
            ],
        )
        self.assertIn("Source [1]", result)
        self.assertIn("Source [3]", result)
        self.assertNotIn("example.com/4", result)

    def test_429_is_detected_and_retry_after_is_read(self):
        error = Mock429("429 Too Many Requests")

        self.assertTrue(is_rate_limit_error(error))
        self.assertEqual(retry_after_seconds(error), 0.01)

    def test_retry_after_http_date_is_parsed(self):
        error = Mock429("429 Too Many Requests")
        retry_at = datetime.now(timezone.utc) + timedelta(seconds=30)
        error.response = SimpleNamespace(
            headers={"retry-after": format_datetime(retry_at, usegmt=True)}
        )

        seconds = retry_after_seconds(error)

        self.assertIsNotNone(seconds)
        self.assertGreaterEqual(seconds, 25)
        self.assertLessEqual(seconds, 30)

    def test_429_is_not_retried(self):
        operation = Mock(side_effect=Mock429("429 Too Many Requests"))

        with self.assertRaises(Mock429):
            run_with_retry(operation, "mock Groq", max_attempts=2)

        self.assertEqual(operation.call_count, 1)


class PipelineScenarioTests(unittest.TestCase):
    def test_search_agent_success(self):
        search_agent = Mock()
        search_agent.invoke.return_value = agent_result("Search results")
        reader_agent = Mock()
        reader_agent.invoke.return_value = agent_result("https://example.com/article")
        writer = Mock()
        writer.invoke.return_value = "Final report"
        critic = Mock()
        critic.invoke.return_value = "Score: 8/10"
        scrape_sources = Mock()
        scrape_sources.invoke.return_value = "Scraped content"

        with (
            patch.object(pipeline, "build_search_agent", return_value=search_agent),
            patch.object(pipeline, "build_reader_agent", return_value=reader_agent),
            patch.object(pipeline, "writer_chain", writer),
            patch.object(pipeline, "critic_chain", critic),
            patch.object(pipeline, "scrape_sources", scrape_sources),
        ):
            state = pipeline.run_research_pipeline("Test topic")

        self.assertEqual(state["search_results"], "Search results")
        self.assertEqual(state["scraped_content"], "Scraped content")
        self.assertEqual(state["report"], "Final report")
        self.assertEqual(state["feedback"], "Score: 8/10")

    def test_search_agent_failure_falls_back_to_direct_search(self):
        search_agent = Mock()
        search_agent.invoke.side_effect = ValueError("agent unavailable")
        reader_agent = Mock()
        reader_agent.invoke.return_value = agent_result("https://example.com/article")
        writer = Mock()
        writer.invoke.return_value = "Final report"
        critic = Mock()
        critic.invoke.return_value = "Critique"
        search = Mock()
        search.invoke.return_value = "Fallback search"
        scrape_sources = Mock()
        scrape_sources.invoke.return_value = "Scraped content"

        with (
            patch.object(pipeline, "build_search_agent", return_value=search_agent),
            patch.object(pipeline, "build_reader_agent", return_value=reader_agent),
            patch.object(pipeline, "writer_chain", writer),
            patch.object(pipeline, "critic_chain", critic),
            patch.object(pipeline, "web_search", search),
            patch.object(pipeline, "scrape_sources", scrape_sources),
        ):
            state = pipeline.run_research_pipeline("Test topic")

        search.invoke.assert_called_once_with("Test topic")
        self.assertEqual(state["search_results"], "Fallback search")

    def test_reader_agent_failure_scrapes_multiple_sources(self):
        search_agent = Mock()
        search_agent.invoke.return_value = agent_result(
            "Title: Example 1\nURL: https://example.com/1\nSnippet: details\n"
            "----\nTitle: Example 2\nURL: https://example.com/2\nSnippet: details"
        )
        reader_agent = Mock()
        reader_agent.invoke.side_effect = ValueError("reader unavailable")
        writer = Mock()
        writer.invoke.return_value = "Final report"
        critic = Mock()
        critic.invoke.return_value = "Critique"
        scrape_sources = Mock()
        scrape_sources.invoke.return_value = "Scraped sources"

        with (
            patch.object(pipeline, "build_search_agent", return_value=search_agent),
            patch.object(pipeline, "build_reader_agent", return_value=reader_agent),
            patch.object(pipeline, "writer_chain", writer),
            patch.object(pipeline, "critic_chain", critic),
            patch.object(pipeline, "scrape_sources", scrape_sources),
        ):
            state = pipeline.run_research_pipeline("Test topic")

        scrape_sources.invoke.assert_called_once_with(
            {"search_results": search_agent.invoke.return_value["messages"][-1].content}
        )
        self.assertEqual(state["scraped_content"], "Scraped sources")

    def test_search_429_stops_current_execution(self):
        search_agent = Mock()
        search_agent.invoke.side_effect = Mock429("429 Too Many Requests")

        with patch.object(pipeline, "build_search_agent", return_value=search_agent):
            state = pipeline.run_research_pipeline("Test topic")

        self.assertEqual(search_agent.invoke.call_count, 1)
        self.assertEqual(state["retry_after_seconds"], 1)
        self.assertTrue(state["error"])
        self.assertEqual(state["report"], "")

    def test_writer_429_stops_before_critic(self):
        search_agent = Mock()
        search_agent.invoke.return_value = agent_result(
            "URL: https://example.com/article"
        )
        reader_agent = Mock()
        reader_agent.invoke.return_value = agent_result(
            "https://example.com/article"
        )
        writer = Mock()
        writer.invoke.side_effect = Mock429("429 Too Many Requests")
        critic = Mock()
        scrape_sources = Mock()
        scrape_sources.invoke.return_value = "Scraped content"

        with (
            patch.object(pipeline, "build_search_agent", return_value=search_agent),
            patch.object(pipeline, "build_reader_agent", return_value=reader_agent),
            patch.object(pipeline, "writer_chain", writer),
            patch.object(pipeline, "critic_chain", critic),
            patch.object(pipeline, "scrape_sources", scrape_sources),
        ):
            state = pipeline.run_research_pipeline("Test topic")

        self.assertEqual(writer.invoke.call_count, 1)
        critic.invoke.assert_not_called()
        self.assertEqual(state["report"], "")
        self.assertEqual(state["retry_after_seconds"], 1)


if __name__ == "__main__":
    unittest.main()
