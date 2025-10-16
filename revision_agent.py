# revision_agent.py
# AI Agent: Revision Buddy for Students
# Author: Bhumika Shinde (with ChatGPT guidance)

import os
import json
from dotenv import load_dotenv
from openai import OpenAI

# Load API key from env file
load_dotenv("agent.env")
api_key = os.getenv("OPENAI_API_KEY", "")
client = OpenAI(api_key=api_key)

# ---------------- PROMPTS ---------------- #

INPUT_UNDERSTANDING_PROMPT = """
You are Input-Understanding. Receive this user message:
\"\"\"{user_msg}\"\"\"
Return ONLY JSON with:
- intent (e.g., "summarize", "quiz", "explain", "plan_session")
- topic
- constraints
- clarifying_needed (true/false)
- clarifying_question
"""

TASK_PLANNER_PROMPT = """
You are Task-Planner. Based on this intent and state, return a short JSON list of steps.
Input:
{iu_json}
State:
{state_json}
Output: JSON array of {{"type":"...", "detail":"...", "tool":"llm"}}
"""

OUTPUT_GENERATOR_PROMPT = """
You are RevisionBuddy, a helpful AI tutor.
Follow this plan:
{plan_json}

Create the final answer with sections:
- Study Content
- How to Use It
End with a motivational 1-line study tip.
"""

# Optional: STATE TRACKER PROMPT (for prompt-based memory updates)
STATE_TRACKER_PROMPT = """
You are State-Tracker. Given the latest input understanding and current state, return ONLY JSON for the updated state.
Input Understanding:
{iu_json}
Current State:
{state_json}
Rules:
- Track last 5 topics in recent_topics
- Preserve and lightly refine preferences if constraints imply changes (e.g., "concise", level hints)
"""

# ---------------- HELPER FUNCTIONS ---------------- #

def call_llm(system_prompt, user_prompt):
    """Helper to call OpenAI Chat API. Returns None on failure."""
    try:
        if not api_key:
            # No key configured; treat as offline
            return None
        completion = client.chat.completions.create(
            model="gpt-4o-mini",  # can change to gpt-4o or gpt-3.5-turbo
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.3
        )
        return completion.choices[0].message.content
    except Exception as e:
        # Handle quota/auth/network or other failures gracefully
        err_text = str(e).lower()
        if "insufficient_quota" in err_text or "429" in err_text:
            # Quota exceeded
            return None
        if "authentication" in err_text or "invalid api key" in err_text:
            return None
        # Any other error -> fallback
        return None

# Memory/State
state = {
    "recent_topics": [],
    "preferences": {"level": "class 10", "format": "concise"}
}

# Simple in-memory log for approach document export
session_events = []

def parse_input_understanding(user_msg):
    """Layer 1: Understand user input"""
    prompt = INPUT_UNDERSTANDING_PROMPT.format(user_msg=user_msg)
    response = call_llm("Input Understanding", prompt)
    try:
        return json.loads(response)
    except:
        return {
            "intent": "summarize",
            "topic": user_msg,
            "constraints": "",
            "clarifying_needed": False,
            "clarifying_question": ""
        }

def plan_tasks(iu_json):
    """Layer 3: Task Planner"""
    prompt = TASK_PLANNER_PROMPT.format(
        iu_json=json.dumps(iu_json),
        state_json=json.dumps(state)
    )
    response = call_llm("Task Planner", prompt)
    try:
        return json.loads(response)
    except:
        return [{"type": "generate", "detail": "Create simple answer", "tool": "llm"}]

def update_state_memory(iu_json):
    """Layer 2: State Tracker — update memory based on latest input.
    Uses deterministic rules; optionally could call LLM with STATE_TRACKER_PROMPT.
    """
    # Deterministic topic tracking
    topic = iu_json.get("topic") if isinstance(iu_json, dict) else None
    if topic:
        state["recent_topics"].append(topic)
        state["recent_topics"] = state["recent_topics"][-5:]

    # Heuristic preference updates from constraints
    constraints = (iu_json.get("constraints") or "").lower() if isinstance(iu_json, dict) else ""
    if "concise" in constraints:
        state["preferences"]["format"] = "concise"
    if any(k in constraints for k in ["detailed", "explain in detail", "long"]):
        state["preferences"]["format"] = "detailed"

    # Optionally, attempt an LLM-based refinement (gracefully fallback if unavailable)
    try:
        prompt = STATE_TRACKER_PROMPT.format(
            iu_json=json.dumps(iu_json),
            state_json=json.dumps(state)
        )
        updated = call_llm("State Tracker", prompt)
        if updated:
            new_state = json.loads(updated)
            # Merge minimally and keep safeguards
            if isinstance(new_state, dict):
                if isinstance(new_state.get("recent_topics"), list):
                    state["recent_topics"] = new_state["recent_topics"][-5:]
                if isinstance(new_state.get("preferences"), dict):
                    state["preferences"].update(new_state["preferences"])
    except Exception:
        pass

