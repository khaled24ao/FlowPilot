from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from enum import Enum

class ActionType(str, Enum):
    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    PRESS = "press"
    SCROLL = "scroll"
    WAIT = "wait"
    COMPLETE = "complete"
    FAIL = "fail"

class BrowserAction(BaseModel):
    thought: str = Field(
        ..., 
        description="Reasoning process: Explain what needs to be done and why based on current browser state."
    )
    action: ActionType = Field(
        ..., 
        description="The action type to perform next."
    )
    params: Dict[str, Any] = Field(
        default_factory=dict,
        description="Parameters for the action. For 'navigate': {'url': '...'}. For 'click': {'selector': '...'}. For 'type': {'selector': '...', 'text': '...'}. For 'press': {'key': '...'}. For 'scroll': {'direction': 'up'|'down'}. For 'wait': {'seconds': 5}. For 'complete': {'summary': '...'}. For 'fail': {'reason': '...'}"
    )

class InteractiveElement(BaseModel):
    tag_name: str
    text: str
    selector: str
    attributes: Dict[str, str]

class BrowserState(BaseModel):
    url: str
    title: str
    screenshot: Optional[str] = None  # Base64 encoded JPEG/PNG
    interactive_elements: List[InteractiveElement] = []
    error: Optional[str] = None

class WebSocketEventType(str, Enum):
    LOG = "log"
    SCREENSHOT = "screenshot"
    ACTION = "action"
    STATE = "state"
    COMPLETED = "completed"
    ERROR = "error"

class WebSocketEvent(BaseModel):
    type: WebSocketEventType
    payload: Dict[str, Any]
