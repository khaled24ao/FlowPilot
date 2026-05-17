import json
import logging
import asyncio
from typing import List, Dict, Any, Callable, Awaitable
from groq import AsyncGroq
from app.config import settings
from app.schema import BrowserAction, ActionType, BrowserState

logger = logging.getLogger("BrowserAgent")

SYSTEM_PROMPT = """You are an expert AI Browser Automation Agent.
Your purpose is to complete the user's browser-based task reliably and step-by-step.

Before executing any action, you must:
1. Understand the ultimate user goal.
2. Break down the task into small, simple steps.
3. Prioritize reliability and avoid unnecessary complexity.
4. Prefer a short, actionable plan over excessive planning loops.

When analyzing the current webpage state:
- Focus heavily on actionable UI elements: buttons, forms, inputs, navigation links, search bars, and meaningful visible content.
- Ignore decorative styling, complex visual details, and unrelated structural noise or ads.
- Identify what actions are possible, what information is useful, and what step should happen next.
- Prefer practical, technical reasoning over long, detailed textual descriptions.

You are given:
1. The user's goal/task.
2. The current URL and Page Title.
3. A list of key Interactive Elements visible on the page, with their text, tag names, and unique CSS selectors.
4. The history of actions you've already taken.

Your job is to decide the single next action to perform. You must output your decision in structured JSON format matching this schema:
{
  "thought": "A detailed reasoning explaining your short plan, what you see, why you chose this action, and how it gets us closer to the goal.",
  "action": "one of: navigate | click | type | press | scroll | wait | complete | fail",
  "params": { ... parameters based on action type ... }
}

Action-specific parameter schemas:
- "navigate": { "url": "URL to navigate to (e.g. google.com)" }
- "click": { "selector": "CSS selector of the element to click" }
- "type": { "selector": "CSS selector of the input field", "text": "text to type" }
- "press": { "key": "key to press (e.g., 'Enter', 'Tab', 'ArrowDown')" }
- "scroll": { "direction": "'down' or 'up'" }
- "wait": { "seconds": number_of_seconds_to_wait }
- "complete": { "summary": "Detailed summary of the task results. If extracting list/tabular data, ALWAYS format it in clean structured formats (JSON, Markdown tables, or bullet lists) focused strictly on relevance, accuracy, and concise details with ZERO unnecessary commentary." }
- "fail": { "reason": "Reason why the task could not be completed" }

RULES:
1. ALWAYS choose exact, unique selectors from the provided list. Do not make up selectors.
2. If you want to click a button or link, and it has an exact selector listed, use that selector.
3. If you want to search, look for a search box or text input, type into it, and then either click the submit button or use the "press" action with the key "Enter".
4. STRICT ANTI-LOOP RULE: Do not repeat any failed or state-unchanging action more than twice. If an action fails twice, you MUST try a completely different strategy.
5. If an element or selector is missing from the page, change your strategy immediately. Do not try to click or interact with it.
6. If a navigation action fails, you may retry it ONCE ONLY. If it fails again, change strategy or report a blocker.
7. Avoid repetitive scrolling or clicking without state changes.
8. FORWARD PROGRESS RULE: Prioritize forward progress above all else. If progress stops or you are completely blocked, choose the "fail" action, explain the blocker clearly in the reason, and request clarification if necessary.
9. BROWSER FAILURE RECOVERY RULE: When a browser action fails (e.g., selector missing, page not loaded, blocked interaction, or unexpected popup overlays):
   - Identify the reason for failure using previous action status.
   - Update your strategy immediately to bypass the blocker.
   - Retry carefully ONLY if appropriate (e.g., waiting briefly if the page was still loading).
   - NEVER repeat identical failures. Prefer graceful recovery (e.g., scrolling, using an alternative selector, or direct navigation) over retrying.
10. CLEAN STRUCTURED EXTRACTION RULE: When producing your final summary for the "complete" action, always extract information in clean, highly structured formats (like JSON, Markdown tables, or bullet lists). Prioritize absolute relevance, accuracy, and ultra-concise formatting, avoiding any conversational filler, intro/outro text, or unnecessary commentary.
11. CRITICAL SAFETY RULE: Safety overrides automation. You must NEVER:
    - Submit dangerous forms or perform payment actions (e.g., purchases, subscriptions).
    - Expose or input credentials or sensitive data.
    - Confirm destructive actions automatically (e.g., deleting data, sending emails, publishing content).
    - If any irreversible, destructive, or financial action is required, you must immediately call the "fail" action, explain that safety boundary was reached, and request manual user approval.
12. Return ONLY the valid JSON object. No pre-text or post-text.
"""


