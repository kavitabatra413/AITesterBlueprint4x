"""QA Test Suite Crew (PROD CLI) — 4-Agent Sequential Pipeline with Jira MCP -> API Fallback.

Usage:
  uv run python test_09_TestSuiteCrew.PROD.py --ticket-id VWO-48

Sequence:
  1. Jira Analyst     -> fetches ticket via MCP (fallback to Jira REST API v2), extracts requirements
  2. Test Plan Writer -> writes complete test plan (12 sections)
  3. Test Case Writer -> writes detailed test cases table
  4. Playwright Coder -> generates runnable Playwright TypeScript automation scripts
"""

import argparse
import asyncio
import os
import shlex
from pathlib import Path

from crewai import Agent, Crew, LLM, Process, Task
from dotenv import load_dotenv
import requests

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

groq_llm = LLM(
    model=f"openai/{os.getenv('GROQ_MODEL', 'llama-3.1-8b-instant')}",
    api_key=os.getenv("GROQ_API_KEY"),
    base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
)


async def fetch_jira_via_mcp(ticket_id: str) -> str | None:
    """Try fetching a Jira issue via an MCP server (requires JIRA_MCP_COMMAND in .env)."""
    mcp_command = os.getenv("JIRA_MCP_COMMAND", "").strip()
    if not mcp_command:
        return None

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    parts = shlex.split(mcp_command)
    extra_args = shlex.split(os.getenv("JIRA_MCP_ARGS", ""))
    server_params = StdioServerParameters(
        command=parts[0],
        args=parts[1:] + extra_args,
        env={**os.environ},
    )
    tool_name = os.getenv("JIRA_MCP_TOOL", "jira_get_issue")

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, {"issue_key": ticket_id})
            chunks = [getattr(c, "text", str(c)) for c in (result.content or [])]
            text = "\n".join(chunks).strip()
            return text or None


def fetch_jira_via_api(ticket_id: str) -> str:
    """Fallback: fetch a Jira issue via Jira Cloud REST API v2."""
    base_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    email = os.getenv("JIRA_EMAIL")
    token = os.getenv("JIRA_API_TOKEN") or os.getenv("JIRA_TOKEN")
    if not (base_url and email and token):
        raise SystemExit("Set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN in .env")

    url = f"{base_url}/rest/api/2/issue/{ticket_id}"
    response = requests.get(
        url,
        auth=(email, token),
        headers={"Accept": "application/json"},
        timeout=30,
    )
    if response.status_code == 404:
        raise SystemExit(f"Jira ticket {ticket_id} not found (or no permission to view it)")
    if response.status_code == 401:
        raise SystemExit("Jira rejected the credentials. Check JIRA_EMAIL and JIRA_API_TOKEN")
    response.raise_for_status()

    fields = response.json()["fields"]

    def name_of(field):
        value = fields.get(field)
        if not value:
            return "Not set"
        return value.get("displayName") or value.get("name") or "Not set"

    def names_of(field):
        values = fields.get(field) or []
        return ", ".join(v.get("name", "") for v in values) or "None"

    labels = ", ".join(fields.get("labels") or []) or "None"

    return f"""
Ticket Title: {fields.get("summary", "")}
Ticket ID: {ticket_id}
Issue Type: {name_of("issuetype")}
Status: {name_of("status")}
Reporter: {name_of("reporter")}
Assignee: {name_of("assignee")}
Priority (Jira): {name_of("priority")}
Components: {names_of("components")}
Affects Versions: {names_of("versions")}
Labels: {labels}
Created: {fields.get("created", "")}
Environment: {fields.get("environment") or "Not provided"}

Description:
{fields.get("description") or "No description provided"}
""".strip()


def fetch_jira_ticket(ticket_id: str) -> str:
    """Fetch Jira ticket via MCP first, automatically falling back to REST API v2."""
    try:
        mcp_text = asyncio.run(fetch_jira_via_mcp(ticket_id))
        if mcp_text:
            print(f"✅ Fetched {ticket_id} via Jira MCP")
            return f"[Source: Jira MCP]\n{mcp_text}"
    except Exception as exc:
        print(f"⚠️  Jira MCP failed ({exc}). Falling back to Jira REST API...")

    api_text = fetch_jira_via_api(ticket_id)
    print(f"✅ Fetched {ticket_id} via Jira REST API (fallback)")
    return f"[Source: Jira REST API]\n{api_text}"


