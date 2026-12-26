from langchain.agents import create_agent
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from tools import web_search, scrape_sources
from llm_provider import create_llm

llm = create_llm()


#1st agent 
def build_search_agent():
    return create_agent(
        model = llm,
        tools= [web_search]
    )

#2nd agent 

def build_reader_agent():
    return create_agent(
        model = llm,
        tools = [scrape_sources]
    )


#writer chain 
writer_prompt = ChatPromptTemplate.from_messages([
    ("system", "You are an expert research writer. Write clear, structured and insightful reports."),
    ("human", """Write a research report on the topic below. The complete report,
including inline citations and the source list, must be no more than 1,800 words.
Prioritize relevant, well-supported findings over exhaustive detail.

Topic: {topic}

Research Gathered:
{research}

Use inline numeric citations like [1] and [2] for factual claims. Each citation
must refer to a supplied scraped source, and every cited source must appear in
the numbered Sources list with its URL. Do not invent citations or URLs. If the
supplied evidence does not support a claim, qualify it or leave it out.

Structure the report as:
- Introduction
- Key Findings (minimum 3 well-explained points)
- Conclusion
- Sources (numbered list of cited sources with URLs)

Be detailed, factual and professional."""),
])

writer_chain = writer_prompt | llm | StrOutputParser()

#critic_chain 

critic_prompt = ChatPromptTemplate.from_messages([
     ("system", "You are a sharp and constructive research critic. Be honest and specific."),
    ("human", """Review the research report below and evaluate it.

Score these criteria:
- Factual accuracy and support from the supplied research: 35%
- Coverage and analysis of the topic: 30%
- Organization and clarity: 20%
- Source quality and citation completeness: 15%

Use these score anchors:
- 9–10: excellent, well-supported work with only minor shortcomings
- 7–8: solid report with useful coverage and evidence, but some clear improvements needed
- 5–6: mixed quality with significant gaps or weak support
- 3–4: major factual, evidence, or coverage problems
- 0–2: largely unreliable, incomplete, or unusable    

Report:
{report}

Respond in this exact format:

Score: X/10

Strengths:
- ...
- ...

Areas to Improve:
- ...
- ...

One line verdict:
..."""),
])

critic_chain = critic_prompt | llm | StrOutputParser()

