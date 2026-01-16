#!/usr/bin/env python3
"""
Example: Log Analysis with Agent Gateway

This example demonstrates how to use the Agent Gateway for AI-assisted log analysis.
The agent automatically orchestrates log fetching and summarization based on
natural language queries.

Prerequisites:
- Snowflake account with log data table
- Log table with columns: timestamp, service_name, log_level, message
- Python environment with orchestration-framework installed
"""

from agent_gateway import Agent
from agent_gateway.tools.log_analysis import create_log_analysis_tools
from snowflake.snowpark import Session
import os


def main():
    """
    Example log analysis workflow using Agent Gateway.
    
    This demonstrates:
    1. Setting up log analysis tools
    2. Configuring the agent with log analysis tools
    3. Querying logs with natural language
    4. The planner automatically orchestrating: fetch_logs -> summarize_logs -> fuse
    """
    
    # Create Snowflake session
    # Replace with your actual connection parameters
    connection_parameters = {
        "account": os.getenv("SNOWFLAKE_ACCOUNT", "your_account"),
        "user": os.getenv("SNOWFLAKE_USER", "your_user"),
        "password": os.getenv("SNOWFLAKE_PASSWORD", "your_password"),
        "role": os.getenv("SNOWFLAKE_ROLE", "your_role"),
        "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "your_warehouse"),
        "database": os.getenv("SNOWFLAKE_DATABASE", "your_database"),
        "schema": os.getenv("SNOWFLAKE_SCHEMA", "your_schema"),
    }
    
    print("Creating Snowflake session...")
    session = Session.builder.configs(connection_parameters).create()
    
    # Create log analysis tools
    # The fetch_logs tool performs read-only SQL queries to fetch logs
    # The summarize_logs tool performs post-processing and summarization
    print("Creating log analysis tools...")
    fetch_tool, summarize_tool = create_log_analysis_tools(
        table_name="logs.service_events",  # Replace with your log table name
        connection=session,
        fetch_tool_name="fetch_logs",
        summarizer_tool_name="summarize_logs",
    )
    
    # Initialize agent with log analysis tools
    # The planner will automatically chain these tools based on queries
    print("Initializing Agent Gateway...")
    agent = Agent(
        snowflake_connection=session,
        tools=[fetch_tool, summarize_tool],
        max_retries=2,
        planner_llm="mistral-large2",
        agent_llm="mistral-large2",
    )
    
    print("\n" + "=" * 80)
    print("LOG ANALYSIS EXAMPLES")
    print("=" * 80)
    print("\nThe planner automatically orchestrates:")
    print("  1. fetch_logs (extracts service name, time window, error level from query)")
    print("  2. summarize_logs (normalizes, aggregates, and summarizes log data)")
    print("  3. fuse (generates final answer)")
    print("\n" + "-" * 80 + "\n")
    
    # Example 1: Service-specific error analysis
    print("Example 1: Service-specific error analysis")
    print("Query: 'Summarize payment service errors in the last 2 hours'")
    print("-" * 80)
    
    try:
        result1 = agent("Summarize payment service errors in the last 2 hours")
        print(result1["output"])
    except Exception as e:
        print(f"Error: {str(e)}")
    
    print("\n" + "=" * 80 + "\n")
    
    # Example 2: Time-based analysis
    print("Example 2: Time-based analysis")
    print("Query: 'What errors occurred in the last hour?'")
    print("-" * 80)
    
    try:
        result2 = agent("What errors occurred in the last hour?")
        print(result2["output"])
    except Exception as e:
        print(f"Error: {str(e)}")
    
    print("\n" + "=" * 80 + "\n")
    
    # Example 3: General log analysis
    print("Example 3: General log analysis")
    print("Query: 'Analyze authentication service logs from the past 30 minutes'")
    print("-" * 80)
    
    try:
        result3 = agent("Analyze authentication service logs from the past 30 minutes")
        print(result3["output"])
    except Exception as e:
        print(f"Error: {str(e)}")
    
    print("\n" + "=" * 80)
    print("Log analysis complete!")
    print("=" * 80)


if __name__ == "__main__":
    main()

