# 🚀 Agentic Orchestration Framework

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-Apache%202.0-green.svg)](LICENSE)

> **Intelligent orchestration for Snowflake data tools** - Automatically route queries to the right tool, every time.

The Agent Gateway is an agentic orchestration framework that offers native support for Snowflake tools. Instead of requiring users or developers to manually choose between RAG with Cortex Search or Text2SQL with Cortex Analyst, the Agent Gateway intelligently orchestrates requests to the appropriate tool using LLM-based planning.

---

## 📋 Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Quick Start](#-quick-start)
- [Installation](#installation)
- [Tool Configuration](#tool-configuration)
- [Use Cases](#-use-cases)
- [Log Analysis](#-log-analysis)
- [Architecture](#-architecture)
- [Coming Soon](#-coming-soon)
- [FAQs](#-frequently-asked-questions)
- [Contributing](#-contributing)

---

## 🎯 Overview

The Agent Gateway intelligently routes natural language queries to the most appropriate Snowflake tool, eliminating the need for manual tool selection. It supports multi-step, multi-tool workflows with parallel function calling, automatically creating execution plans based on your query intent.

### Core Capabilities

- **🤖 Intelligent Routing**: LLM-based planner automatically selects the right tool for each query
- **🔗 Multi-Tool Orchestration**: Seamlessly chain multiple tools together in complex workflows
- **⚡ Parallel Execution**: Execute independent tool calls in parallel for maximum efficiency
- **📊 Native Snowflake Integration**: Built-in support for Cortex Search, Cortex Analyst, Python, and SQL tools
- **🔍 Log Analysis**: AI-assisted log analysis with automatic incident summarization

---

## ✨ Features

### Supported Tool Types

The Agent Gateway can be configured to work with 4 types of tools:

| Tool Type | Use Case | Access Pattern |
|-----------|----------|----------------|
| **Cortex Search Tool** | Unstructured data analysis | RAG (Retrieval-Augmented Generation) |
| **Cortex Analyst Tool** | Structured data analysis | Text2SQL |
| **Python Tool** | Custom operations (APIs, transformations) | Arbitrary Python execution |
| **SQL Tool** | Custom SQL pipelines | Direct SQL query execution |

### Key Capabilities

- ✅ **Multi-step workflows**: Chain tools together automatically
- ✅ **Parallel execution**: Run independent tools simultaneously
- ✅ **Natural language queries**: Just ask in plain English
- ✅ **Automatic tool selection**: No need to specify which tool to use
- ✅ **Flexible configuration**: Mix and match multiple tools of the same type
- ✅ **Production-ready**: Error handling, logging, and retry mechanisms

---

## 🚀 Quick Start

### 1. Installation

```bash
pip install orchestration-framework
```

**System Requirements:**
- Python 3.10 or 3.11
- Snowflake account with Cortex capabilities

> **📝 Note for Mac Users**: If you encounter SSL certificate issues, locate and run the "Install Certificates.command" file in your Python installation directory. See [this thread](https://github.com/python/cpython/issues/87570#issuecomment-1093904961) for details.

### 2. Basic Usage

```python
from agent_gateway import Agent
from agent_gateway.tools import CortexSearchTool, CortexAnalystTool
from snowflake.snowpark import Session

# Create Snowflake session
session = Session.builder.create()

# Configure tools
search_tool = CortexSearchTool(
    service_name="MY_SEARCH_SERVICE",
    service_topic="Company documentation",
    data_description="Internal knowledge base",
    retrieval_columns=["CHUNK"],
    snowflake_connection=session,
)

analyst_tool = CortexAnalystTool(
    semantic_model="my_model.yaml",
    stage="ANALYST",
    service_topic="Business metrics",
    data_description="Sales and revenue data",
    snowflake_connection=session,
)

# Initialize agent
agent = Agent(
    snowflake_connection=session,
    tools=[search_tool, analyst_tool]
)

# Ask questions in natural language
result = agent("What is the revenue for Q1?")
print(result["output"])
```

For a complete walkthrough, see the [Quickstart Notebook](Quickstart.ipynb).

---

## Installation

### Prerequisites

- Python 3.10 or 3.11
- Snowflake account with Cortex capabilities
- Virtual environment (recommended)

### Install from PyPI

```bash
pip install orchestration-framework
```

### Install with Optional Dependencies

```bash
# With Trulens integration for observability
pip install orchestration-framework[trulens]

# With MCP support
pip install orchestration-framework[fastmcp]
```

### Generate Demo Services

To follow along with the Quickstart notebook, generate demo services:

```python
from agent_gateway.tools.utils import generate_demo_services
from snowflake.snowpark import Session

session = Session.builder.create()
generate_demo_services(session)
```

---

## Tool Configuration

Tools must be configured with relevant metadata for the Agent Gateway to route requests appropriately.

> **💡 Tip**: Use specific and mutually exclusive language in your metadata descriptions to help the agent delegate work to the right tools.

### Cortex Search Tool

For unstructured data analysis using RAG:

```python
from agent_gateway.tools import CortexSearchTool

search_config = {
    "service_name": "SEC_SEARCH_SERVICE",
    "service_topic": "Snowflake's business, product offerings, and performance",
    "data_description": "Snowflake annual reports",
    "retrieval_columns": ["CHUNK"],
    "snowflake_connection": session,
    "k": 10,  # Number of results to retrieve
}

annual_reports = CortexSearchTool(**search_config)
```

### Cortex Analyst Tool

For structured data analysis using Text2SQL:

```python
from agent_gateway.tools import CortexAnalystTool

analyst_config = {
    "semantic_model": "sp500_semantic_model.yaml",
    "stage": "ANALYST",
    "service_topic": "S&P500 company and stock metrics",
    "data_description": "a table with stock and financial metrics about S&P500 companies",
    "snowflake_connection": session,
    "max_results": 5,  # Optional: limit results
}

sp500 = CortexAnalystTool(**analyst_config)
```

### Python Tool

For custom operations (API calls, transformations, etc.):

```python
from agent_gateway.tools import PythonTool
import requests

def get_html(url):
    response = requests.get(url)
    return response.text

web_crawler = PythonTool(
    python_func=get_html,
    tool_description="reads the html from a given URL or website",
    output_description="html of a webpage"
)
```

### SQL Tool

For custom SQL pipelines:

```python
from agent_gateway.tools import SQLTool

sql_query = '''
WITH CompanyMetrics AS (
    SELECT 
        LONGNAME,
        SECTOR,
        CURRENTPRICE,
        MARKETCAP
    FROM CUBE_TESTING.PUBLIC.SP500
)
SELECT * FROM CompanyMetrics
'''

custom_metrics = SQLTool(
    name="margin_eval",
    sql_query=sql_query,
    connection=session,
    tool_description="Calculates normalized metrics relative to SP500 average",
    output_description="Normalized company metrics"
)
```

### Agent Configuration

```python
from agent_gateway import Agent

# Combine all tools
tools = [annual_reports, sp500, web_crawler, custom_metrics]

# Initialize agent
agent = Agent(
    snowflake_connection=session,
    tools=tools,
    max_retries=2,              # Maximum replanning attempts
    planner_llm="mistral-large2",  # LLM for planning
    agent_llm="mistral-large2",    # LLM for execution
    memory=True                   # Enable conversation memory
)

# Use natural language queries
result = agent("What is the market cap of Apple?")
print(result["output"])
```

---

## 💼 Use Cases

### 1. Structured Data Queries (Text2SQL)

```python
# Automatically converts to SQL query
agent("What is the market cap of Microsoft?")
agent("Show me companies with EBITDA margin above 10%")
agent("What's the average stock price in the technology sector?")
```

### 2. Unstructured Data Queries (RAG)

```python
# Searches through documents
agent("What are the strategic plans for company X?")
agent("Summarize the latest product announcements")
agent("What do the annual reports say about financial performance?")
```

### 3. Custom Operations (Python Tools)

```python
# Executes custom Python functions
agent("Fetch and summarize this article: https://example.com/article")
agent("Call the weather API for San Francisco")
agent("Transform this data according to business rules")
```

### 4. Complex Multi-Tool Workflows

```python
# Automatically chains tools together
agent("Get stock data for Apple and then search for recent news about them")
agent("Analyze revenue trends and compare with industry reports")
```

---

## 🔍 Log Analysis

The Agent Gateway supports **AI-assisted log analysis** through a pair of orchestrated tools that work together automatically. The planner routes natural language queries to fetch logs and summarize incidents.

### Quick Start

```python
from agent_gateway import Agent
from agent_gateway.tools.log_analysis import create_log_analysis_tools
from snowflake.snowpark import Session

# Create log analysis tools
fetch_tool, summarize_tool = create_log_analysis_tools(
    table_name="logs.service_events",  # Your log table name
    connection=session
)

# Initialize agent
agent = Agent(
    snowflake_connection=session,
    tools=[fetch_tool, summarize_tool]
)

# Natural language query - planner handles tool chaining automatically
result = agent("Summarize payment service errors in the last 2 hours")
print(result["output"])
```

### How It Works

The planner automatically orchestrates the workflow:

1. **Query Parsing**: Extracts parameters from natural language:
   - Service name (e.g., "payment" from "payment service errors")
   - Time window (e.g., "2 hours" from "last 2 hours")
   - Error filtering (e.g., "errors" triggers error-only filtering)

2. **Tool Chaining**: Creates an execution plan:
   ```
   1. fetch_logs(service_name="payment", hours_ago=2, error_only=True)
   2. summarize_logs(log_data=$1)  # Uses output from step 1
   3. fuse()  # Final answer generation
   ```

3. **Summary Output**: Produces structured reports with:
   - ⏰ Time window analyzed
   - 📊 Top error types and frequencies
   - 🔍 Suspected root causes (inferred from patterns)
   - 💡 Recommended next steps for investigation

### Log Table Schema

The log analysis tools expect log tables with at minimum these columns:

**Required:**
- `timestamp` (TIMESTAMP_NTZ): Log event timestamp
- `service_name` (STRING): Service identifier
- `log_level` (STRING): Log level ('ERROR', 'WARN', 'INFO', etc.)
- `message` (STRING): Log message content

**Optional (for enhanced analysis):**
- `error_type` (STRING): Error classification
- `error_code` (STRING): Error code identifier
- `metadata` (OBJECT/VARIANT): Additional structured metadata

### Example Queries

```python
# Service-specific error analysis
agent("What errors occurred in the payment service over the last hour?")

# Time-based analysis
agent("Analyze all errors from the last 4 hours")

# Service and time combination
agent("Summarize authentication service errors in the last 30 minutes")

# General log analysis
agent("What's happening with the notification service logs from the past day?")
```

The planner routes each query through the appropriate tools, automatically chaining `fetch_logs` → `summarize_logs` → `fuse` to produce the final answer.

For more details, see the [Log Analysis Example](examples/log_analysis_example.py).

---

## 🏗️ Architecture

### How It Works

The Agent Gateway uses an **LLM Compiler** architecture to decompose user requests and generate execution plans:

1. **Planning Phase**: A dedicated planner LLM analyzes the user query and available tools to create an execution plan
2. **Task Graph**: The plan is converted into a graph of tasks with dependencies
3. **Parallel Execution**: Independent tasks are executed in parallel for efficiency
4. **Result Fusion**: Results are combined and processed through a fusion LLM to generate the final answer

### Key Components

- **Planner**: LLM that creates execution plans from natural language queries
- **Task Processor**: Manages task execution, dependencies, and parallelization
- **Tools**: Executable units (Cortex Search, Cortex Analyst, Python, SQL)
- **Fusion Agent**: LLM that combines tool outputs into final answers

### Architecture Benefits

- ✅ **Multi-hop reasoning**: Complex queries broken down into multiple steps
- ✅ **Parallel execution**: Independent tools run simultaneously
- ✅ **Automatic replanning**: System adapts if initial plan fails
- ✅ **Context awareness**: Memory mechanism maintains conversation context

**Research Foundation**: We leverage the LLM Compiler architecture from Berkeley AI Research Lab. See: Kim, S., Moon, S., Tabrizi, R., Lee, N., Mahoney, M. W., Keutzer, K., and Gholami, A. *An LLM Compiler for Parallel Function Calling*, 2024.

---

## 🔮 Coming Soon

We're actively working on expanding the framework with additional capabilities:

### 🛠️ DX Product Integration

**In Development**: Enhanced Developer Experience (DX) product integration to provide:

- 🎨 **Visual Tool Builder**: Interactive UI for configuring and testing tools
- 📈 **Query Analytics Dashboard**: Monitor agent performance and tool usage patterns
- 🔧 **Tool Template Library**: Pre-built tool templates for common use cases
- 🧪 **Testing Framework**: Built-in testing utilities for agent workflows
- 📚 **Interactive Documentation**: Context-aware help and examples

*Expected Release: Q2 2025*

### 🔄 CI/CD-Aware Orchestration

**In Development**: Native CI/CD pipeline integration to enable:

- 🔗 **Pipeline Integration**: Seamlessly integrate agents into CI/CD workflows
- ✅ **Automated Testing**: Agent-based test generation and validation
- 🚀 **Deployment Automation**: Automated tool deployment and versioning
- 📊 **Change Impact Analysis**: Analyze impact of code changes using agents
- 🔍 **Automated Code Review**: AI-assisted code review and suggestions
- 📝 **Documentation Generation**: Auto-generate documentation from code and queries

*Expected Release: Q3 2025*

---

## ❓ Frequently Asked Questions

### Where does the Agent Gateway run?

- This library is optimized for **client-side orchestration**. If you prefer a managed service that does the orchestration inside of Snowflake, we recommend using the [Snowflake Cortex Agent API](https://docs.snowflake.com/en/developer-guide/cortex/agents).

### Can I use the Agent Gateway within SPCS or a Snowflake Notebook?

Yes! The Agent Gateway can run in SPCS and Snowflake notebooks. To install the library directly from GitHub or PyPI, you must enable a network rule with an external access integration:

```sql
CREATE NETWORK RULE agent_network_rule
MODE = EGRESS
TYPE = HOST_PORT
VALUE_LIST = ('github.com', 'pypi.org');

CREATE EXTERNAL ACCESS INTEGRATION agent_network_int
ALLOWED_NETWORK_RULES = (agent_network_rule)
ENABLED = true;
```

### Does the Agent Gateway work with a Streamlit UI?

Yes! See the [demo app](https://github.com/Snowflake-Labs/orchestration-framework/blob/main/demo_app/demo_app.py) for an example Streamlit app that uses the Agent Gateway for orchestration across Cortex Search, Cortex Analyst, and Python tools. You can run the app on Streamlit in Snowflake or in SPCS.

### How does authentication work?

The Agent Gateway and its tools take an authenticated Snowpark connection. Just create your session object with your standard [connection parameters](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/snowpark/api/snowflake.snowpark.Session).

### Can I use multiple tools of the same type?

Yes! You can connect multiple tools of the same type to the Agent Gateway:

```python
search_one = CortexSearchTool(**search_one_config)
search_two = CortexSearchTool(**search_two_config)
analyst_one = CortexAnalystTool(**analyst_one_config)
analyst_two = CortexAnalystTool(**analyst_two_config)

agent = Agent(
    snowflake_connection=session,
    tools=[search_one, search_two, analyst_one, analyst_two]
)
```

### Can I use tools from different accounts or schemas?

Yes. The Cortex Analyst and Cortex Search tools take in a Snowpark session as input. This allows users to use different sessions/accounts in the same gateway agent.

### How can I see which tools are being used?

The Agent Gateway logger is set to **INFO** level by default. This allows you to view which tools are being used to answer your question. For more detailed logging and visibility into intermediary results of the tool calls, set `LOGGING_LEVEL=DEBUG`.

### I'm not getting any results. How do I debug this?

1. **Validate tool configuration**: Run each tool in isolation:
   ```python
   import asyncio
   asyncio.run(my_cortex_search_tool("This is a sample cortex search question"))
   ```

2. **Enable debug logging**: Set `LOGGING_LEVEL=DEBUG` to see detailed execution traces

3. **Use Trulens integration**: For more detailed logging and traces, consider using the native Trulens integration:
   ```bash
   pip install orchestration-framework[trulens]
   ```
   Then use the `TruAgent` class as outlined in the quickstart.

---

## 🤝 Contributing

We welcome contributions! Here's how you can help:

1. **Report Issues**: Found a bug? Have a feature request? [Open an issue](https://github.com/Snowflake-Labs/orchestration-framework/issues)
2. **Submit Pull Requests**: Improve the codebase by submitting PRs
3. **Share Examples**: Contribute use cases and examples to help others

### Getting Help

- **Documentation**: Check the [Quickstart Notebook](Quickstart.ipynb) for detailed examples
- **GitHub Issues**: Search existing issues or create a new one
- **GitHub Issues**: Report issues or ask questions via GitHub Issues

---

## 📄 License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- Built on the **LLM Compiler** architecture from Berkeley AI Research Lab
- Powered by **Snowflake Cortex** for intelligent data operations
- Inspired by the community's need for intelligent tool orchestration

---

**Made with ❤️ - Built on Snowflake's Agentic Orchestration Framework**

> **Note**: This project is based on the original Agentic Orchestration Framework by Snowflake Labs. Snowflake attribution is maintained in acknowledgment of the original work.
