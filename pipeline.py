from agents import build_reader_agent , build_search_agent , writer_chain , critic_chain
from tools import web_search, scrape_sources
from rate_limiter import (
    is_rate_limit_error,
    retry_after_seconds,
    run_with_retry,
)


def run_research_pipeline(topic : str) -> dict:

    state = {}

    #search agent working 
    print("step 1 - search agent is working ...")

    search_agent = build_search_agent()
    try:
        search_result = run_with_retry(
            lambda: search_agent.invoke({
                "messages": [("user", f"Find recent, reliable and detailed information about: {topic}")]
            }),
            operation_name="Search agent",
        )
        state["search_results"] = search_result['messages'][-1].content
    except Exception as e:
        if is_rate_limit_error(e):
            wait_seconds = retry_after_seconds(e)
            wait_seconds = max(1, int(wait_seconds)) if wait_seconds is not None else 60
            state["search_results"] = (
                f"Groq returned 429 Too Many Requests. "
                f"Execution stopped. Retry in {wait_seconds} seconds."
            )
            state["scraped_content"] = ""
            state["report"] = ""
            state["feedback"] = ""
            state["error"] = str(e)
            state["retry_after_seconds"] = wait_seconds
            return state

        print("search agent failed, falling back to direct web_search:", e)
        # fallback to direct tool call
        try:
            state["search_results"] = web_search.invoke(topic)
        except Exception as fallback_error:
            state["search_results"] = f"Web search is currently unavailable: {fallback_error}"

    print("\n search result ",state['search_results'])

    #step 2 - reader agent 
    print("step 2 - Reader agent is scraping top resources ...")

    reader_agent = build_reader_agent()
    try:
        reader_result = run_with_retry(
            lambda: reader_agent.invoke({
                "messages": [("user",
                    f"Use the scrape_sources tool once to retrieve up to three "
                    f"distinct relevant sources about '{topic}'. Preserve the "
                    f"source URLs and retrieved evidence.\n\n"
                    f"Search Results:\n{state['search_results'][:5000]}"
                )]
            }),
            operation_name="Reader agent",
        )
        scraped = "\n\n".join(
            message.content
            for message in reader_result["messages"]
            if getattr(message, "name", None) == "scrape_sources"
            and isinstance(getattr(message, "content", None), str)
        )
    except Exception as e:
        if is_rate_limit_error(e):
            wait_seconds = retry_after_seconds(e)
            wait_seconds = max(1, int(wait_seconds)) if wait_seconds is not None else 60
            state["scraped_content"] = ""
            state["report"] = ""
            state["feedback"] = ""
            state["error"] = str(e)
            state["retry_after_seconds"] = wait_seconds
            return state

        print("reader agent failed, will attempt direct scraping:", e)
        scraped = ""

    if not scraped:
        scraped = scrape_sources.invoke(
            {"search_results": state["search_results"]}
        )

    state['scraped_content'] = scraped

    print("\nscraped content: \n", state['scraped_content'])

    #step 3 - writer chain 

    print("step 3 - Writer is drafting the report ...")

    research_combined = (
        f"SEARCH RESULTS : \n {state['search_results']} \n\n"
        f"DETAILED SCRAPED CONTENT : \n {state['scraped_content']}"
    )

    try:
        state["report"] = run_with_retry(
            lambda: writer_chain.invoke({
                "topic": topic,
                "research": research_combined
            }),
            operation_name="Writer chain",
        )
    except Exception as e:
        if is_rate_limit_error(e):
            wait_seconds = retry_after_seconds(e)
            wait_seconds = max(1, int(wait_seconds)) if wait_seconds is not None else 60
            state["report"] = ""
            state["feedback"] = "Critic was not run because report generation was stopped."
            state["error"] = str(e)
            state["retry_after_seconds"] = wait_seconds
            return state

        state["report"] = f"Report generation failed after retries: {e}"
        state["feedback"] = "Critic was not run because report generation failed."
        state["error"] = str(e)
        return state

    print("\n Final Report\n",state['report'])

    #critic report 
    print("step 4 - critic is reviewing the report ")

    try:
        state["feedback"] = run_with_retry(
            lambda: critic_chain.invoke({
                "report": state['report']
            }),
            operation_name="Critic chain",
        )
    except Exception as e:
        if is_rate_limit_error(e):
            wait_seconds = retry_after_seconds(e)
            wait_seconds = max(1, int(wait_seconds)) if wait_seconds is not None else 60
            state["feedback"] = (
                f"Groq returned 429 Too Many Requests. "
                f"Execution stopped. Retry in {wait_seconds} seconds."
            )
            state["error"] = str(e)
            state["retry_after_seconds"] = wait_seconds
            return state

        state["feedback"] = f"Critic review failed after retries: {e}"
        state["error"] = str(e)

    print("\n critic report \n", state['feedback'])
    print("\n pipeline execution completed successfully.\n")

    return state