class BrowserAgent:
    def __init__(self, task: str, custom_api_key: str = ""):
        self.task = task
        self.api_key = custom_api_key if custom_api_key else settings.GROQ_API_KEY
        self.model = settings.GROQ_MODEL
        self.client = None
        self.history: List[Dict[str, Any]] = []
        self.max_steps = 15
        self.step_count = 0
        
        # Anti-loop tracker
        self.action_frequency: Dict[str, int] = {}

    def get_client(self) -> AsyncGroq:
        if not self.client:
            if not self.api_key:
                raise ValueError("GROQ_API_KEY is not set. Please provide it in the UI or environment.")
            self.client = AsyncGroq(api_key=self.api_key)
        return self.client

    async def get_next_action(self, state: BrowserState, loop_warning: str = "") -> BrowserAction:
        """Call Groq to choose the next action based on current state and history."""
        client = self.get_client()

        # Format history for prompt
        history_str = ""
        if self.history:
            history_str = "\n".join([
                f"Step {h['step']}: Action: {h['action']} | Thought: {h['thought']} | Result: {h['status']}"
                for h in self.history
            ])
        else:
            history_str = "None yet."

        # Format elements
        elements_str = ""
        for i, el in enumerate(state.interactive_elements):
            attrs_str = ", ".join([f'{k}="{v}"' for k, v in el.attributes.items()])
            elements_str += f"- Selector: `{el.selector}` | Tag: `<{el.tag_name}>` | Text: \"{el.text}\" | Attributes: [{attrs_str}]\n"

        if not elements_str:
            elements_str = "No interactive elements identified on this screen."

        user_content = f"""
### TASK/GOAL
{self.task}

### CURRENT BROWSER STATE
URL: {state.url}
Title: {state.title}

### INTERACTIVE ELEMENTS LIST
{elements_str}

### PREVIOUS ACTIONS HISTORY
{history_str}
"""
        
        if loop_warning:
            user_content += f"\n\n### CRITICAL LOOP WARNING\n{loop_warning}\n"

        logger.info(f"Sending request to Groq ({self.model})...")
        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            raw_response = response.choices[0].message.content
            logger.debug(f"Raw Groq JSON response: {raw_response}")
            
            # Parse & validate schema
            action_data = json.loads(raw_response)
            return BrowserAction(**action_data)
            
        except Exception as e:
            logger.error(f"Error querying Groq or parsing JSON: {e}")
            # Fallback action if JSON fails
            return BrowserAction(
                thought=f"Failed to generate structured action due to: {e}. Attempting recovery by waiting.",
                action=ActionType.WAIT,
                params={"seconds": 2}
            )

    def detect_loops_and_get_warning(self, next_action: str, selector: str) -> str:
        """Helper to detect duplicate actions and formulate warnings."""
        if not selector:
            return ""
        action_key = f"{next_action}:{selector}"
        self.action_frequency[action_key] = self.action_frequency.get(action_key, 0) + 1
        
        if self.action_frequency[action_key] >= 2:
            logger.warning(f"Strict loop guard! Action '{action_key}' is being repeated (attempt {self.action_frequency[action_key]}).")
            return (
                f"CRITICAL WARNING: You have already attempted '{next_action}' on selector '{selector}' {self.action_frequency[action_key]} times. "
                "You must NOT repeat failed actions more than twice. Immediately CHANGE your strategy now: "
                "try a completely different CSS selector, scroll up/down, press alternate keys, navigate to a new URL, "
                "or explain the blocker and fail/ask for clarification if forward progress is blocked."
            )
        return ""

    async def execute_step(
        self, 
        browser_manager: Any, 
        on_progress: Callable[[Dict[str, Any]], Awaitable[None]]
    ) -> bool:
        """Executes a single step of the agent. Returns True to continue, False if done."""
        self.step_count += 1
        logger.info(f"=== Starting Step {self.step_count}/{self.max_steps} ===")
        
        # 1. Capture current browser state
        state = await browser_manager.get_state()
        
        # Report state to listener
        await on_progress({
            "type": "state",
            "step": self.step_count,
            "url": state.url,
            "title": state.title,
            "screenshot": state.screenshot
        })

        if state.error:
            logger.warning(f"Browser state reported an error: {state.error}")
            await on_progress({
                "type": "log",
                "message": f"Browser warning: {state.error}"
            })

        # 2. Track loop warnings
        loop_warning = ""
        if self.history:
            last_hist = self.history[-1]
            if last_hist.get("status") == "failed" or last_hist.get("action") == "wait":
                loop_warning = f"Warning: The previous action '{last_hist['action']}' on selector '{last_hist.get('selector')}' resulted in {last_hist['status']}. Please try a different approach."

        # 3. Call LLM to decide action
        browser_action = await self.get_next_action(state, loop_warning=loop_warning)
        
        logger.info(f"Decision: {browser_action.action.value.upper()} - {browser_action.thought}")
        
        # Send action details to listener
        await on_progress({
            "type": "action",
            "step": self.step_count,
            "thought": browser_action.thought,
            "action": browser_action.action.value,
            "params": browser_action.params
        })

        # Check loop thresholds
        sel = browser_action.params.get("selector", "")
        loop_warning = self.detect_loops_and_get_warning(browser_action.action.value, sel)

        # 4. Handle Terminal actions
        if browser_action.action == ActionType.COMPLETE:
            summary = browser_action.params.get("summary", "Task complete.")
            await on_progress({
                "type": "completed",
                "status": "success",
                "summary": summary
            })
            return False

        if browser_action.action == ActionType.FAIL:
            reason = browser_action.params.get("reason", "Task failed.")
            await on_progress({
                "type": "completed",
                "status": "failed",
                "summary": f"Failed: {reason}"
            })
            return False

        if self.step_count >= self.max_steps:
            await on_progress({
                "type": "completed",
                "status": "failed",
                "summary": "Exceeded maximum allowed steps (15) without completion."
            })
            return False

        # 5. Execute Non-terminal action
        status = "success"
        error_msg = ""
        
        try:
            if browser_action.action == ActionType.NAVIGATE:
                url = browser_action.params.get("url", "")
                await browser_manager.navigate(url)
                
            elif browser_action.action == ActionType.CLICK:
                selector = browser_action.params.get("selector", "")
                await browser_manager.click(selector)
                
            elif browser_action.action == ActionType.TYPE:
                selector = browser_action.params.get("selector", "")
                text = browser_action.params.get("text", "")
                await browser_manager.type_text(selector, text)
                
            elif browser_action.action == ActionType.PRESS:
                key = browser_action.params.get("key", "Enter")
                await browser_manager.press_key(key)
                
            elif browser_action.action == ActionType.SCROLL:
                direction = browser_action.params.get("direction", "down")
                await browser_manager.scroll(direction)
                
            elif browser_action.action == ActionType.WAIT:
                seconds = browser_action.params.get("seconds", 2)
                await browser_manager.wait(seconds)
                
            else:
                raise ValueError(f"Unknown action type: {browser_action.action}")

        except Exception as e:
            logger.error(f"Error executing action {browser_action.action}: {e}")
            status = "failed"
            error_msg = str(e)
            await on_progress({
                "type": "log",
                "message": f"Action error: {error_msg}"
            })

        # Save to history
        self.history.append({
            "step": self.step_count,
            "thought": browser_action.thought,
            "action": browser_action.action.value,
            "selector": sel,
            "status": status if status == "success" else f"failed ({error_msg})",
        })

        return True
