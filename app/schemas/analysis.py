from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

# --- Request Models ---
class AnalysisRequest(BaseModel):
    molecule_name: str
    target_indication: Optional[str] = None
    complexity: Optional[str] = "normal"  # Mapping from your AgentRequest

# --- Result Models ---
@dataclass
class AgentResult:
    agent_name: str
    summary: str
    raw_data: Dict[str, Any]

@dataclass
class GradingBreakdown:
    market_demand: float
    production_feasibility: float
    demographics: float
    patents_and_trials: float
    competition: float
    overall_score: float

class AnalysisResponse(BaseModel):
    run_id: str
    # Note: Grading/Results are dataclasses, Pydantic handles them if configured, 
    # but for simple JSON response we might just return the report content.
    report_content: str
    status: str