# Copyright 2025
# SPDX-License-Identifier: Apache-2.0
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
# http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing, software
# distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Log Analysis Tools for Agent Gateway

This module provides tools for analyzing log data through the agent orchestration framework.
The tools are designed to work together:
- fetch_logs (PythonTool): Performs read-only SQL queries to fetch log records with dynamic filtering
- summarize_logs (PythonTool): Normalizes, aggregates, and summarizes log data into structured reports

The agent planner automatically chains these tools based on natural language queries:
1. Planner extracts parameters (service name, time window, error level) from user query
2. fetch_logs executes read-only SQL to retrieve logs matching the criteria
3. summarize_logs processes the fetched logs to produce incident summaries
4. fuse() generates the final answer from the summarized data

Note: We use PythonTool for fetching (rather than SQLTool directly) because SQLTool doesn't
support dynamic parameters. The fetch_logs tool generates and executes SQL queries (read-only)
based on parameters extracted by the planner from natural language queries.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union

import pandas as pd
from snowflake.connector.connection import SnowflakeConnection
from snowflake.snowpark import Session

from agent_gateway.tools.logger import gateway_logger
from agent_gateway.tools.snowflake_tools import PythonTool, SQLTool
from agent_gateway.tools.utils import _get_connection


def generate_log_fetch_sql(
    table_name: str,
    service_name: Optional[str] = None,
    hours_ago: Optional[int] = None,
    error_only: bool = False,
) -> str:
    """
    Generate SQL query to fetch log records from a log table.
    
    This function creates a read-only SQL query that filters logs based on:
    - Service name (if provided)
    - Time window (if provided, defaults to last 2 hours)
    - Error level (if error_only is True)
    
    Args:
        table_name: Name of the log table in Snowflake (e.g., "logs.service_events")
        service_name: Optional service name to filter by
        hours_ago: Optional number of hours to look back (defaults to 2 if None)
        error_only: If True, filter to error-level logs only
        
    Returns:
        SQL query string ready for SQLTool execution
        
    Note:
        This assumes the log table has at minimum:
        - timestamp (TIMESTAMP_NTZ)
        - service_name (STRING)
        - log_level (STRING: 'ERROR', 'WARN', 'INFO', etc.)
        - message (STRING)
        Additional columns are preserved in the output.
    """
    if hours_ago is None:
        hours_ago = 2
    
    # Build WHERE conditions
    conditions = []
    
    # Time window condition
    # The planner will extract time window from natural language and pass to this tool
    if hours_ago is not None:
        conditions.append(
            f"timestamp >= DATEADD(hour, -{hours_ago}, CURRENT_TIMESTAMP())"
        )
    
    # Service filter - planner extracts service name from query
    if service_name:
        # Handle case-insensitive matching
        conditions.append(f"UPPER(service_name) = UPPER('{service_name}')")
    
    # Error-only filter
    if error_only:
        conditions.append("UPPER(log_level) = 'ERROR'")
    
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    
    # Build SQL query - read-only SELECT only
    sql = f"""
    SELECT 
        timestamp,
        service_name,
        log_level,
        message,
        COALESCE(error_type, 'UNKNOWN') as error_type,
        COALESCE(error_code, '') as error_code,
        COALESCE(metadata, '{{}}') as metadata
    FROM {table_name}
    {where_clause}
    ORDER BY timestamp DESC
    LIMIT 10000
    """
    
    return sql.strip()


