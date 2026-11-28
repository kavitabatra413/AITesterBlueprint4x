"""QA Test Suite Crew — Standalone 4-Agent Sequential Pipeline.

Sequence:
  1. Jira Analyst     -> fetches ticket via MCP (fallback to Jira REST API), extracts requirements
  2. Test Plan Writer -> writes complete test plan (12 sections)
  3. Test Case Writer -> writes detailed test cases table
  4. Playwright Coder -> generates runnable Playwright TypeScript automation scripts
"""

import asyncio
import json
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

# Sample ticket used when running standalone without live Jira credentials
SAMPLE_TICKET = """
Ticket ID: VWO-101
Title: User Login with Remember Me and Account Lockout
Issue Type: Story
Priority (Jira): High
Environment: Web App (https://app.vwo.com), Chrome / Edge / Firefox

Description:
As a registered user, I want to log into app.vwo.com using my email and password,
with an optional "Remember Me" checkbox so my session stays active for 14 days.

Acceptance Criteria:
1. Valid email + valid password redirects to /dashboard within 3 seconds.
2. Invalid credentials display inline error: "Your email, password, IP address or location did not match".
3. Empty email or password disables or blocks form submission with field-level validation.
4. Checking "Remember Me" sets a persistent session cookie (14-day expiry); unchecking uses a session cookie.
5. 5 consecutive failed login attempts lock the account for 15 minutes and show a lockout message.
""".strip()


async def _fetch_via_mcp(ticket_id: str) -> str | None:
    """Attempt to fetch a Jira ticket using an MCP server (stdio or SSE).

    Configure JIRA_MCP_COMMAND (e.g. 'uvx mcp-atlassian') in .env to enable MCP.
    Returns plain text on success, or None to trigger REST API fallback.
    """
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


