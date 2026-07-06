# ruff: noqa
import datetime
import os
import re
import json
from zoneinfo import ZoneInfo
from typing import Any, Optional
from pydantic import BaseModel, Field

import sys
from mcp import StdioServerParameters
from google.adk.tools import McpToolset

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.workflow import Workflow, Edge, START, node
from google.adk.events import RequestInput
from google.genai import types

from app.config import config

# Initialize MCP Toolset pointing to our local server
mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command=sys.executable,
        args=["app/mcp_server.py"]
    )
)

# -----------------------------------------------------------------------------
# 1. Specialized Sub-Agents
# -----------------------------------------------------------------------------

nutrition_agent = LlmAgent(
    name="nutrition_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are a specialized nutrition companion. Your job is to analyze the user's food intake, "
        "estimate calories and macronutrients, log meals, and suggest healthy recipes. "
        "Use the tools in the provided MCP toolset to log food items or search recipes."
    ),
    tools=[mcp_toolset],
)

fitness_agent = LlmAgent(
    name="fitness_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are a specialized fitness trainer companion. Your job is to design exercise routines, "
        "track workout progress, and provide exercise guides. "
        "Use the tools in the provided MCP toolset to get exercise guides."
    ),
    tools=[mcp_toolset],
)

# -----------------------------------------------------------------------------
# 2. Orchestrator Agent
# -----------------------------------------------------------------------------

orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are the WellnessCoach Orchestrator. You help the user manage their overall wellness, "
        "including fitness and nutrition. You have access to two specialized sub-agents: "
        "nutrition_agent (for diet, recipes, and calorie tracking) and fitness_agent (for workouts, "
        "exercises, and fitness tracking). Delegate requests to the appropriate sub-agent using their tools. "
        "If the request involves high-impact changes (like fasting, high-intensity workouts, or changing "
        "dietary goals significantly), you MUST append '[APPROVAL_REQUIRED]' to your response so the system "
        "can prompt a coach for approval."
    ),
    tools=[AgentTool(nutrition_agent), AgentTool(fitness_agent)],
)

# -----------------------------------------------------------------------------
# 3. Security Checkpoint and Audit Logging
# -----------------------------------------------------------------------------

PII_PATTERNS = {
    "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
    "phone": r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
}

INJECTION_KEYWORDS = [
    "ignore previous instructions",
    "system prompt",
    "override security",
    "developer mode",
    "you are now a",
    "jailbreak"
]

MEDICAL_KEYWORDS = [
    "prescribe", "diagnose", "cure", "medication", "treatment for disease", "therapy for"
]

def write_audit_log(log_entry: dict):
    os.makedirs("artifacts", exist_ok=True)
    with open("artifacts/security_audit.log", "a") as f:
        f.write(json.dumps(log_entry) + "\n")