def summarize_logs(log_data: Union[str, Dict, pd.DataFrame]) -> str:
    """
    Normalize, aggregate, and summarize log data to produce a structured incident report.
    
    This function takes log data (typically from SQLTool output) and produces:
    - Time window analyzed
    - Top error types and frequencies
    - Suspected root causes (inferred from patterns)
    - Recommended next steps for investigation
    
    Args:
        log_data: Log data from SQLTool, can be:
            - String (JSON representation)
            - Dict (structured data)
            - pandas DataFrame (direct SQL result)
            
    Returns:
        Structured summary string with analysis results
        
    Note:
        This is designed to be called by the agent planner after SQLTool fetches logs.
        The planner chains: SQLTool (fetch) -> PythonTool (summarize) -> fuse (final answer)
    """
    try:
        # Normalize input to DataFrame
        if isinstance(log_data, str):
            # Try parsing as JSON first
            try:
                data = json.loads(log_data)
                if isinstance(data, dict) and "output" in data:
                    # SQLTool returns {"output": DataFrame/result, "sources": {...}}
                    output = data["output"]
                    if isinstance(output, str):
                        # If output is string, try parsing again
                        output = json.loads(output)
                    log_data = output
                else:
                    log_data = data
            except (json.JSONDecodeError, ValueError):
                # Not JSON, treat as raw string
                return _create_summary_from_raw_string(log_data)
        
        if isinstance(log_data, dict):
            # Convert dict to DataFrame
            if "output" in log_data:
                log_data = log_data["output"]
            if isinstance(log_data, dict) and isinstance(list(log_data.values())[0], list):
                # Dict of lists (columnar format)
                df = pd.DataFrame(log_data)
            else:
                # Single record or other format
                return _create_summary_from_single_record(log_data)
        elif isinstance(log_data, pd.DataFrame):
            df = log_data
        else:
            return _create_summary_from_raw_string(str(log_data))
        
        if df.empty:
            return _create_empty_summary()
        
        # Normalize column names (handle case variations)
        df.columns = df.columns.str.upper()
        
        # Ensure required columns exist
        required_cols = ["TIMESTAMP", "SERVICE_NAME", "LOG_LEVEL", "MESSAGE"]
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            gateway_logger.log(
                "WARN",
                f"Missing columns in log data: {missing_cols}. Available: {df.columns.tolist()}",
            )
            # Use available columns
            df = df.copy()
            for col in missing_cols:
                df[col] = None
        
        # Convert timestamp if present
        if "TIMESTAMP" in df.columns and df["TIMESTAMP"].notna().any():
            try:
                df["TIMESTAMP"] = pd.to_datetime(df["TIMESTAMP"])
            except Exception:
                pass
        
        # Aggregate and summarize
        return _create_summary_from_dataframe(df)
        
    except Exception as e:
        gateway_logger.log("ERROR", f"Error summarizing logs: {str(e)}")
        return f"Error during log summarization: {str(e)}\n\nRaw data preview: {str(log_data)[:500]}"


def _create_summary_from_dataframe(df: pd.DataFrame) -> str:
    """Create structured summary from normalized DataFrame."""
    # Time window
    if "TIMESTAMP" in df.columns and df["TIMESTAMP"].notna().any():
        time_min = df["TIMESTAMP"].min()
        time_max = df["TIMESTAMP"].max()
        time_window = f"{time_min} to {time_max}"
        total_duration = time_max - time_min
        duration_str = f"({total_duration})"
    else:
        time_window = "Unknown time range"
        duration_str = ""
    
    # Total records
    total_records = len(df)
    
    # Service breakdown
    if "SERVICE_NAME" in df.columns:
        service_counts = df["SERVICE_NAME"].value_counts().head(5).to_dict()
        services_str = "\n".join(
            [f"  - {svc}: {cnt} events" for svc, cnt in service_counts.items()]
        )
    else:
        services_str = "  - Service information not available"
    
    # Log level breakdown
    if "LOG_LEVEL" in df.columns:
        level_counts = df["LOG_LEVEL"].value_counts().to_dict()
        levels_str = "\n".join(
            [f"  - {level}: {count} events" for level, count in sorted(level_counts.items())]
        )
        error_count = level_counts.get("ERROR", 0) + level_counts.get("error", 0)
    else:
        levels_str = "  - Log level information not available"
        error_count = 0
    
    # Error type analysis (if available)
    error_patterns = []
    if "ERROR_TYPE" in df.columns and error_count > 0:
        error_types = df[df["LOG_LEVEL"].str.upper() == "ERROR"]["ERROR_TYPE"].value_counts().head(5)
        if not error_types.empty:
            error_patterns = [
                f"  - {err_type}: {count} occurrences" for err_type, count in error_types.items()
            ]
    
    # Pattern-based root cause inference
    root_causes = _infer_root_causes(df)
    
    # Recommended next steps
    recommendations = _generate_recommendations(df, error_count, root_causes)
    
    # Build structured summary
    summary = f"""LOG ANALYSIS SUMMARY
{'=' * 80}

TIME WINDOW ANALYZED:
  {time_window} {duration_str}

OVERVIEW:
  - Total log records: {total_records}
  - Error events: {error_count}
  - Warning events: {level_counts.get('WARN', 0) + level_counts.get('warn', 0)}

SERVICE BREAKDOWN:
{services_str}

LOG LEVEL DISTRIBUTION:
{levels_str}"""
    
    if error_patterns:
        summary += f"""

TOP ERROR TYPES:
{chr(10).join(error_patterns)}"""
    
    if root_causes:
        summary += f"""

SUSPECTED ROOT CAUSES (inferred from patterns):
{chr(10).join([f'  - {cause}' for cause in root_causes])}"""
    
    if recommendations:
        summary += f"""

RECOMMENDED NEXT STEPS:
{chr(10).join([f'  - {rec}' for rec in recommendations])}"""
    
    summary += "\n" + "=" * 80
    
    return summary


