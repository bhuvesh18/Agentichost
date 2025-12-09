from fastapi import APIRouter
from app.models.agent_model import AgentRequest, AgentResponse
from app.controllers.agent_controller import process_agent_task

router = APIRouter()

@router.post("/run-agent", response_model=AgentResponse)
async def run_agent(request: AgentRequest):
    # Pass data to the controller procedure
    # KEY CHANGE: Added 'await' because process_agent_task is now async
    return await process_agent_task(request)