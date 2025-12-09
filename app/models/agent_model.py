from pydantic import BaseModel

# Input Schema
class AgentRequest(BaseModel):
    query: str
    complexity: int | None = 2

# Output Schema
class AgentResponse(BaseModel):
    agent_id: str
    analysis: str
    recommendation: str