def _infer_root_causes(df: pd.DataFrame) -> List[str]:
    """
    Infer potential root causes from log patterns.
    
    This analyzes patterns in the log data (error clustering, time patterns,
    service correlations) to suggest root causes without guessing.
    """
    causes = []
    
    try:
        # Pattern 1: Error spike pattern (many errors in short time)
        if "TIMESTAMP" in df.columns and "LOG_LEVEL" in df.columns:
            error_df = df[df["LOG_LEVEL"].str.upper() == "ERROR"].copy()
            if len(error_df) > 10:
                # Group by minute
                error_df["minute"] = error_df["TIMESTAMP"].dt.floor("min")
                errors_per_minute = error_df.groupby("minute").size()
                max_errors = errors_per_minute.max()
                if max_errors > 5:
                    causes.append(
                        f"Error spike detected: {max_errors} errors in a single minute, "
                        "suggesting potential cascading failure or service overload"
                    )
        
        # Pattern 2: Service-specific errors
        if "SERVICE_NAME" in df.columns and "LOG_LEVEL" in df.columns:
            error_by_service = (
                df[df["LOG_LEVEL"].str.upper() == "ERROR"]
                .groupby("SERVICE_NAME")
                .size()
                .sort_values(ascending=False)
            )
            if not error_by_service.empty and error_by_service.iloc[0] > 5:
                top_service = error_by_service.index[0]
                causes.append(
                    f"Service-specific issue: {top_service} has {error_by_service.iloc[0]} errors, "
                    "indicating potential service degradation"
                )
        
        # Pattern 3: Repeated error messages (indicates persistent issue)
        if "MESSAGE" in df.columns and "LOG_LEVEL" in df.columns:
            error_messages = (
                df[df["LOG_LEVEL"].str.upper() == "ERROR"]["MESSAGE"]
                .value_counts()
                .head(3)
            )
            for msg, count in error_messages.items():
                if count >= 3:
                    msg_preview = msg[:100] + "..." if len(msg) > 100 else msg
                    causes.append(
                        f"Repeated error pattern: '{msg_preview}' appears {count} times, "
                        "suggesting systemic issue requiring investigation"
                    )
                    break  # Only include top pattern to avoid noise
        
        # Pattern 4: Error code clustering
        if "ERROR_CODE" in df.columns:
            error_codes = (
                df[df["ERROR_CODE"].notna() & (df["ERROR_CODE"] != "")]
                ["ERROR_CODE"]
                .value_counts()
                .head(3)
            )
            if not error_codes.empty and error_codes.iloc[0] >= 3:
                causes.append(
                    f"Error code clustering: {error_codes.index[0]} appears {error_codes.iloc[0]} times, "
                    "indicating specific failure mode"
                )
    
    except Exception as e:
        gateway_logger.log("DEBUG", f"Error inferring root causes: {str(e)}")
    
    return causes[:3]  # Limit to top 3 to avoid information overload


def _generate_recommendations(
    df: pd.DataFrame, error_count: int, root_causes: List[str]
) -> List[str]:
    """Generate actionable recommendations based on analysis."""
    recommendations = []
    
    if error_count == 0:
        recommendations.append("No errors detected in the time window - monitor for patterns")
        return recommendations
    
    if error_count > 10:
        recommendations.append(
            "High error rate detected - check service health dashboards and recent deployments"
        )
    
    if "SERVICE_NAME" in df.columns:
        error_by_service = (
            df[df["LOG_LEVEL"].str.upper() == "ERROR"]["SERVICE_NAME"].value_counts()
        )
        if not error_by_service.empty:
            recommendations.append(
                f"Focus investigation on {error_by_service.index[0]} service (highest error count)"
            )
    
    if "ERROR_CODE" in df.columns:
        error_codes = (
            df[df["ERROR_CODE"].notna() & (df["ERROR_CODE"] != "")]
            ["ERROR_CODE"]
            .value_counts()
            .head(1)
        )
        if not error_codes.empty:
            recommendations.append(
                f"Review documentation for error code {error_codes.index[0]} "
                "to understand failure mode"
            )
    
    recommendations.append(
        "Check recent code deployments or infrastructure changes in the time window"
    )
    recommendations.append(
        "Review correlated metrics (CPU, memory, network) for affected services"
    )
    
    return recommendations[:5]  # Limit to 5 recommendations


