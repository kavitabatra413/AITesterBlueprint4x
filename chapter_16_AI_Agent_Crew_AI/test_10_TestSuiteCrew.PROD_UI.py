"""QA Test Suite Crew (PROD Web UI) — 4-Agent Sequential Pipeline with Jira MCP -> API Fallback.

Usage:
  uv run python test_10_TestSuiteCrew.PROD_UI.py
  then open http://127.0.0.1:8002

Sequence:
  1. Jira Analyst     -> fetches ticket via MCP (fallback to Jira REST API v2), extracts requirements
  2. Test Plan Writer -> writes complete test plan (12 sections)
  3. Test Case Writer -> writes detailed test cases table
  4. Playwright Coder -> generates runnable Playwright TypeScript automation scripts
"""

import asyncio
import json
import os
import shlex
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from crewai import Agent, Crew, LLM, Process, Task
from dotenv import load_dotenv
import requests

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

groq_llm = LLM(
    #model=f"openai/{os.getenv('GROQ_MODEL', 'llama-3.1-8b-instant')}",
    #api_key=os.getenv("GROQ_API_KEY"),
    #base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
    #max_tokens=4096,
    model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
    api_key=os.getenv("GROQ_API_KEY"),
    base_url=os.getenv("GROQ_BASE_URL"),
    provider="openai",
    max_tokens=4096
)

#fetch_jira_via_mcp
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

#fetch_jira_via_api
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

#fetch_jira_ticket
def fetch_jira_ticket(ticket_id: str) -> str:
    """Fetch Jira ticket via MCP first, automatically falling back to REST API v2."""
    try:
        mcp_text = asyncio.run(fetch_jira_via_mcp(ticket_id))
        if mcp_text:
            return f"[Source: Jira MCP]\n{mcp_text}"
    except Exception:
        pass
    return f"[Source: Jira REST API]\n{fetch_jira_via_api(ticket_id)}"


