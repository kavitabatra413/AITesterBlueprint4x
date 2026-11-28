"""QA Test Suite Crew (PROD JQL Web UI) — 4-Agent Sequential Pipeline with Jira MCP -> API Fallback.

Usage:
  uv run python test_11_TestSuiteCrew.PROD_UI_JQL.py
  then open http://127.0.0.1:8003

Search box accepts:
  - JQL:       project = VWO AND status = "To Do"
  - Jira IDs:  VWO-48, VWO-141

Sequence:
  1. Jira Analyst     -> fetches ticket via MCP (fallback to Jira REST API v2), extracts requirements
  2. Test Plan Writer -> writes complete test plan (12 sections)
  3. Test Case Writer -> writes detailed test cases table
  4. Playwright Coder -> generates runnable Playwright TypeScript automation scripts
"""

import asyncio
import json
import os
import queue
import re
import shlex
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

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
11. Tools & Automation Framework
12. Risks, Assumptions & Mitigations""",
    expected_output=(
        "A complete markdown Test Plan containing all 12 numbered sections (1-12) under 750 words."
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
- import { test, expect } from '@playwright/test';
- Wrap in test.describe(...)
- Use getByRole, getByLabel, getByPlaceholder, or getByTestId locators
- Use web-first assertions and zero waitForTimeout calls""",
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

# ---------------------------------------------------------------------------
# JQL Search & Queue Worker
# ---------------------------------------------------------------------------
SUITE_LIMIT = int(os.getenv("SUITE_LIMIT", "2"))
MAX_RESULTS = 50
KEY_RE = re.compile(r"[A-Z][A-Z0-9_]+-\d+")

LABELS = [
    "AGENT 1 - Jira Analyst (Requirements Extraction)",
    "AGENT 2 - Test Plan Writer (12-Section Test Plan)",
    "AGENT 3 - Test Case Writer (Detailed Test Cases Table)",
    "AGENT 4 - Playwright Coder (Automation Scripts)",
]

SUITES = {}
SUITE_QUEUE = queue.Queue()


def jira_config():
    base_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    email = os.getenv("JIRA_EMAIL")
    token = os.getenv("JIRA_API_TOKEN") or os.getenv("JIRA_TOKEN")
    if not (base_url and email and token):
        raise ValueError("Set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN in .env")
    return base_url, (email, token)


def to_jql(query: str):
    tokens = [t.upper() for t in re.split(r"[\s,]+", query.strip()) if t]
    if tokens and all(KEY_RE.fullmatch(t) for t in tokens):
        keys = list(dict.fromkeys(tokens))
        return f"key in ({', '.join(keys)})", keys
    jql = query.strip()
    if "order by" not in jql.lower():
        jql += " ORDER BY created DESC"
    return jql, None


def nice_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%f%z").strftime("%b %d, %Y, %I:%M %p")
    except (TypeError, ValueError):
        return value or ""


def search_jira(query: str):
    jql, keys = to_jql(query)
    base_url, auth = jira_config()
    response = requests.get(
        f"{base_url}/rest/api/3/search/jql",
        params={
            "jql": jql,
            "maxResults": MAX_RESULTS,
            "fields": "summary,issuetype,assignee,reporter,priority,status,created",
        },
        auth=auth,
        headers={"Accept": "application/json"},
        timeout=30,
    )
    if response.status_code == 401:
        raise ValueError("Jira rejected the credentials. Check JIRA_EMAIL and JIRA_API_TOKEN")
    if response.status_code in (400, 403, 404):
        try:
            body = response.json()
            messages = body.get("errorMessages") or list((body.get("errors") or {}).values())
        except ValueError:
            messages = []
        raise ValueError("; ".join(messages) or f"Jira returned {response.status_code}")
    response.raise_for_status()

    def name(fields, field):
        value = fields.get(field) or {}
        return value.get("displayName") or value.get("name") or "Unassigned"

    rows = []
    for issue in response.json().get("issues", []):
        f = issue["fields"]
        rows.append({
            "key": issue["key"],
            "summary": f.get("summary", ""),
            "type": name(f, "issuetype"),
            "assignee": name(f, "assignee"),
            "reporter": name(f, "reporter"),
            "priority": name(f, "priority"),
            "status": name(f, "status"),
            "created": nice_date(f.get("created")),
            "url": f"{base_url}/browse/{issue['key']}",
        })
    if keys:
        rows.sort(key=lambda r: keys.index(r["key"]) if r["key"] in keys else len(keys))
    return jql, rows


def run_suite_generation(ticket_id: str) -> str:
    ticket_details = fetch_jira_ticket(ticket_id)
    result = crew.kickoff(inputs={"ticket_details": ticket_details})
    parts = [f"FINAL QA TEST SUITE REPORT - {ticket_id}", "=" * 70]
    for label, task_output in zip(LABELS, result.tasks_output):
        parts += ["", "#" * 70, f"# {label}", "#" * 70, "", task_output.raw]
    return "\n".join(parts)