def _create_summary_from_raw_string(data: str) -> str:
    """Fallback summary for non-structured data."""
    return f"""LOG ANALYSIS SUMMARY
{'=' * 80}

Unable to parse log data in structured format. Raw data preview:

{data[:1000]}

{'=' * 80}
Note: For structured analysis, ensure logs are in tabular format with columns:
timestamp, service_name, log_level, message
"""


def _create_summary_from_single_record(data: Dict) -> str:
    """Create summary from single log record."""
    return f"""LOG ANALYSIS SUMMARY
{'=' * 80}

Single log record found:

{json.dumps(data, indent=2, default=str)}

{'=' * 80}
"""


def _create_empty_summary() -> str:
    """Create summary when no logs found."""
    return """LOG ANALYSIS SUMMARY
================================================================================

No log records found in the specified time window.

POSSIBLE REASONS:
  - Time window may be too narrow
  - Service name filter may be incorrect
  - Logs may not be available in the specified table
  - No errors occurred in the time window (if filtering for errors)

RECOMMENDED NEXT STEPS:
  - Expand the time window for analysis
  - Verify service name and table name
  - Check if logs are being ingested correctly

================================================================================
"""


def _execute_log_fetch_query(
    table_name: str,
    connection: Union[Session, SnowflakeConnection],
    service_name: Optional[str] = None,
    hours_ago: int = 2,
    error_only: bool = False,
) -> Dict[str, Any]:
    """
    Internal helper to execute log fetch SQL query.
    
    This performs the actual SQL execution for fetching logs with dynamic filtering.
    It is used by the closure created in create_log_fetch_tool.
    """
    # Normalize connection
    conn = _get_connection(connection)
    
    # Generate SQL query with provided parameters
    sql_query = generate_log_fetch_sql(
        table_name=table_name,
        service_name=service_name,
        hours_ago=hours_ago,
        error_only=error_only,
    )
    
    gateway_logger.log("DEBUG", f"Executing log fetch query: {sql_query}")
    
    try:
        # Execute read-only SELECT query
        cursor = conn.cursor()
        result = cursor.execute(sql_query).fetch_pandas_all()
        cursor.close()
        
        gateway_logger.log(
            "DEBUG", f"Fetched {len(result)} log records from {table_name}"
        )
        
        # Return in format expected by agent tools
        return {
            "output": result,
            "sources": {
                "tool_type": "log_fetch",
                "tool_name": "fetch_logs",
                "metadata": [
                    {
                        "table": table_name,
                        "service": service_name,
                        "hours_ago": hours_ago,
                        "error_only": error_only,
                        "record_count": len(result),
                    }
                ],
            },
        }
    except Exception as e:
        gateway_logger.log("ERROR", f"Error fetching logs: {str(e)}")
        raise