# ---------------------------------------------------------------------------
# 4-Agent Sequential Crew
# ---------------------------------------------------------------------------
jira_analyst = Agent(
    role="Senior Jira Requirements Analyst & Acceptance Criteria Specialist",
    goal=(
        "Analyze the Jira ticket and extract every testable functional requirement, "
        "non-functional requirement, user journey, API/UI boundary, and missing detail."
    ),
    backstory="""You are a veteran QA Business Analyst with 15+ years of experience
    translating Jira epics, stories, and bug tickets into crisp, testable requirements.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

test_plan_writer = Agent(
    role="Principal QA Test Plan Architect",
    goal=(
        "Author a complete, production-grade 12-section Test Plan tailored to the "
        "requirements extracted by the Jira Analyst."
    ),
    backstory="""You are a QA Lead who writes clear, actionable IEEE 829-aligned test
    plans covering all 12 standard sections.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

test_case_writer = Agent(
    role="Senior QA Test Case Design Specialist",
    goal=(
        "Produce a detailed, prioritized Test Cases Table covering positive, negative, "
        "boundary value, state-transition, and security/edge scenarios."
    ),
    backstory="""You are a senior QA engineer who designs high-signal test suites using
    Boundary Value Analysis and Equivalence Partitioning.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

playwright_coder = Agent(
    role="Principal SDET & Playwright TypeScript Automation Engineer",
    goal=(
        "Generate clean, runnable Playwright TypeScript (.spec.ts) automation scripts "
        "for the P0/P1 test cases from the Test Case Writer's table."
    ),
    backstory="""You are a principal SDET specializing in modern Playwright TypeScript
    with user-facing locators, web-first assertions, and zero hard waits.""",
    llm=groq_llm,
    verbose=True,
    allow_delegation=False,
)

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
        "functional/non-functional requirements and acceptance criteria."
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
11. Tools & Automation Framework (use Playwright TypeScript for E2E automation)
12. Risks, Assumptions & Mitigations""",
    expected_output=(
        "A complete markdown Test Plan containing all 12 numbered sections (1-12) under 750 words."
    ),
    agent=test_plan_writer,
    context=[requirements_task],
    output_file=str(Path(__file__).resolve().parent / "test_plan.md"),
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
    output_file=str(Path(__file__).resolve().parent / "test_cases.md"),
)

playwright_task = Task(
    description="""Using the test cases table, write a complete, runnable Playwright
TypeScript (.spec.ts) file covering the top 4-5 P0/P1 test cases.
Rules:
- Start with `import { test, expect } from '@playwright/test';`
- Use `test.describe('VWO Login Suite', () => { ... })`
- Use user-facing locators (`getByRole`, `getByLabel`, `getByPlaceholder`, `getByTestId`)
- Use web-first assertions (`await expect(...).toBeVisible()`, `toHaveURL()`, `toHaveText()`)
- Zero `waitForTimeout` or `sleep` calls
- Keep each test concise and complete; close all braces and the markdown code fence.""",
    expected_output=(
        "One complete, valid Playwright TypeScript spec file inside a closed "
        "```typescript ... ``` code block implementing the key P0/P1 test cases."
    ),
    agent=playwright_coder,
    context=[test_cases_task],
    output_file=str(Path(__file__).resolve().parent / "playwright_tests.md"),
)

crew = Crew(
    agents=[jira_analyst, test_plan_writer, test_case_writer, playwright_coder],
    tasks=[requirements_task, test_plan_task, test_cases_task, playwright_task],
    process=Process.sequential,
    verbose=True,
)

# ---------------------------------------------------------------------------
# Lightweight Web UI
# ---------------------------------------------------------------------------
LABELS = [
    "AGENT 1 - Jira Analyst (Requirements Extraction)",
    "AGENT 2 - Test Plan Writer (12-Section Test Plan)",
    "AGENT 3 - Test Case Writer (Detailed Test Cases Table)",
    "AGENT 4 - Playwright Coder (Automation Scripts)",
]

JOBS = {}
CREW_LOCK = threading.Lock()


def run_suite_generation(ticket_id: str):
    ticket_details = fetch_jira_ticket(ticket_id)
    with CREW_LOCK:
        result = crew.kickoff(inputs={"ticket_details": ticket_details})

    parts = [f"FINAL QA TEST SUITE REPORT - {ticket_id}", "=" * 70]
    for label, task_output in zip(LABELS, result.tasks_output):
        parts += ["", "#" * 70, f"# {label}", "#" * 70, "", task_output.raw]
    return ticket_details, "\n".join(parts)


def suite_worker(job_id: str):
    job = JOBS[job_id]
    try:
        job["status"] = "running"
        job["ticket_details"], job["report"] = run_suite_generation(job["ticket_id"])
        job["status"] = "done"
    except SystemExit as exc:
        job["status"], job["error"] = "error", str(exc)
    except Exception as exc:
        job["status"], job["error"] = "error", f"{type(exc).__name__}: {exc}"
    finally:
        job["finished"] = time.time()


PAGE = """<!doctype html>
<meta charset="utf-8">
<title>QA Test Suite Crew</title>
<style>
  body { font: 15px system-ui, sans-serif; max-width: 960px; margin: 32px auto; padding: 0 16px; }
  input, button { font: inherit; padding: 8px 12px; }
  input { width: 240px; text-transform: uppercase; }
  textarea { width: 100%; height: 72vh; margin-top: 8px; font: 13px ui-monospace, monospace; }
</style>
<h2>QA Test Suite Crew (MCP &rarr; API | 12-Section Plan | Test Cases | Playwright)</h2>
<form id="f">
  <input id="id" placeholder="Jira ID, e.g. VWO-48" required autofocus>
  <button id="go">Generate Test Suite</button>
  <button id="copy" type="button" hidden>Copy</button>
</form>
<p id="msg"></p>
<textarea id="out" readonly hidden></textarea>
<script>
const $ = id => document.getElementById(id);
$("f").onsubmit = async e => {
  e.preventDefault();
  const ticket = $("id").value.trim().toUpperCase(), t0 = Date.now();
  $("go").disabled = true; $("out").hidden = $("copy").hidden = true;
  const r = await fetch("/api/generate", {method: "POST", body: JSON.stringify({ticket_id: ticket})});
  const { job_id, error } = await r.json();
  if (error) return done(error);
  const tick = setInterval(async () => {
    const j = await (await fetch("/api/status/" + job_id)).json();
    const s = Math.round((Date.now() - t0) / 1000);
    if (j.status === "queued" || j.status === "running") return $("msg").textContent = `Generating suite for ${ticket}... ${s}s`;
    clearInterval(tick);
    if (j.status === "error") return done("Failed: " + j.error);
    $("out").value = j.report; $("out").hidden = $("copy").hidden = false;
    done(`Done in ${s}s`);
  }, 1500);
};
function done(text) { $("msg").textContent = text; $("go").disabled = false; }
$("copy").onclick = async () => {
  await navigator.clipboard.writeText($("out").value);
  $("copy").textContent = "Copied"; setTimeout(() => $("copy").textContent = "Copy", 1200);
};
</script>
"""


class SuiteHandler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path.startswith("/api/status/"):
            job = JOBS.get(self.path.rsplit("/", 1)[-1])
            if not job:
                return self._send(404, {"error": "Unknown job"})
            return self._send(200, {k: job.get(k) for k in ("status", "ticket_id", "report", "error")})
        self._send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/api/generate":
            return self._send(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            ticket_id = json.loads(self.rfile.read(length) or b"{}").get("ticket_id", "")
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": "Invalid request body"})
        ticket_id = ticket_id.strip().upper()
        if not ticket_id:
            return self._send(400, {"error": "Ticket ID is required"})

        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"status": "queued", "ticket_id": ticket_id, "started": time.time()}
        threading.Thread(target=suite_worker, args=(job_id,), daemon=True).start()
        self._send(202, {"job_id": job_id})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    port = int(os.getenv("SUITE_UI_PORT", "8002"))
    server = ThreadingHTTPServer(("127.0.0.1", port), SuiteHandler)
    print(f"\n🚀 QA Test Suite Crew UI running at http://127.0.0.1:{port}  (Ctrl+C to stop)\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