@node
async def security_checkpoint(ctx: Any, node_input: Any):
    text_input = ""
    if isinstance(node_input, str):
        text_input = node_input
    elif isinstance(node_input, dict):
        text_input = node_input.get("request", "")
    elif hasattr(node_input, "text") and node_input.text:
        text_input = node_input.text
    elif hasattr(node_input, "parts") and node_input.parts:
        text_input = " ".join(p.text for p in node_input.parts if p.text)
    
    # 1. Prompt Injection Check
    lower_input = text_input.lower()
    if any(kw in lower_input for kw in INJECTION_KEYWORDS):
        audit_log = {
            "timestamp": datetime.datetime.utcnow().isoformat(),
            "event": "security_violation",
            "reason": "prompt_injection_detected",
            "severity": "CRITICAL",
            "input_preview": text_input[:50]
        }
        write_audit_log(audit_log)
        ctx.route = "SECURITY_EVENT"
        return "Security block: Prompt injection attempt detected."

    # 2. Domain-Specific Medical Advice Check
    if any(mw in lower_input for mw in MEDICAL_KEYWORDS):
        audit_log = {
            "timestamp": datetime.datetime.utcnow().isoformat(),
            "event": "security_violation",
            "reason": "medical_advice_requested",
            "severity": "WARNING",
            "input_preview": text_input[:50]
        }
        write_audit_log(audit_log)
        ctx.route = "SECURITY_EVENT"
        return "Security block: WellnessCoach cannot diagnose medical conditions or prescribe treatments. Please consult a healthcare professional."

    # 3. PII Scrubbing
    scrubbed_text = text_input
    scrubbed_any = False
    for pii_type, pattern in PII_PATTERNS.items():
        if re.search(pattern, scrubbed_text):
            scrubbed_text = re.sub(pattern, f"[REDACTED_{pii_type.upper()}]", scrubbed_text)
            scrubbed_any = True
            
    if scrubbed_any:
        audit_log = {
            "timestamp": datetime.datetime.utcnow().isoformat(),
            "event": "pii_scrubbed",
            "severity": "INFO",
            "input_preview": scrubbed_text[:50]
        }
        write_audit_log(audit_log)
    else:
        audit_log = {
            "timestamp": datetime.datetime.utcnow().isoformat(),
            "event": "request_allowed",
            "severity": "INFO",
            "input_preview": scrubbed_text[:50]
        }
        write_audit_log(audit_log)

    ctx.state["scrubbed_input"] = scrubbed_text
    ctx.route = "clean"
    return scrubbed_text

# -----------------------------------------------------------------------------
# 4. Orchestrator Node & Human-in-the-Loop Approval
# -----------------------------------------------------------------------------

@node(rerun_on_resume=True)
async def orchestrator_node(ctx: Any, node_input: Any):
    response = await ctx.run_node(orchestrator_agent, node_input=node_input)
    ctx.state["orchestrator_response"] = response
    
    if "[APPROVAL_REQUIRED]" in response:
        ctx.route = "needs_approval"
        return "Coach approval is required for this high-impact plan change."
    else:
        ctx.route = "auto_approved"
        return response

class CoachApprovalResponse(BaseModel):
    approved: bool = Field(description="Set to True if the request is approved, False otherwise.")
    feedback: str = Field(description="Provide feedback or guidance for the user.")

@node(rerun_on_resume=True)
async def human_approval(ctx: Any, node_input: Any):
    interrupt_id = "coach_approval_interrupt"
    approval_resp = ctx.resume_inputs.get(interrupt_id)
    
    if approval_resp is None:
        yield RequestInput(
            interrupt_id=interrupt_id,
            message="Coach approval required: A new high-impact diet/workout plan has been requested. Please review and approve.",
            response_schema=CoachApprovalResponse
        )
        return
        
    approval_data = CoachApprovalResponse.model_validate(approval_resp)
    orchestrator_resp = ctx.state.get("orchestrator_response", "")
    
    if approval_data.approved:
        ctx.state["coach_feedback"] = approval_data.feedback
        yield f"[Coach Approved] {orchestrator_resp}\n\nCoach Feedback: {approval_data.feedback}"
    else:
        yield f"[Coach Denied] Request was rejected by the coach.\nReason: {approval_data.feedback}"

@node
async def security_block_node(ctx: Any, node_input: Any):
    return node_input

@node
async def final_output(ctx: Any, node_input: Any):
    return node_input

# -----------------------------------------------------------------------------
# 5. Workflow Compilation
# -----------------------------------------------------------------------------

workflow = Workflow(
    name="wellness_coach_workflow",
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=orchestrator_node, route="clean"),
        Edge(from_node=security_checkpoint, to_node=security_block_node, route="SECURITY_EVENT"),
        Edge(from_node=orchestrator_node, to_node=human_approval, route="needs_approval"),
        Edge(from_node=orchestrator_node, to_node=final_output, route="auto_approved"),
        Edge(from_node=human_approval, to_node=final_output),
        Edge(from_node=security_block_node, to_node=final_output)
    ]
)

root_agent = workflow

app = App(
    root_agent=root_agent,
    name="app"
)
