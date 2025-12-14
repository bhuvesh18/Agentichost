import os
import google.generativeai as genai
from typing import List
from fpdf import FPDF
from ..schemas.analysis import AnalysisRequest, AgentResult, GradingBreakdown

class ReportGeneratorAgent:
    """
    Uses Google Gemini to synthesize a report and FPDF to generate a downloadable file.
    """

    def __init__(self):
        api_key = os.getenv("GOOGLE_API_KEY")
        if api_key:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel("gemini-pro")
        else:
            self.model = None

    def generate_report(
        self,
        request: AnalysisRequest,
        grading: GradingBreakdown,
        results: List[AgentResult],
    ) -> str:
        
        # Prepare context for Gemini
        context = f"Molecule: {request.molecule_name}\n"
        context += f"Overall Grade: {grading.overall_score:.2f}\n\n"
        for r in results:
            context += f"Agent {r.agent_name}: {r.summary}\n"

        if self.model:
            try:
                prompt = (
                    f"You are a pharmaceutical strategy expert. Based on the following data, "
                    f"write a professional executive summary and strategic recommendation for {request.molecule_name}.\n\n"
                    f"Data:\n{context}"
                )
                response = self.model.generate_content(prompt)
                return response.text
            except Exception as e:
                return f"Gemini Error: {e}. Fallback: {context}"
        
        return context

    def create_pdf(self, filename: str, content: str) -> str:
        """
        Create a PDF file and return the absolute path.
        
        Args:
            filename: Name of the PDF file
            content: Text content to include in the PDF
            
        Returns:
            Absolute path to the created PDF file
        """
        # Create a temp directory if it doesn't exist, or use current directory
        import tempfile
        temp_dir = tempfile.gettempdir()
        filepath = os.path.join(temp_dir, filename)
        
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        
        # Title
        pdf.set_font("Arial", 'B', 16)
        pdf.cell(200, 10, txt="PharmaAI Strategic Report", ln=1, align='C')
        pdf.ln(10)
        
        # Content
        pdf.set_font("Arial", size=11)
        # simplistic wrapping
        pdf.multi_cell(0, 10, content.encode('latin-1', 'replace').decode('latin-1'))
        
        # Save
        pdf.output(filepath)
        return filepath