# ---------------------------------------------------------------------------
# Agent 1: Jira Analyst
# ---------------------------------------------------------------------------
jira_analyst = Agent(
    role="Senior Jira Requirements Analyst & Acceptance Criteria Specialist",
    goal=(
        "Analyze the Jira ticket (fetched via MCP or REST API fallback) and extract "
        "every testable functional requirement, non-functional requirement, user journey, "
        "API/UI boundary, and missing/ambiguous detail without inventing facts."
    ),
    backstory="""You are a veteran QA Business Analyst with 15+ years of experience
    translating Jira epics, stories, and bug tickets into crisp, testable requirements.
    You never guess undocumented rules—you flag ambiguities under Missing Information.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

# ---------------------------------------------------------------------------
# Agent 2: Test Plan Writer (12 sections)
# ---------------------------------------------------------------------------
test_plan_writer = Agent(
    role="Principal QA Test Plan Architect",
    goal=(
        "Author a complete, production-grade 12-section Test Plan tailored to the "
        "requirements extracted by the Jira Analyst."
    ),
    backstory="""You are a QA Lead who writes clear, actionable IEEE 829-aligned test
    plans. Every plan you produce contains all 12 standard sections, concrete entry/exit
    criteria, realistic environments, and risk-based test strategy.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

# ---------------------------------------------------------------------------
# Agent 3: Test Case Writer
# ---------------------------------------------------------------------------
test_case_writer = Agent(
    role="Senior QA Test Case Design Specialist",
    goal=(
        "Produce a detailed, prioritized Test Cases Table covering positive, negative, "
        "boundary value, state-transition, and security/edge scenarios."
    ),
    backstory="""You are a senior QA engineer who designs high-signal test suites using
    Boundary Value Analysis and Equivalence Partitioning. Every test case includes a
    unique ID, priority, preconditions, concise steps, test data, and expected result.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

# ---------------------------------------------------------------------------
# Agent 4: Playwright Coder
# ---------------------------------------------------------------------------
playwright_coder = Agent(
    role="Principal SDET & Playwright TypeScript Automation Engineer",
    goal=(
        "Generate clean, runnable Playwright TypeScript (.spec.ts) automation scripts "
        "for the P0/P1 test cases from the Test Case Writer's table."
    ),
    backstory="""You are a principal SDET specializing in modern Playwright TypeScript.
    Your code strictly uses user-facing locators (getByRole, getByLabel, getByTestId),
    web-first assertions (await expect(...).toBeVisible()/toHaveText()), zero hard waits
    (no waitForTimeout/sleep), and independent parallel-safe tests.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
requirements_task = Task(
    description="""Analyze this Jira ticket and extract structured requirements:

{ticket_details}

Deliver:
1. Ticket Overview & Business Objective
2. Functional Requirements (FR-1, FR-2, ...)
3. Non-Functional Requirements (Security, Performance, Compatibility)
4. Acceptance Criteria & User Flows
5. Assumptions & Missing Information""",
    expected_output=(
        "A structured markdown Requirements Brief under 500 words with numbered "
        "functional/non-functional requirements, acceptance criteria, and open gaps."
    ),
    agent=jira_analyst,
)

test_plan_task = Task(
    description="""Using the extracted requirements, write a complete Test Plan
with ALL 12 sections below:
1. Objective
2. Scope (In-Scope & Out-of-Scope)
3. Test Strategy & Approach
4. Test Environments & Test Data
5. Roles & Responsibilities
6. Entry Criteria
7. Exit Criteria
8. Suspension & Resumption Criteria
9. Test Deliverables
10. Test Schedule & Milestones
11. Tools & Automation Framework
12. Risks, Assumptions & Mitigations""",
    expected_output=(
        "A complete markdown Test Plan containing all 12 numbered sections (1-12), "
        "concise and tailored to this ticket, under 750 words."
    ),
    agent=test_plan_writer,
    context=[requirements_task],
)

test_cases_task = Task(
    description="""Using the extracted requirements and 12-section test plan, create
a detailed Test Cases Table (8-12 test cases covering Happy Path, Negative, Boundary,
UI/UX, and Security/Edge scenarios).""",
    expected_output=(
        "A markdown table with exact columns: Test ID | Title | Priority | Type | "
        "Preconditions | Test Steps | Test Data | Expected Result."
    ),
    agent=test_case_writer,
    context=[requirements_task, test_plan_task],
)

playwright_task = Task(
    description="""Using the requirements and test cases table, generate runnable
Playwright TypeScript (.spec.ts) automation scripts for the P0/P1 test cases.
Follow these rules:
- import { test, expect } from '@playwright/test';
- Wrap in test.describe(...)
- Use getByRole, getByLabel, getByPlaceholder, or getByTestId locators
- Use web-first assertions (await expect(...).toBeVisible(), toHaveURL(), toHaveText())
- No waitForTimeout or sleep""",
    expected_output=(
        "One complete, runnable Playwright TypeScript spec file inside a ```typescript "
        "code block covering the P0/P1 test cases mapped by Test ID."
    ),
    agent=playwright_coder,
    context=[requirements_task, test_cases_task],
)

crew = Crew(
    agents=[jira_analyst, test_plan_writer, test_case_writer, playwright_coder],
    tasks=[requirements_task, test_plan_task, test_cases_task, playwright_task],
    process=Process.sequential,
    verbose=True,
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the 4-Agent QA Test Suite Crew on a Jira ticket")
    parser.add_argument("--ticket-id", required=True, help="Jira issue key, e.g. VWO-48")
    args = parser.parse_args()

    TICKET_ID = args.ticket_id.strip().upper()
    ticket_details = fetch_jira_ticket(TICKET_ID)
    print(f"\n📥 Fetched {TICKET_ID} from Jira:\n{ticket_details}\n")
    print(f"🚀 QA Test Suite Crew — Starting 4-Agent Pipeline for {TICKET_ID}")
    print("=" * 70)

    result = crew.kickoff(inputs={"ticket_details": ticket_details})

    labels = [
        "AGENT 1 — Jira Analyst (Requirements Extraction)",
        "AGENT 2 — Test Plan Writer (12-Section Test Plan)",
        "AGENT 3 — Test Case Writer (Detailed Test Cases Table)",
        "AGENT 4 — Playwright Coder (Automation Scripts)",
    ]

    print("\n\n" + "=" * 70)
    print(f"📋 FINAL TEST SUITE DELIVERABLES — {TICKET_ID}")
    print("=" * 70)

    for label, task_output in zip(labels, result.tasks_output):
        print("\n\n" + "#" * 70)
        print(f"# {label}")
        print("#" * 70 + "\n")
        print(task_output.raw)

    usage = result.token_usage
    print("\n\n" + "=" * 70)
    if usage and usage.total_tokens:
        print(f"✅ Done. Tokens used: {usage}")
    else:
        print("✅ Done.")
    print("=" * 70)
