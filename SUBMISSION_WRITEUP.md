# Project Submission Write-Up — WellnessCoach

## Problem Statement

Maintaining health and fitness routines is challenging. Generic health apps fail because they lack personalization, while human personal trainers and nutritionists are expensive and cannot provide 24/7 assistance. 

At the same time, deploying general-purpose AI chat agents for health advice presents significant safety risks: they might give dangerous medical advice, leak private health information (PII), or be manipulated via prompt injection. 

**WellnessCoach** solves this by providing a secure, multi-agent concierge health companion that helps users log food, search healthy recipes, and design workouts. It protects users via automatic PII redacting, filters out medical advice requests, and utilizes a human coach-in-the-loop validation process for high-impact diet/exercise routines.

---

## Solution Architecture

WellnessCoach is structured as an ADK 2.0 Workflow graph. It receives user inputs, cleanses them through a security checkpoint, coordinates domain-specific tasks across nutrition and fitness sub-agents, and halts for human coach authorization when significant changes are requested.

```mermaid
graph TD
    START[User Input] --> SEC[Security Checkpoint]
    
    SEC -- clean --> ORCH[Orchestrator Agent]
    SEC -- SECURITY_EVENT --> SEC_BLOCK[Security Block Node]
    
    ORCH -- auto_approved --> FINAL[Final Output]
    ORCH -- needs_approval --> HITL[Human Approval Node]
    
    HITL -- coach response --> FINAL
    SEC_BLOCK --> FINAL
    
    %% MCP Server integration
    ORCH -. delegates .-> NUT[Nutrition Agent]
    ORCH -. delegates .-> FIT[Fitness Agent]
    
    NUT -. uses .-> MCP[MCP Server Tools]
    FIT -. uses .-> MCP
    
    subgraph MCP Server
        MCP -- log_food_item --> DB[(Local logs)]
        MCP -- get_exercise_guide --> GD[Guides]
        MCP -- search_healthy_recipes --> RC[Recipes]
    end
```

---

## Concepts Used

*   **ADK 2.0 Workflow Graph**: Defined in [agent.py](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L214-L229). It governs the routing of user input through security validation, orchestrator execution, human approval, and final compilation.
*   **LlmAgent**: Three specialized agents are declared in [agent.py](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py):
    - `nutrition_agent` ([L24-L34](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L24-L34))
    - `fitness_agent` ([L36-L46](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L36-L46))
    - `orchestrator_agent` ([L50-L65](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L50-L65))
*   **AgentTool**: Used by `orchestrator_agent` ([L62](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L62)) to dynamically delegate queries to `nutrition_agent` and `fitness_agent`.
*   **MCP Server (Model Context Protocol)**: Implemented in [mcp_server.py](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/mcp_server.py). Exposes 3 standard domain tools to the agents.
*   **Security Checkpoint Node**: Implemented as a function node `security_checkpoint` ([L79-L148](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L79-L148)) inside `agent.py` to filter inputs and manage security routing.
*   **Agents CLI**: Scaffolded, packaged, and local run orchestration done using the `agents-cli` tool.

---

## Security Design

1.  **PII Scrubbing**: Using standard regular expressions, the `security_checkpoint` automatically redacts email addresses and phone numbers. This prevents private contact details from being sent to LLM endpoints.
2.  **Prompt Injection Detection**: Inputs are scanned for keywords such as `"ignore previous instructions"` and `"jailbreak"`. Injection attempts trigger a `SECURITY_EVENT` routing that bypasses all LLMs and immediately displays a block message.
3.  **Medical Advice Boundary**: WellnessCoach enforces a domain restriction. If users request medical advice (keywords like `"prescribe"`, `"diagnose"`), it blocks the request to prevent illegal or unsafe practice.
4.  **Structured JSON Audit Log**: All security events, redactions, and allowances are logged to [artifacts/security_audit.log](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/artifacts/security_audit.log) in JSON format, classifying severities as `INFO`, `WARNING`, or `CRITICAL`.

---

## MCP Server Design

Exposed tools in `app/mcp_server.py`:
1.  `log_food_item`: Persists nutritional details (calories, protein, carbs, fat) to a local in-memory log, calculating running daily totals.
2.  `get_exercise_guide`: Offers form guides and tips for exercises (squat, bench press, deadlift, pushup) to ensure user safety.
3.  `search_healthy_recipes`: Filters healthy recipes by ingredients (e.g. quinoa, chicken, oats) to suggest dietary plans.

---

## Human-in-the-Loop (HITL) Flow

A `human_approval` node ([L160-L182](file:///c:/Users/ACER/OneDrive/Documents/adk-workspace/wellness-coach/app/agent.py#L160-L182)) acts as a gatekeeper. When `orchestrator_agent` detects a request for high-impact changes (e.g., severe fasting, intense daily training), it appends `[APPROVAL_REQUIRED]`. 

The workflow halts, yielding a `RequestInput` with the `CoachApprovalResponse` schema. A human coach reviews the plan in the playground UI, inputs feedback, and submits. The workflow then resumes, adding the coach's feedback to the user's final response.

---

## Demo Walkthrough

We verify the workflow using three distinct test flows (detailed in `README.md`):
1.  **Auto-Approve Route**: Low-impact nutrition queries (e.g., asking for a chicken recipe) are processed automatically by the `nutrition_agent` via the MCP recipe tool.
2.  **HITL Route**: High-impact routines (e.g. 5-day water fast + daily heavy squats) require the coach to approve and write guidance before output is shown.
3.  **Security Block Route**: Prompts containing injections or medical advice keywords are instantly intercepted by the checkpoint, logged, and blocked.

---

## Impact / Value Statement

WellnessCoach bridges the gap between AI convenience and human oversight. It allows gyms, wellness platforms, and clinics to deploy automated wellness assistance that scales to thousands of clients, while ensuring that coaches retain oversight of high-risk fitness and diet recommendations and that sensitive client information is kept secure.