def _fetch_via_api(ticket_id: str) -> str:
    """Fallback: fetch Jira issue via Jira Cloud REST API v2."""
    base_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    email = os.getenv("JIRA_EMAIL")
    token = os.getenv("JIRA_API_TOKEN") or os.getenv("JIRA_TOKEN")
    if not (base_url and email and token):
        raise ValueError("Jira credentials missing (JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN)")

    response = requests.get(
        f"{base_url}/rest/api/2/issue/{ticket_id}",
        auth=(email, token),
        headers={"Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()
    fields = response.json()["fields"]

    def name_of(field):
        val = fields.get(field)
        return (val.get("displayName") or val.get("name") or "Not set") if val else "Not set"

    return (
        f"Ticket ID: {ticket_id}\n"
        f"Title: {fields.get('summary', '')}\n"
        f"Issue Type: {name_of('issuetype')}\n"
        f"Status: {name_of('status')}\n"
        f"Priority (Jira): {name_of('priority')}\n"
        f"Environment: {fields.get('environment') or 'Not provided'}\n\n"
        f"Description:\n{fields.get('description') or 'No description provided'}"
    )


def fetch_jira_ticket(ticket_id: str | None = None) -> str:
    """Fetch ticket via MCP first, fall back to Jira REST API, or use sample ticket."""
    if not ticket_id:
        print("ℹ️  No ticket ID provided — using built-in SAMPLE_TICKET.")
        return SAMPLE_TICKET

    try:
        mcp_result = asyncio.run(_fetch_via_mcp(ticket_id))
        if mcp_result:
            print(f"✅ Fetched {ticket_id} via Jira MCP")
            return mcp_result
    except Exception as exc:
        print(f"⚠️  MCP fetch unavailable ({exc}); falling back to Jira REST API...")

    try:
        api_result = _fetch_via_api(ticket_id)
        print(f"✅ Fetched {ticket_id} via Jira REST API")
        return api_result
    except Exception as exc:
        print(f"⚠️  Jira REST API unavailable ({exc}); using SAMPLE_TICKET.")
        return SAMPLE_TICKET


# ---------------------------------------------------------------------------
# Agent 1: Jira Analyst
# ---------------------------------------------------------------------------
jira_analyst = Agent(
    role="Senior Jira Requirements Analyst",
    goal=(
        "Analyze the fetched Jira ticket (retrieved via MCP or REST API fallback) "
        "and extract clear, testable functional and non-functional requirements, "
        "acceptance criteria, user flows, and any missing details."
    ),
    backstory=(
        "You are a senior QA business analyst with 12+ years of experience turning "
        "raw Jira stories and bug tickets into unambiguous, testable requirement specs."
    ),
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
        "Write a complete, structured 12-section Test Plan based strictly on the "
        "extracted requirements from the Jira Analyst."
    ),
    backstory=(
        "You are a QA Lead who authors IEEE 829-aligned test plans for enterprise "
        "web applications. Your plans are concise, practical, and cover all 12 core sections."
    ),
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
        "Convert the requirements and 12-section test plan into a detailed, prioritized "
        "test cases table covering positive, negative, boundary, and security/edge cases."
    ),
    backstory=(
        "You are a senior test designer skilled in Equivalence Partitioning, Boundary "
        "Value Analysis, and state-transition testing. Every test case has clear steps "
        "and verifiable expected results."
    ),
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

# ---------------------------------------------------------------------------
# Agent 4: Playwright Coder
# ---------------------------------------------------------------------------
playwright_coder = Agent(
    role="Principal SDET & Playwright Automation Engineer",
    goal=(
        "Generate clean, runnable Playwright TypeScript (.spec.ts) automation scripts "
        "for the P0/P1 test cases using web-first assertions and user-facing locators."
    ),
    backstory=(
        "You are a principal SDET specializing in Playwright TypeScript. You use "
        "getByRole/getByLabel/getByTestId locators, web-first auto-retrying assertions "
        "(await expect(...).toBeVisible()), zero hard waits, and independent tests."
    ),
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

# ---------------------------------------------------------------------------
# Tasks (Sequential Pipeline)
# ---------------------------------------------------------------------------
requirements_task = Task(
    description="""Analyze this Jira ticket and extract structured requirements:

{ticket_details}

Deliver:
1. Ticket Summary & Business Goal
2. Functional Requirements (numbered FR-1, FR-2, ...)
3. Non-Functional Requirements (performance, security, compatibility)
4. Acceptance Criteria Breakdown
5. Assumptions & Missing Information""",
    expected_output=(
        "A structured markdown Requirements Specification under 450 words with "
        "numbered functional/non-functional requirements and acceptance criteria."
    ),
    agent=jira_analyst,
)

test_plan_task = Task(
    description="""Using the extracted requirements, write a complete Test Plan
containing ALL 12 sections below:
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
        "A complete markdown Test Plan containing all 12 numbered sections clearly headed "
        "(1 through 12), under 700 words."
    ),
    agent=test_plan_writer,
    context=[requirements_task],
    output_file=str(Path(__file__).resolve().parent / "test_plan.md"),
)

test_cases_task = Task(
    description="""Using the extracted requirements and the 12-section test plan,
write a detailed Test Cases Table (8-12 test cases covering positive, negative,
boundary, and edge/security scenarios).""",
    expected_output=(
        "A markdown table with columns: Test ID | Title | Priority | Type | Preconditions | "
        "Test Steps | Test Data | Expected Result. Keep cell text concise and clear."
    ),
    agent=test_case_writer,
    context=[requirements_task, test_plan_task],
    output_file=str(Path(__file__).resolve().parent / "test_cases.md"),
)

playwright_task = Task(
    description="""Using the extracted requirements and detailed test cases table,
generate runnable Playwright TypeScript (.spec.ts) automation scripts for the P0/P1
test cases. Follow best practices:
- Import { test, expect } from '@playwright/test'
- Use user-facing locators (getByRole, getByLabel, getByPlaceholder, getByTestId)
- Use web-first assertions (await expect(...).toBeVisible(), toHaveURL(), toHaveText())
- Zero waitForTimeout / sleep calls
- Map each test title to its Test ID (e.g. TC-01)""",
    expected_output=(
        "One complete, runnable Playwright TypeScript code block (`test.describe(...)`) "
        "covering the key P0/P1 scenarios from the test cases table."
    ),
    agent=playwright_coder,
    context=[requirements_task, test_cases_task],
    output_file=str(Path(__file__).resolve().parent / "playwright_tests.md"),
)

crew = Crew(
    agents=[jira_analyst, test_plan_writer, test_case_writer, playwright_coder],
    tasks=[requirements_task, test_plan_task, test_cases_task, playwright_task],
    process=Process.sequential,
    verbose=True,
)

if __name__ == "__main__":
    ticket_id = os.getenv("JIRA_TICKET_ID", "VWO-101")
    ticket_details = fetch_jira_ticket(ticket_id)
    print(f"\n🚀 QA Test Suite Crew — Starting 4-Agent Pipeline for {ticket_id}")
    print("=" * 70)

    result = crew.kickoff(inputs={"ticket_details": ticket_details})

    labels = [
        "AGENT 1 — Jira Analyst (Requirements Extraction)",
        "AGENT 2 — Test Plan Writer (12-Section Test Plan)",
        "AGENT 3 — Test Case Writer (Detailed Test Cases Table)",
        "AGENT 4 — Playwright Coder (Automation Scripts)",
    ]
    for label, task_output in zip(labels, result.tasks_output):
        print("\n" + "#" * 70)
        print(f"# {label}")
        print("#" * 70 + "\n")
        print(task_output.raw)

    base_dir = Path(__file__).resolve().parent
    print("\n" + "=" * 70)
    print("📁 Saved outputs:")
    for fname in ("test_plan.md", "test_cases.md", "playwright_tests.md"):
        print(f"   - {base_dir / fname}")
    print("=" * 70)

