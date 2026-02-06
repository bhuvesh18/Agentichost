import os
from typing import List, Optional, TYPE_CHECKING
from fpdf import FPDF
from ..schemas.analysis import AnalysisRequest, AgentResult, GradingBreakdown

if TYPE_CHECKING:
    from ..services.gemini_service import GeminiService


class ReportGeneratorAgent:
    """
    Synthesizes the final report using the shared LLM (Gemini with Groq fallback).
    Uses real API only; no dummy output.
    """

    def __init__(self, llm_service: Optional["GeminiService"] = None):
        self.llm_service = llm_service

    def generate_report(
        self,
        request: AnalysisRequest,
        grading: GradingBreakdown,
        results: List[AgentResult],
        fallback_used_list: Optional[List[str]] = None,
    ) -> str:
        context = f"Target Molecule: {request.molecule_name}\n"
        context += f"Indication: {getattr(request, 'target_indication', 'N/A')}\n"
        context += f"Projected Feasibility Score: {grading.overall_score:.2f}/1.0\n\n"
        context += "--- RAW AGENT INTELLIGENCE ---\n"
        for r in results:
            context += f"[{r.agent_name.upper()}]: {r.summary}\n"
        if getattr(request, "regions", None) and request.regions:
            context += f"\nRegions: {', '.join(request.regions)}\n"
        if getattr(request, "symptoms", None) and request.symptoms:
            context += f"Symptoms: {', '.join(request.symptoms)}\n"
        if getattr(request, "phase", None):
            context += f"Development phase: {request.phase}\n"

        prompt = (
            f"Role: Managing Director of Pharmaceutical Investment Banking.\n"
            f"Task: Write a definitive 'Investment Committee Memorandum' for {request.molecule_name}.\n"
            f"Style: Professional, terse, numerical, devoid of fluff. Use Wall Street Journal style language.\n\n"
            f"INPUT DATA:\n{context}\n\n"
            f"MANDATORY SECTIONS:\n"
            f"1. EXECUTIVE THESIS (The 'Why Now'): Synthesize market demand and strategic fit.\n"
            f"2. TECHNICAL & OPERATIONAL RISKS: Analyze process complexity (P&ID) and scalability.\n"
            f"3. FINANCIAL OUTLOOK: Reference CAPEX/OPEX/IRR implications from the Techno-Economic data.\n"
            f"4. STRATEGIC RECOMMENDATION: Buy, Build, or Partner?\n\n"
            f"Write the report now. Output only the memorandum text, no meta-commentary."
        )

        if self.llm_service:
            try:
                response = self.llm_service._generate_content_with_retry(
                    prompt,
                    operation_name="report_generation",
                    fallback_used_list=fallback_used_list,
                )
                return (response.text or "").strip() or context
            except Exception as e:
                return f"Report generation failed. Please consult raw agent logs. Error: {e}"
        return "LLM Service Unavailable for Report Generation."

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

    def create_pptx(self, filename: str, content: str, title: str = "Investment Memorandum") -> str:
        """
        Create a PowerPoint file from report content and return the absolute path.
        """
        import tempfile
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
            from pptx.dml.color import RgbColor
        except ImportError:
            raise ImportError("python-pptx is required. Install with: pip install python-pptx")

        temp_dir = tempfile.gettempdir()
        filepath = os.path.join(temp_dir, filename)

        prs = Presentation()
        prs.slide_width = Inches(10)
        prs.slide_height = Inches(7.5)

        # Title slide
        slide_layout = prs.slide_layouts[6]  # Blank
        slide = prs.slides.add_slide(slide_layout)
        left = Inches(0.5)
        top = Inches(2)
        width = Inches(9)
        height = Inches(1.2)
        tx = slide.shapes.add_textbox(left, top, width, height)
        tf = tx.text_frame
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(32)
        p.font.bold = True
        p2 = tf.add_paragraph()
        import datetime
        p2.text = f"EY PharmAI • {datetime.datetime.now().strftime('%B %d, %Y')}"
        p2.font.size = Pt(14)
        p2.space_before = Pt(12)

        # Content slides: split by double newline or section headers
        chunks = []
        current = []
        for line in content.split("\n"):
            stripped = line.strip()
            if not stripped:
                if current:
                    chunks.append("\n".join(current))
                    current = []
            elif stripped.startswith(("1.", "2.", "3.", "4.", "###", "SECTION:")):
                if current:
                    chunks.append("\n".join(current))
                current = [stripped]
            else:
                current.append(line)
        if current:
            chunks.append("\n".join(current))

        for chunk in chunks[:12]:  # Limit slides
            slide = prs.slides.add_slide(slide_layout)
            left, top, width, height = Inches(0.5), Inches(0.5), Inches(9), Inches(6.5)
            tx = slide.shapes.add_textbox(left, top, width, height)
            tf = tx.text_frame
            tf.word_wrap = True
            for i, line in enumerate(chunk.split("\n")):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = line[:200] + ("..." if len(line) > 200 else "")
                p.font.size = Pt(14)
                p.space_after = Pt(6)

        prs.save(filepath)
        return filepath