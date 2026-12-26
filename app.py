import logging
import math
import time
import uuid

import streamlit as st
from rate_limiter import (
    is_rate_limit_error,
    retry_after_seconds,
    run_with_retry,
)

logger = logging.getLogger(__name__)

agent_components = None
agent_import_error = None
try:
    import agents as agent_components
except Exception as error:
    agent_import_error = error

research_tools = None
tools_import_error = None
try:
    import tools as research_tools
except Exception as error:
    tools_import_error = error


def get_agent_components():
    if agent_components is None:
        raise RuntimeError("Research components are unavailable.") from agent_import_error
    return agent_components


def get_research_tools():
    if research_tools is None:
        raise RuntimeError("Research tools are unavailable.") from tools_import_error
    return research_tools


# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="ResearchMind · AI Research Agent",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=DM+Mono:wght@300;400;500&family=DM+Sans:ital,wght@0,300;0,400;0,500;1,300&display=swap');

/* ── Reset & base ── */
html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
    color: #e8e4dc;
}

.stApp {
    background: #0a0a0f;
    background-image:
        radial-gradient(ellipse 80% 50% at 20% -10%, rgba(255,140,50,0.12) 0%, transparent 60%),
        radial-gradient(ellipse 60% 40% at 80% 110%, rgba(255,80,30,0.08) 0%, transparent 55%);
}

/* ── Hide default streamlit chrome ── */
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding: 2rem 3rem 4rem; max-width: 1200px; }

/* ── Hero header ── */
.hero {
    text-align: center;
    padding: 1.5rem 0 2.5rem;
    position: relative;
}
.hero-eyebrow {
    font-family: 'DM Mono', monospace;
    font-size: 0.7rem;
    font-weight: 500;
    letter-spacing: 0.25em;
    text-transform: uppercase;
    color: #ff8c32;
    margin-bottom: 1rem;
    opacity: 0.9;
}
.hero h1 {
    font-family: 'Syne', sans-serif;
    font-size: clamp(2.8rem, 6vw, 5rem);
    font-weight: 800;
    line-height: 1.0;
    letter-spacing: -0.03em;
    color: #f0ebe0;
    margin: 0 0 1rem;
}
.hero h1 span {
    color: #ff8c32;
}
.hero-sub {
    font-size: 1.05rem;
    font-weight: 300;
    color: #a09890;
    max-width: 520px;
    margin: 0 auto;
    line-height: 1.65;
}

/* ── Divider ── */
.divider {
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(255,140,50,0.3), transparent);
    margin: 2rem 0;
}

/* ── Input card ── */
.input-card {
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,140,50,0.15);
    border-radius: 16px;
    padding: 2rem 2.5rem;
    margin-bottom: 2rem;
    backdrop-filter: blur(8px);
}

/* ── Streamlit input overrides ── */
.stTextInput > div > div > input {
    background: rgba(255,255,255,0.05) !important;
    border: 1px solid rgba(255,140,50,0.25) !important;
    border-radius: 10px !important;
    color: #f0ebe0 !important;
    font-family: 'DM Sans', sans-serif !important;
    font-size: 1rem !important;
    padding: 0.75rem 1rem !important;
    transition: border-color 0.2s, box-shadow 0.2s !important;
}
.stTextInput > div > div > input:focus {
    border-color: #ff8c32 !important;
    box-shadow: 0 0 0 3px rgba(255,140,50,0.12) !important;
}
.stTextInput > label {
    font-family: 'DM Mono', monospace !important;
    font-size: 0.72rem !important;
    letter-spacing: 0.15em !important;
    text-transform: uppercase !important;
    color: #ff8c32 !important;
    font-weight: 500 !important;
}

/* ── Hide text-input Enter hint ── */
.stTextInput [data-testid="InputInstructions"],
[data-testid="stTextInput"] [data-testid="InputInstructions"] {
    display: none !important;
}

