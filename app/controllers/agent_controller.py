from app.models.agent_model import AgentRequest, AgentResponse
from app.schemas.analysis import AnalysisRequest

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
    1. Converts API request -> AnalysisRequest
    2. Runs MasterAgent (which runs all workers in parallel)
    3. Returns formatted AgentResponse
    """
    print(f"Controller processing for molecule: {data.query}")
    
    # 1. Map Input
    # We assume data.query is the 'molecule_name'
    analysis_req = AnalysisRequest(
        molecule_name=data.query,
        complexity=_map_complexity(data.complexity),
    )

    # 2. Run Pipeline (Async)
    pipeline_result = await master_agent_instance.run_pipeline(analysis_req)

    # 3. Map Output
    # We extract the generated text report and the run ID
    return AgentResponse(
        agent_id=pipeline_result.run_id,
        analysis=pipeline_result.report_content,
        recommendation=extract_recommendation(pipeline_result.report_content)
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