def suite_worker():
    while True:
        key = SUITE_QUEUE.get()
        job = SUITES[key]
        job.update(status="running", started=time.time())
        try:
            job["report"] = run_suite_generation(key)
            job["status"] = "done"
        except SystemExit as exc:
            job.update(status="error", error=str(exc))
        except Exception as exc:
            job.update(status="error", error=f"{type(exc).__name__}: {exc}")
        finally:
            job["finished"] = time.time()


def enqueue_suite(row):
    job = SUITES.get(row["key"])
    if job and job["status"] != "error":
        return
    SUITES[row["key"]] = {"status": "queued", "summary": row["summary"]}
    SUITE_QUEUE.put(row["key"])


def suite_state(key: str, full: bool = False):
    job = SUITES.get(key)
    if not job:
        return None
    started = job.get("started")
    elapsed = round((job.get("finished") or time.time()) - started) if started else 0
    state = {"status": job["status"], "elapsed": elapsed, "error": job.get("error")}
    if full:
        state.update(key=key, summary=job.get("summary"), report=job.get("report"))
    return state


STYLE = """
  body { font: 14px -apple-system, system-ui, sans-serif; margin: 24px 32px; color: #172b4d; }
  h1 { font-size: 24px; margin: 0 0 16px; }
  a { color: #0c66e4; }
  form { display: flex; gap: 8px; }
  #q { flex: 1; padding: 8px 10px; font: 13px ui-monospace, Menlo, monospace;
       border: 2px solid #0c66e4; border-radius: 4px; }
  button { padding: 8px 14px; border: 0; border-radius: 4px; background: #0c66e4; color: #fff;
           font: inherit; cursor: pointer; }
  button:disabled { opacity: .6; cursor: wait; }
  .muted { color: #8590a2; }
  #msg { margin: 10px 0; color: #44546f; }
  .err { color: #c9372c; }
  table { width: 100%; border-collapse: collapse; border: 1px solid #dcdfe4; }
  th, td { padding: 10px 12px; border-bottom: 1px solid #dcdfe4; text-align: left; white-space: nowrap; }
  th { font-weight: 600; color: #44546f; background: #f7f8f9; }
  td.work { max-width: 420px; overflow: hidden; text-overflow: ellipsis; }
  .pill { border: 1px solid #dcdfe4; border-radius: 3px; padding: 2px 6px; font-size: 12px; }
  pre { white-space: pre-wrap; font: 13px ui-monospace, Menlo, monospace; background: #f7f8f9;
        border: 1px solid #dcdfe4; border-radius: 4px; padding: 16px; }
"""

LIST_PAGE = """<!doctype html>
<meta charset="utf-8">
<title>All work - QA Test Suite Crew</title>
<style>__STYLE__</style>
<h1>All work &mdash; QA Test Suite Crew</h1>
<form id="f">
  <input id="q" placeholder='project = VWO AND status = "To Do"   or   VWO-48, VWO-141' autofocus>
  <button id="go">Search</button>
</form>
<div id="msg">JQL or Jira IDs. The first __LIMIT__ results get processed by the 4-agent crew.</div>
<table id="t" hidden>
  <thead><tr><th>Work</th><th>Assignee</th><th>Reporter</th><th>Priority</th>
    <th>Status</th><th>Created</th><th>Test Suite</th></tr></thead>
  <tbody id="rows"></tbody>
</table>
<script>
const $ = id => document.getElementById(id);
let rows = [], timer;

$("f").onsubmit = e => { e.preventDefault(); search($("q").value.trim()); };

async function search(q) {
  if (!q) return;
  history.replaceState(null, "", "?q=" + encodeURIComponent(q));
  $("go").disabled = true; $("msg").textContent = "Searching Jira...";
  const r = await fetch("/api/search", {method: "POST", body: JSON.stringify({query: q})});
  const d = await r.json();
  $("go").disabled = false;
  if (!r.ok) { $("msg").innerHTML = ""; $("msg").append(err(d.error)); $("t").hidden = true; return; }
  rows = d.rows;
  $("msg").textContent = rows.length
    ? `${rows.length} work items. Generating test suites for the first ${Math.min(d.suite_limit, rows.length)}.`
    : "No work items match.";
  render(); poll();
}

function td(text) { const c = document.createElement("td"); c.textContent = text; return c; }
function err(text) { const s = document.createElement("span"); s.className = "err"; s.textContent = text; return s; }

function render() {
  $("rows").replaceChildren(...rows.map(r => {
    const tr = document.createElement("tr");
    const work = td(" " + r.summary); work.className = "work"; work.title = r.summary;
    const a = document.createElement("a"); a.href = r.url; a.target = "_blank"; a.textContent = r.key;
    work.prepend(a);
    const status = td(""); const pill = document.createElement("span");
    pill.className = "pill"; pill.textContent = r.status; status.append(pill);
    const suite = td(""); suite.id = "st-" + r.key;
    tr.append(work, td(r.assignee), td(r.reporter), td(r.priority), status, td(r.created), suite);
    return tr;
  }));
  $("t").hidden = !rows.length;
  paint();
}

function paint() {
  for (const r of rows) {
    const cell = $("st-" + r.key), s = r.suite;
    cell.replaceChildren();
    if (!s) { cell.innerHTML = '<span class="muted">-</span>'; continue; }
    if (s.status === "queued") { cell.innerHTML = '<span class="muted">Queued</span>'; continue; }
    if (s.status === "running") { cell.textContent = `Generating... ${s.elapsed}s`; continue; }
    const a = document.createElement("a");
    a.href = "/suite/" + r.key;
    a.textContent = s.status === "done" ? "View test suite" : "Failed";
    if (s.status === "error") { a.className = "err"; a.title = s.error; }
    cell.append(a);
  }
}

function poll() {
  clearTimeout(timer);
  const keys = rows.filter(r => r.suite && ["queued", "running"].includes(r.suite.status)).map(r => r.key);
  if (!keys.length) return;
  timer = setTimeout(async () => {
    const d = await (await fetch("/api/suite?keys=" + keys.join(","))).json();
    for (const r of rows) if (d[r.key]) r.suite = d[r.key];
    paint(); poll();
  }, 2000);
}

const q0 = new URLSearchParams(location.search).get("q");
$("q").value = q0 || 'project = VWO AND status = "To Do"';
if (q0) search(q0);
</script>
"""