/* ── Button ── */
.stButton > button,
[data-testid="stFormSubmitButton"] button {
    background: linear-gradient(135deg, #ff8c32 0%, #ff5a1a 100%) !important;
    color: #0a0a0f !important;
    font-family: 'Syne', sans-serif !important;
    font-weight: 700 !important;
    font-size: 0.95rem !important;
    letter-spacing: 0.04em !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 0.7rem 2.2rem !important;
    cursor: pointer !important;
    transition: transform 0.15s, box-shadow 0.15s, opacity 0.15s !important;
    box-shadow: 0 4px 20px rgba(255,140,50,0.3) !important;
    width: 100%;
}
.stButton > button:hover,
[data-testid="stFormSubmitButton"] button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 28px rgba(255,140,50,0.4) !important;
    opacity: 0.95 !important;
}
.stButton > button:active,
[data-testid="stFormSubmitButton"] button:active {
    transform: translateY(0) !important;
}

/* ── Pipeline step cards ── */
.step-card {
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 14px;
    padding: 1.5rem 1.8rem;
    margin-bottom: 1.2rem;
    position: relative;
    overflow: hidden;
    transition: border-color 0.3s;
}
.step-card.active {
    border-color: rgba(255,140,50,0.4);
    background: rgba(255,140,50,0.04);
}
.step-card.done {
    border-color: rgba(80,200,120,0.3);
    background: rgba(80,200,120,0.03);
}
.step-card::before {
    content: '';
    position: absolute;
    left: 0; top: 0; bottom: 0;
    width: 3px;
    border-radius: 14px 0 0 14px;
    background: rgba(255,255,255,0.05);
    transition: background 0.3s;
}
.step-card.active::before { background: #ff8c32; }
.step-card.done::before   { background: #50c878; }

.step-header {
    display: flex;
    align-items: center;
    gap: 0.8rem;
    margin-bottom: 0.3rem;
}
.step-num {
    font-family: 'DM Mono', monospace;
    font-size: 0.68rem;
    font-weight: 500;
    letter-spacing: 0.15em;
    color: #ff8c32;
    opacity: 0.7;
}
.step-title {
    font-family: 'Syne', sans-serif;
    font-size: 0.95rem;
    font-weight: 700;
    color: #f0ebe0;
}
.step-status {
    margin-left: auto;
    font-family: 'DM Mono', monospace;
    font-size: 0.68rem;
    letter-spacing: 0.1em;
}
.status-waiting  { color: #555; }
.status-running  { color: #ff8c32; }
.status-done     { color: #50c878; }

/* ── Result panels ── */
.result-panel {
    background: rgba(255,255,255,0.025);
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 14px;
    padding: 1.8rem 2rem;
    margin-top: 1rem;
    margin-bottom: 1.5rem;
}
.result-panel-title {
    font-family: 'DM Mono', monospace;
    font-size: 0.7rem;
    font-weight: 500;
    letter-spacing: 0.2em;
    text-transform: uppercase;
    color: #ff8c32;
    margin-bottom: 1rem;
    padding-bottom: 0.7rem;
    border-bottom: 1px solid rgba(255,140,50,0.15);
}
.result-content {
    font-size: 0.92rem;
    line-height: 1.8;
    color: #cdc8bf;
    white-space: pre-wrap;
    font-family: 'DM Sans', sans-serif;
}

/* ── Report & feedback panels ── */
.report-panel {
    background: rgba(255,255,255,0.025);
    border: 1px solid rgba(255,140,50,0.2);
    border-radius: 16px;
    padding: 2rem 2.5rem;
    margin-top: 1rem;
}
.feedback-panel {
    background: rgba(255,255,255,0.025);
    border: 1px solid rgba(80,200,120,0.2);
    border-radius: 16px;
    padding: 2rem 2.5rem;
    margin-top: 1rem;
}
.panel-label {
    font-family: 'DM Mono', monospace;
    font-size: 0.7rem;
    letter-spacing: 0.2em;
    text-transform: uppercase;
    margin-bottom: 1.2rem;
    padding-bottom: 0.7rem;
}
.panel-label.orange {
    color: #ff8c32;
    border-bottom: 1px solid rgba(255,140,50,0.15);
}
.panel-label.green {
    color: #50c878;
    border-bottom: 1px solid rgba(80,200,120,0.15);
}

/* ── Progress text ── */
.stSpinner > div { color: #ff8c32 !important; }

/* ── Expander ── */
details summary {
    font-family: 'DM Mono', monospace !important;
    font-size: 0.75rem !important;
    color: #a09890 !important;
    letter-spacing: 0.1em !important;
    cursor: pointer;
}

/* ── Section heading ── */
.section-heading {
    font-family: 'Syne', sans-serif;
    font-size: 1.3rem;
    font-weight: 700;
    color: #f0ebe0;
    margin: 2rem 0 1rem;
}

/* ── Toast-style notice ── */
.notice {
    font-family: 'DM Mono', monospace;
    font-size: 0.72rem;
    color: #605850;
    text-align: center;
    margin-top: 3rem;
    letter-spacing: 0.08em;
}

@media (max-width: 480px) {
    .block-container { padding: 1.25rem 1rem 3rem; }
    .hero { padding: 1rem 0 2rem; }
    .hero h1 {
        font-size: clamp(1.75rem, 10vw, 2.5rem);
        letter-spacing: -0.03em;
        white-space: normal;
    }
    .hero h1 span { display: block; }
    .hero-eyebrow { font-size: 0.62rem; }
    .hero-sub { font-size: 0.95rem; }
}
</style>
""", unsafe_allow_html=True)


# ── Helper: render a step card ────────────────────────────────────────────────
def step_card(num: str, title: str, state: str, desc: str = ""):
    status_map = {
        "waiting": ("WAITING", "status-waiting"),
        "running": ("● RUNNING", "status-running"),
        "done":    ("✓ DONE",   "status-done"),
    }
    label, cls = status_map.get(state, ("", ""))
    card_cls = {"running": "active", "done": "done"}.get(state, "")
    st.markdown(f"""
    <div class="step-card {card_cls}">
        <div class="step-header">
            <span class="step-num">{num}</span>
            <span class="step-title">{title}</span>
            <span class="step-status {cls}">{label}</span>
        </div>
        {"<div style='font-size:0.82rem;color:#706860;margin-top:0.3rem;'>"+desc+"</div>" if desc else ""}
    </div>
    """, unsafe_allow_html=True)


# ── Session state init ────────────────────────────────────────────────────────
for key in (
    "results",
    "running",
    "done",
    "active_topic",
    "pipeline_step",
    "cancelled",
    "active_run_id",
    "error",
    "cooldown_until",
):
    if key not in st.session_state:
        if key == "results":
            st.session_state[key] = {}
        elif key == "active_topic":
            st.session_state[key] = ""
        elif key == "pipeline_step":
            st.session_state[key] = "search"
        elif key == "active_run_id":
            st.session_state[key] = None
        elif key == "cooldown_until":
            st.session_state[key] = 0
        elif key == "error":
            st.session_state[key] = None
        else:
            st.session_state[key] = False


def format_remaining_time(total_seconds: int) -> str:
    total_seconds = max(0, total_seconds)
    if total_seconds < 60:
        return f"{total_seconds}s"

    hours, remainder = divmod(total_seconds, 3600)
    minutes = remainder // 60
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}min")
    return " ".join(parts)


def stop_for_rate_limit(error):
    wait_seconds = retry_after_seconds(error)
    if wait_seconds is None:
        wait_seconds = 60

    wait_seconds = max(1, math.ceil(wait_seconds))
    st.session_state.cooldown_until = time.time() + wait_seconds
    st.session_state.running = False
    st.session_state.done = False
    st.session_state.cancelled = True
    st.session_state.active_run_id = None
    st.session_state.pipeline_step = "search"
    st.session_state.error = (
        f"The service is temporarily busy. Execution stopped. "
        f"Please retry in {format_remaining_time(wait_seconds)}."
    )


def handle_stage_error(stage, error):
    logger.error(
        "Pipeline stage %s failed",
        stage,
        exc_info=(type(error), error, error.__traceback__),
    )
    if is_rate_limit_error(error):
        stop_for_rate_limit(error)
        return

    messages = {
        "search": "Search could not be completed. Please try again later.",
        "reader": "Source reading could not be completed. Please try again later.",
        "writer": "Report generation could not be completed. Please try again later.",
        "critic": "The report review could not be completed. Please try again later.",
        "pipeline": "The request could not be completed. Please try again later.",
    }
    st.session_state.running = False
    st.session_state.done = False
    st.session_state.cancelled = True
    st.session_state.active_run_id = None
    st.session_state.error = messages.get(stage, messages["pipeline"])


cooldown_remaining = max(
    0,
    math.ceil(st.session_state.cooldown_until - time.time()),
)
if time.time() >= st.session_state.cooldown_until and st.session_state.cooldown_until:
    st.session_state.cooldown_until = 0
    st.session_state.error = None


@st.fragment(run_every=1)
def render_status_banner():
    remaining = max(
        0,
        math.ceil(st.session_state.cooldown_until - time.time()),
    )
    if remaining:
        st.error(
            f"The service is temporarily busy. Execution stopped. "
            f"Please retry in {format_remaining_time(remaining)}."
        )
    elif st.session_state.cooldown_until:
        st.session_state.cooldown_until = 0
        st.session_state.error = None
        st.rerun()
    elif st.session_state.error:
        st.error(st.session_state.error)


# ── Hero ──────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="hero">
    <div class="hero-eyebrow">Multi-Agent AI System</div>
    <h1>Research<span>Mind</span></h1>
    <p class="hero-sub">
        Four specialized AI agents collaborate — searching, scraping, writing,
        and critiquing — to deliver a polished research report on any topic.
    </p>
</div>
<div class="divider"></div>
""", unsafe_allow_html=True)

render_status_banner()


# ── Layout: input left, pipeline right ───────────────────────────────────────
col_input, col_spacer, col_pipeline = st.columns([5, 0.5, 4])

with col_input:
    with st.form("research_form", clear_on_submit=False):
        topic = st.text_input(
            "Research Topic",
            placeholder="e.g. Quantum computing breakthroughs in 2026",
            key="topic_input",
            label_visibility="visible",
            max_chars=2000,
            disabled=st.session_state.running or cooldown_remaining > 0,
        )
        topic_word_count = len(topic.split())
        run_btn = st.form_submit_button(
            "⚡  Run Research Pipeline",
            use_container_width=True,
            disabled=(
                st.session_state.running
                or cooldown_remaining > 0
            ),
        )

    if topic_word_count > 100:
        st.error(f"Please limit your topic to 100 words. Current: {topic_word_count} words.")

    # Example chips
    st.markdown("""
    <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-bottom:1.5rem;">
        <span style="font-family:'DM Mono',monospace;font-size:0.68rem;color:#605850;letter-spacing:0.1em;">TRY →</span>
    """, unsafe_allow_html=True)
    examples = ["LLM agents 2026", "CRISPR gene editing", "Fusion energy progress"]
    for ex in examples:
        st.markdown(f"""
        <span style="
            background:rgba(255,255,255,0.04);
            border:1px solid rgba(255,255,255,0.08);
            border-radius:6px;
            padding:0.25rem 0.7rem;
            font-size:0.75rem;
            color:#a09890;
            font-family:'DM Sans',sans-serif;
            cursor:default;
        ">{ex}</span>
        """, unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

with col_pipeline:
    st.markdown('<div class="section-heading">Pipeline</div>', unsafe_allow_html=True)

    r = st.session_state.results
    done = st.session_state.done

    def s(step):
        if not r:
            return "waiting"
        steps = ["search", "reader", "writer", "critic"]
        idx = steps.index(step)
        completed = list(r.keys())
        # figure out which steps are done
        if step in r:
            return "done"
        # which step is running now (first not in r)
        if st.session_state.running:
            for i, k in enumerate(steps):
                if k not in r:
                    return "running" if k == step else "waiting"
        return "waiting"

    step_card("01", "Search Agent",  s("search"), "Gathers recent web information")
    step_card("02", "Reader Agent",  s("reader"), "Scrapes & extracts deep content")
    step_card("03", "Writer Chain",  s("writer"), "Drafts the full research report")
    step_card("04", "Critic Chain",  s("critic"), "Reviews & scores the report")

    if st.session_state.running:
        stop_btn = st.button("■  Stop Execution", use_container_width=True, key="stop_execution")
        if stop_btn:
            st.session_state.cancelled = True
            st.session_state.active_run_id = None
            st.session_state.results = {}
            st.session_state.running = False
            st.session_state.done = False
            st.session_state.pipeline_step = "search"
            st.rerun()


# ── Run pipeline ──────────────────────────────────────────────────────────────
if run_btn:
    topic_word_count = len(topic.split())
    if not topic.strip():
        st.warning("Please enter a research topic first.")
    elif topic_word_count > 100:
        st.error("Please limit your topic to 100 words.")
    else:
        st.session_state.active_topic = topic.strip()
        st.session_state.results = {}
        st.session_state.running = True
        st.session_state.done = False
        st.session_state.error = None
        st.session_state.cancelled = False
        st.session_state.pipeline_step = "search"
        st.session_state.active_run_id = str(uuid.uuid4())
        st.rerun()

if st.session_state.running and not st.session_state.done:
    topic_val = st.session_state.active_topic
    if not topic_val:
        st.session_state.running = False
        st.session_state.active_run_id = None
        st.session_state.error = (
            "No research topic was submitted. Please enter a topic and try again."
        )
        st.rerun()

    results = dict(st.session_state.results)
    step = st.session_state.pipeline_step
    run_id = st.session_state.active_run_id

    def run_is_current():
        return (
            st.session_state.running
            and not st.session_state.cancelled
            and st.session_state.active_run_id == run_id
        )

    if not run_is_current():
        st.stop()

    # ── Step 1: Search ──
    if step == "search":
        with st.spinner("🔍  Search Agent is working…"):
            try:
                search_agent = get_agent_components().build_search_agent()
                sr = run_with_retry(
                    lambda: search_agent.invoke({
                        "messages": [("user", f"Find recent, reliable and detailed information about: {topic_val}")]
                    }),
                    operation_name="Search agent",
                )
                results["search"] = sr["messages"][-1].content
            except Exception as e:
                if is_rate_limit_error(e):
                    handle_stage_error("search", e)
                    st.rerun()
                logger.error(
                    "Search agent failed; trying direct search",
                    exc_info=(type(e), e, e.__traceback__),
                )
                try:
                    results["search"] = get_research_tools().web_search.invoke(
                        topic_val
                    )
                except Exception as fallback_error:
                    logger.error(
                        "Direct search fallback failed",
                        exc_info=(
                            type(fallback_error),
                            fallback_error,
                            fallback_error.__traceback__,
                        ),
                    )
                    results["search"] = "Search is temporarily unavailable."

        if not run_is_current():
            st.stop()

        st.session_state.results = dict(results)
        st.session_state.pipeline_step = "reader"
        st.rerun()

    # ── Step 2: Reader ──
    elif step == "reader":
        with st.spinner("📄  Reader Agent is scraping top resources…"):
            try:
                reader_agent = get_agent_components().build_reader_agent()
                rr = run_with_retry(
                    lambda: reader_agent.invoke({
                        "messages": [("user",
                            f"Use the scrape_sources tool once to retrieve up to "
                            f"three distinct relevant sources about '{topic_val}'. "
                            f"Preserve the source URLs and retrieved evidence.\n\n"
                            f"Search Results:\n{results['search'][:5000]}"
                        )]
                    }),
                    operation_name="Reader agent",
                )
                reader_out = "\n\n".join(
                    message.content
                    for message in rr["messages"]
                    if getattr(message, "name", None) == "scrape_sources"
                    and isinstance(getattr(message, "content", None), str)
                )
            except Exception as e:
                if is_rate_limit_error(e):
                    handle_stage_error("reader", e)
                    st.rerun()

                logger.error(
                    "Reader agent failed; trying direct scraping",
                    exc_info=(type(e), e, e.__traceback__),
                )
                reader_out = ""

            if not reader_out:
                reader_out = get_research_tools().scrape_sources.invoke(
                    {"search_results": results["search"]}
                )

            results["reader"] = reader_out

        if not run_is_current():
            st.stop()

        st.session_state.results = dict(results)
        st.session_state.pipeline_step = "writer"
        st.rerun()

    # ── Step 3: Writer ──
    elif step == "writer":
        with st.spinner("✍️  Writer is drafting the report…"):
            research_combined = (
                f"SEARCH RESULTS:\n{results['search']}\n\n"
                f"DETAILED SCRAPED CONTENT:\n{results['reader']}"
            )
            try:
                writer_chain = get_agent_components().writer_chain
                results["writer"] = run_with_retry(
                    lambda: writer_chain.invoke({
                        "topic": topic_val,
                        "research": research_combined
                    }),
                    operation_name="Writer chain",
                )
            except Exception as e:
                handle_stage_error("writer", e)
                st.rerun()

        if not run_is_current():
            st.stop()

        st.session_state.results = dict(results)
        st.session_state.pipeline_step = "critic"
        st.rerun()

    # ── Step 4: Critic ──
    elif step == "critic":
        with st.spinner("🧐  Critic is reviewing the report…"):
            try:
                critic_chain = get_agent_components().critic_chain
                results["critic"] = run_with_retry(
                    lambda: critic_chain.invoke({
                        "report": results["writer"]
                    }),
                    operation_name="Critic chain",
                )
            except Exception as e:
                handle_stage_error("critic", e)
                st.rerun()

        if not run_is_current():
            st.stop()

        st.session_state.results = dict(results)
        st.session_state.done = True
        st.session_state.running = False
        st.session_state.pipeline_step = "critic"
        st.rerun()
    else:
        handle_stage_error(
            "pipeline",
            RuntimeError(f"Unknown pipeline step: {step}"),
        )
        st.rerun()


# ── Results ──────────────────────────────────────────────────────────────────
if st.session_state.done and st.session_state.results:
    r = st.session_state.results

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-heading">Research Results</div>', unsafe_allow_html=True)

    # st.markdown('<div class="report-panel">', unsafe_allow_html=True)
    st.markdown('<div class="panel-label orange">Final Report</div>', unsafe_allow_html=True)
    st.markdown(r.get("writer", "No report was generated."))
    st.markdown('</div>', unsafe_allow_html=True)

    # st.markdown('<div class="feedback-panel">', unsafe_allow_html=True)
    st.markdown('<div class="panel-label green">Critic Feedback</div>', unsafe_allow_html=True)
    st.markdown(r.get("critic", "No feedback was generated."))
    st.markdown('</div>', unsafe_allow_html=True)

    with st.expander("View search and source details"):
        st.markdown("**Search Results**")
        st.markdown(r.get("search", "No search results available."))
        st.markdown("**Scraped Content**")
        st.markdown(r.get("reader", "No scraped content available."))