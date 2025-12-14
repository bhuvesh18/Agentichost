from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from app.models.agent_model import AgentRequest, AgentResponse
from app.controllers.agent_controller import process_agent_task
from app.agents.report_generator import ReportGeneratorAgent
import os

router = APIRouter()
report_gen = ReportGeneratorAgent()

@router.post("/run-agent", response_model=AgentResponse)
async def run_agent(request: AgentRequest):
    return await process_agent_task(request)

@router.post("/generate-pdf")
async def generate_pdf(data: dict):
    """
    Receives report text and returns a PDF file.
    """
    text = data.get("text", "")
    filename = "report.pdf"
    path = report_gen.create_pdf(filename, text)
    
    return FileResponse(path, media_type='application/pdf', filename=filename)