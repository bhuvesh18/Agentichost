# backend/app/agents/patents_trials/clinical_trials.py
from typing import Any, Dict
from ..base import BaseAgent
from ...schemas.analysis import AnalysisRequest


class ClinicalTrialAgent(BaseAgent):
    """
    Looks at ongoing trials / label expansions (simulated).
    """

    async def run(self, request: AnalysisRequest):
        complexity = request.complexity
        patent_score = self._apply_complexity(0.68, complexity)

        data: Dict[str, Any] = {
            "ongoing_trials_count": 12,
            "indication_expansion_potential_score": 0.7,
            "safety_signal_risk_score": 0.2,
            "patents_and_trials_score": patent_score,
        }

        summary = (
            f"Clinical trial activity for {request.molecule_name or 'the molecule'} is healthy with "
            "multiple ongoing studies and limited safety concerns, supporting sustainable long-term demand."
        )

        return self._result(summary=summary, raw_data=data)