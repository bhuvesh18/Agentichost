import requests
from typing import Any, Dict
from ..base import BaseAgent
from ...schemas.analysis import AnalysisRequest

class ClinicalTrialAgent(BaseAgent):
    """
    Fetches real active trials from ClinicalTrials.gov API v2.
    """

    async def run(self, request: AnalysisRequest):
        molecule = request.molecule_name
        
        # ClinicalTrials.gov API v2 endpoint
        url = "https://clinicaltrials.gov/api/v2/studies"
        # Fix: Corrected typo "Ctive" to "Active" and use proper status values
        # API expects status values separated by OR (|) operator
        params = {
            "query.term": molecule,
            "filter.overallStatus": "RECRUITING|ACTIVE_NOT_RECRUITING|ENROLLING_BY_INVITATION",
            "pageSize": 5
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            json_data = response.json()
            studies = json_data.get("studies", [])
            count = len(studies)
            
            # Extract simple trial titles for the report
            trial_titles = [
                s.get("protocolSection", {}).get("identificationModule", {}).get("briefTitle", "Unknown Trial")
                for s in studies
            ]
        except Exception as e:
            print(f"Clinical Trials API Error: {e}")
            count = 0
            trial_titles = ["Error fetching real trial data."]

        # Heuristic scoring based on real count
        # More trials = better score (capped at 1.0)
        score = min(0.3 + (count * 0.1), 0.95) if count > 0 else 0.4
        
        # Apply complexity adjustment
        final_score = self._apply_complexity(score, request.complexity)

        data: Dict[str, Any] = {
            "ongoing_trials_count": count,
            "top_trials": trial_titles[:3],
            "indication_expansion_potential_score": 0.75 if count > 2 else 0.4,
            "patents_and_trials_score": final_score,
        }

        summary = (
            f"Found {count} active/recruiting trials for {molecule}. "
            f"Key studies include: {', '.join(trial_titles[:2])}."
        )

        return self._result(summary=summary, raw_data=data)