def generate_output(plan_json, iu_json):
    """Layer 4: Output Generator"""
    prompt = OUTPUT_GENERATOR_PROMPT.format(
        plan_json=json.dumps(plan_json)
    )
    response = call_llm("RevisionBuddy", prompt)
    if response is not None:
        return response
    # Offline fallback when API unavailable
    topic = iu_json.get("topic") if isinstance(iu_json, dict) else None
    topic_text = topic or "your requested topic"
    return (
        "Study Content\n"
        f"- Topic: {topic_text}\n"
        "- Key points: 1) Read core definitions 2) Learn 3-4 examples 3) Practice 5 questions\n\n"
        "How to Use It\n"
        "- Spend 10 minutes reviewing notes, 15 minutes practicing problems, 5 minutes self-check.\n\n"
        "You got this — small, consistent steps lead to big results!"
    )

def export_approach_document(events, path="data/approach.md"):
    """Generate a Markdown approach document with prompts and interaction log."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        lines = []
        lines.append("# AI Agent Assignment – Approach Document\n")
        lines.append("\n## SECTION 1: BASIC DETAILS\n")
        lines.append("- Name: [Your Name]\n")
        lines.append("- AI Agent Title / Use Case: AI Agent to help students revise for an exam\n")

        lines.append("\n## SECTION 2: PROBLEM FRAMING\n")
        lines.append("- Problem: Students need fast, focused revision help per topic.\n")
        lines.append("- Why useful: Lowers cognitive load; structured, concise study outputs.\n")
        lines.append("- Target user: Students preparing for exams.\n")

        lines.append("\n## SECTION 3: 4-LAYER PROMPT DESIGN\n")
        lines.append("\n### 3.1 INPUT UNDERSTANDING\n")
        lines.append("```\n" + INPUT_UNDERSTANDING_PROMPT.strip() + "\n```\n")
        lines.append("\n### 3.2 STATE TRACKER\n")
        lines.append("```\n" + STATE_TRACKER_PROMPT.strip() + "\n```\n")
        lines.append("\n### 3.3 TASK PLANNER\n")
        lines.append("```\n" + TASK_PLANNER_PROMPT.strip() + "\n```\n")
        lines.append("\n### 3.4 OUTPUT GENERATOR\n")
        lines.append("```\n" + OUTPUT_GENERATOR_PROMPT.strip() + "\n```\n")

        lines.append("\n## SECTION 4: CHATGPT EXPLORATION LOG\n")
        for idx, ev in enumerate(events, start=1):
            lines.append(f"\n### Attempt {idx}\n")
            if ev.get("user"):
                lines.append(f"- Prompt: {ev['user']}\n")
            if ev.get("iu"):
                lines.append(f"- Input Understanding: {json.dumps(ev['iu'])}\n")
            if ev.get("plan"):
                lines.append(f"- Plan: {json.dumps(ev['plan'])}\n")
            if ev.get("output"):
                snippet = ev["output"][:500].replace("\n", " ")
                lines.append(f"- Output (truncated): {snippet}\n")

        lines.append("\n## SECTION 5: REFLECTION (Brief)\n")
        lines.append("- Hardest: JSON reliability and error handling.\n")
        lines.append("- Enjoyed: Seeing clean, concise study outputs.\n")
        lines.append("- Improve: Add quizzes/spaced repetition; richer memory.\n")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return path
    except Exception:
        return None

# ---------------- MAIN CHAT LOOP ---------------- #

if __name__ == "__main__":
    print("📘 Revision Buddy — AI Exam Revision Assistant")
    print("Type 'exit' to quit.\n")

    while True:
        user_msg = input("👩‍🎓 You: ")
        if user_msg.lower() in ["exit", "quit"]:
            print("👋 Goodbye! Keep studying smart.")
            break

        # command: export approach document
        if user_msg.strip().lower() == "export":
            path = export_approach_document(session_events)
            if path:
                print(f"\n📝 Exported approach document to: {path}\n")
            else:
                print("\n⚠️ Could not export document.\n")
            continue

        # Step 1: Understand input
        iu = parse_input_understanding(user_msg)

        # Log
        log_entry = {"user": user_msg, "iu": iu}

        # Step 2: Update memory/state
        update_state_memory(iu)

        # Step 3: Plan
        plan = plan_tasks(iu)
        log_entry["plan"] = plan

        # Step 4: Generate output
        final_output = generate_output(plan, iu)
        log_entry["output"] = final_output
        session_events.append(log_entry)

        print("\n🤖 RevisionBuddy:\n")
        print(final_output)
        print("\n" + "-"*60 + "\n")
