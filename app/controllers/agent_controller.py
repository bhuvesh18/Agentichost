from app.models.agent_model import AgentRequest, AgentResponse
from app.schemas.analysis import AnalysisRequest
from app.services.gemini_service import GeminiService

# --- Import Agents ---
# (Adjust these paths if you kept everything in one file, e.g., from app.agents.worker_agents import ...)
from app.agents.master import MasterAgent
from app.agents.market.exim_trends import EXIMTrendAgent
from app.agents.market.iqvia_insights import IQVIAInsightsAgent
from app.agents.patent_trials.clinical_trials import ClinicalTrialAgent
from app.agents.patent_trials.patent_landscape import PatentLandscapeAgent
from app.agents.production.process_design import ProcessDesignAgent
from app.agents.production.techno_economic import TechnoEconomicAgent
from app.agents.demographics.demographic import DemographicAgent
from app.agents.knowledge.internal_knowledge import InternalKnowledgeAgent
from app.agents.knowledge.web_intelligence import WebIntelligenceAgent

# Initialize Gemini service (with fallback if not available)
gemini_service = None
try:
    gemini_service = GeminiService()
except Exception as e:
    print(f"Warning: Gemini service not initialized: {e}. Query enhancement will be skipped.")

# Initialize the Master Agent globally to reuse it across requests
# This creates the "Team" of workers.
def build_master_agent() -> MasterAgent:
    workers = [
        EXIMTrendAgent(),
        IQVIAInsightsAgent(),
        ClinicalTrialAgent(),
        PatentLandscapeAgent(),
        ProcessDesignAgent(),
        TechnoEconomicAgent(),
        DemographicAgent(),
        InternalKnowledgeAgent(),
        WebIntelligenceAgent(),
    ]
    return MasterAgent(agents=workers)

# Instantiate once
master_agent_instance = build_master_agent()

def _map_complexity(level: int | None) -> str:
    """
    Map incoming numeric complexity to a textual hint that worker agents can use.
    """
    mapping = {1: "low", 2: "normal", 3: "high"}
    return mapping.get(level, "normal")

async def process_agent_task(data: AgentRequest) -> AgentResponse:
    """
    Orchestrates the analysis pipeline:
    1. Enhances query using Gemini (if available)
    2. Converts API request -> AnalysisRequest
    3. Runs MasterAgent (which runs all workers in parallel)
    4. Returns formatted AgentResponse with customized report
    """
    original_query = data.query
    print(f"Controller processing for molecule: {original_query}")
    
    # 1. Enhance query using Gemini if available
    enhanced_query = original_query
    if gemini_service:
        try:
            enhanced_query = gemini_service.generate_query(
                user_input=original_query,
                context={"complexity": _map_complexity(data.complexity)}
            )
            print(f"Query enhanced: {original_query} -> {enhanced_query}")
        except Exception as e:
            print(f"Error enhancing query with Gemini: {e}. Using original query.")
            enhanced_query = original_query
    
    # 2. Map Input
    # Use enhanced query as the 'molecule_name'
    analysis_req = AnalysisRequest(
        molecule_name=enhanced_query,
        complexity=_map_complexity(data.complexity),
    )

    # 3. Run Pipeline (Async)
    pipeline_result = await master_agent_instance.run_pipeline(analysis_req)

    # 4. Extract grading dict (already converted in master.py)
    grading_dict = pipeline_result.grading or {}

    # 5. Mock data for the Line Chart (in a real app, this comes from TechnoEconomicAgent)
    visual_data = {
        "revenue_projection": [
            {"year": "2025", "revenue": 12, "cost": 30},
            {"year": "2026", "revenue": 45, "cost": 32},
            {"year": "2027", "revenue": 88, "cost": 35},
            {"year": "2028", "revenue": 120, "cost": 38},
            {"year": "2029", "revenue": 160, "cost": 40},
        ]
    }

    # 6. Map Output - Return formatted AgentResponse with all required fields
    return AgentResponse(
        agent_id=pipeline_result.run_id,
        analysis=pipeline_result.report_content,
        recommendation=extract_recommendation(pipeline_result.report_content),
        grading=grading_dict,
        visual_data=visual_data
    )

def extract_recommendation(report_text: str) -> str:
    """
    Helper to extract the conclusion or generate a simple recommendation string.
    """
    if "highly attractive" in report_text:
        return "High Priority: Proceed with detailed feasibility."
    elif "moderately attractive" in report_text:
        return "Medium Priority: Further due diligence required."
    else:
        return "Low Priority: Evaluate risks carefully before proceeding."