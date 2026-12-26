# ResearchMind

ResearchMind is a Streamlit app that uses specialized AI agents to search for information, read source pages, write a cited report, and review its quality.

![ResearchMind main page](assets/main-page.png)

## Features

- Research reports generated through a four-stage AI workflow.
- Reads up to three distinct web sources and includes source citations.
- Critic feedback with a score, strengths, and improvement suggestions.
- Retries transient service errors and displays a cooldown for rate limits.

## Research flow

1. **Search** finds recent web results for the topic.
2. **Reader** retrieves and extracts content from up to three distinct sources.
3. **Writer** creates a structured report with citations to the retrieved sources.
4. **Critic** evaluates the report and returns a score, strengths, and suggestions.

## Prerequisites

- Python 3.11 or newer
- Git
- An API key for an OpenAI or Groq model
- A Nimble API key for web search

## Setup

Follow these steps to run the app locally.

1. **Clone the repository**

```bash
git clone https://github.com/CHIRAG28S/Multi-Agent-Research-System.git
cd Multi-Agent-Research-System
```

2. **Create and activate a virtual environment**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, activate it with:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. **Install dependencies**

```bash
pip install -r requirements.txt
```

4. **Configure API keys**

Create a `.env` file in the project root:

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=your-model-name
OPENAI_API_KEY=your-openai-api-key
NIMBLE_API_KEY=your-nimble-api-key
```

Set `LLM_PROVIDER` and `LLM_MODEL` to a model available from the selected provider.

5. **Start the app**

```bash
streamlit run app.py
```

