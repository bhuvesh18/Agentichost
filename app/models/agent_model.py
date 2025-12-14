from pydantic import BaseModel
from typing import Dict, Any

class AgentRequest(BaseModel):
    query: str
    complexity: int | None = 2

class AgentResponse(BaseModel):
    agent_id: str
    analysis: str
    recommendation: str
    # New fields for frontend charts
    grading: Dict[str, float] 
    visual_data: Dict[str, Any]