DETAIL_PAGE = """<!doctype html>
<meta charset="utf-8">
<title>__KEY__ Test Suite</title>
<style>__STYLE__</style>
<p><a href="/" onclick="if (history.length > 1) { history.back(); return false; }">&larr; All work</a></p>
<h1 id="h">__KEY__</h1>
<div id="msg">Loading...</div>
<button id="copy" hidden>Copy report</button>
<pre id="out" hidden></pre>
<script>
const KEY = "__KEY__", $ = id => document.getElementById(id);

async function load() {
  const r = await fetch("/api/suite/" + KEY);
  if (r.status === 404) {
    $("msg").textContent = KEY + " has not been processed. Only the first __LIMIT__ results of a search are queued.";
    return;
  }
  const j = await r.json();
  if (j.summary) $("h").textContent = KEY + ": " + j.summary;
  if (j.status === "queued") { $("msg").textContent = "Queued behind another ticket..."; return setTimeout(load, 2000); }
  if (j.status === "running") { $("msg").textContent = `4-agent crew is working... ${j.elapsed}s`; return setTimeout(load, 2000); }
  if (j.status === "error") { $("msg").className = "err"; $("msg").textContent = "Generation failed: " + j.error; return; }
  $("msg").textContent = `Generated in ${j.elapsed}s by 4 agents (Analyst, Test Plan, Test Cases, Playwright).`;
  $("out").textContent = j.report;
  $("out").hidden = $("copy").hidden = false;
}

$("copy").onclick = async () => {
  await navigator.clipboard.writeText($("out").textContent);
  $("copy").textContent = "Copied"; setTimeout(() => $("copy").textContent = "Copy report", 1200);
};
load();
</script>
"""


class SuiteJQLHandler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _html(self, page, key=""):
        page = page.replace("__STYLE__", STYLE).replace("__LIMIT__", str(SUITE_LIMIT))
        return self._send(200, page.replace("__KEY__", key), "text/html; charset=utf-8")

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path

        if path == "/":
            return self._html(LIST_PAGE)

        if path.startswith("/suite/"):
            key = path.rsplit("/", 1)[-1].upper()
            if not KEY_RE.fullmatch(key):
                return self._send(404, "Not a Jira key", "text/plain")
            return self._html(DETAIL_PAGE, key)

        if path == "/api/suite":
            keys = parse_qs(url.query).get("keys", [""])[0].split(",")
            return self._send(200, {k: suite_state(k) for k in keys if k in SUITES})

        if path.startswith("/api/suite/"):
            state = suite_state(path.rsplit("/", 1)[-1].upper(), full=True)
            return self._send(200, state) if state else self._send(404, {"error": "Not processed"})

        self._send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/api/search":
            return self._send(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            query = json.loads(self.rfile.read(length) or b"{}").get("query", "")
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": "Invalid request body"})
        if not query.strip():
            return self._send(400, {"error": "Enter a JQL query or Jira IDs"})

        try:
            jql, rows = search_jira(query)
        except ValueError as exc:
            return self._send(400, {"error": str(exc)})
        except requests.RequestException as exc:
            return self._send(502, {"error": f"Could not reach Jira: {exc}"})

        for row in rows[:SUITE_LIMIT]:
            enqueue_suite(row)
        for row in rows:
            row["suite"] = suite_state(row["key"])
        self._send(200, {"jql": jql, "rows": rows, "suite_limit": SUITE_LIMIT})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=suite_worker, daemon=True).start()
    port = int(os.getenv("SUITE_UI_PORT", "8003"))
    server = ThreadingHTTPServer(("127.0.0.1", port), SuiteJQLHandler)
    print(f"\n🚀 QA Test Suite (JQL) UI running at http://127.0.0.1:{port}  (Ctrl+C to stop)\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