def create_log_fetch_tool(
    table_name: str,
    connection: Union[Session, SnowflakeConnection],
    tool_name: str = "fetch_logs",
) -> PythonTool:
    """
    Create a PythonTool instance for fetching log records with dynamic filtering.
    
    This creates a PythonTool that generates and executes SQL queries based on
    parameters extracted from natural language queries. The tool performs read-only
    database access to fetch logs.
    
    Args:
        table_name: Name of the log table (e.g., "logs.service_events")
        connection: Snowflake connection object
        tool_name: Name for the tool (default: "fetch_logs")
        
    Returns:
        PythonTool instance configured for log fetching
        
    Usage:
        The planner will interpret queries like "Summarize payment service errors
        in the last 2 hours" and extract:
        - service_name: "payment"
        - hours_ago: 2
        - error_only: True
        
        Then call: fetch_logs(service_name="payment", hours_ago=2, error_only=True)
    """
    # Normalize connection
    conn = _get_connection(connection)
    
    # Create a closure function with table_name and connection bound
    # This allows the planner to extract parameters from natural language queries
    # and pass them to this function dynamically
    def fetch_logs(
        service_name: Optional[str] = None,
        hours_ago: int = 2,
        error_only: bool = False,
    ) -> Dict[str, Any]:
        """
        Fetch logs with dynamic filtering - parameters extracted by planner from natural language.
        
        The planner extracts these parameters from queries like:
        "Summarize payment service errors in the last 2 hours"
        - service_name: "payment"
        - hours_ago: 2
        - error_only: True
        """
        return _execute_log_fetch_query(
            table_name=table_name,
            connection=conn,
            service_name=service_name,
            hours_ago=hours_ago,
            error_only=error_only,
        )
    
    return PythonTool(
        python_func=fetch_logs,
        tool_description=(
            f"Fetches log records from {table_name} table with dynamic filtering. "
            "Extracts service name, time window (hours), and error level from natural language queries. "
            "Performs read-only SELECT queries to retrieve structured log data with timestamp, "
            "service_name, log_level, message, error_type, error_code, and metadata columns."
        ),
        output_description=(
            "Structured log data in tabular format ready for analysis. "
            "Returns DataFrame/dict with timestamp, service_name, log_level, message, "
            "error_type, error_code, and metadata columns."
        ),
    )


def create_log_summarizer_tool(tool_name: str = "summarize_logs") -> PythonTool:
    """
    Create a PythonTool instance for summarizing log data.
    
    This tool takes log data (typically from fetch_logs SQLTool) and produces
    a structured summary with error patterns, root causes, and recommendations.
    
    Args:
        tool_name: Name for the tool (default: "summarize_logs")
        
    Returns:
        PythonTool instance configured for log summarization
        
    Usage:
        The planner automatically chains this after fetch_logs:
        1. fetch_logs() -> returns log data
        2. summarize_logs(log_data=$1) -> returns structured summary
        3. fuse() -> final answer to user
    """
    return PythonTool(
        python_func=summarize_logs,
        tool_description=(
            "Analyzes and summarizes log data to produce incident reports. "
            "Normalizes log data, aggregates error patterns, infers root causes from patterns, "
            "and provides actionable recommendations for investigation."
        ),
        output_description=(
            "Structured summary with: time window analyzed, error type frequencies, "
            "suspected root causes (pattern-based), and recommended next steps."
        ),
    )


def create_log_analysis_tools(
    table_name: str,
    connection: Union[Session, SnowflakeConnection],
    fetch_tool_name: str = "fetch_logs",
    summarizer_tool_name: str = "summarize_logs",
) -> tuple[PythonTool, PythonTool]:
    """
    Create a pair of tools for end-to-end log analysis.
    
    This factory function creates both a PythonTool for fetching logs (which performs
    read-only SQL queries) and a PythonTool for summarizing that work together through
    the agent planner. The planner automatically chains them: fetch -> summarize -> fuse.
    
    Args:
        table_name: Name of the log table in Snowflake
        connection: Snowflake connection object
        fetch_tool_name: Name for the fetch tool (default: "fetch_logs")
        summarizer_tool_name: Name for the summarizer tool (default: "summarize_logs")
        
    Returns:
        Tuple of (PythonTool, PythonTool) ready to be added to agent tools list.
        First tool (fetch_logs) performs read-only SQL queries to fetch logs.
        Second tool (summarize_logs) performs post-processing and summarization.
        
    Example:
        >>> from agent_gateway import Agent
        >>> from agent_gateway.tools.log_analysis import create_log_analysis_tools
        >>> 
        >>> fetch_tool, summarize_tool = create_log_analysis_tools(
        ...     table_name="logs.service_events",
        ...     connection=session
        ... )
        >>> 
        >>> agent = Agent(
        ...     snowflake_connection=session,
        ...     tools=[fetch_tool, summarize_tool]
        ... )
        >>> 
        >>> # Natural language query - planner handles tool chaining
        >>> result = agent("Summarize payment service errors in the last 2 hours")
    """
    fetch_tool = create_log_fetch_tool(
        table_name=table_name,
        connection=connection,
        tool_name=fetch_tool_name,
    )
    
    summarize_tool = create_log_summarizer_tool(tool_name=summarizer_tool_name)
    
    gateway_logger.log(
        "INFO",
        f"Log analysis tools created: {fetch_tool_name}, {summarizer_tool_name}",
    )
    
    return fetch_tool, summarize_tool

