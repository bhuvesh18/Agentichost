"""
Gemini API Service for query generation and response customization.
"""
import os
from typing import Optional, Dict, Any
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()


class GeminiService:
    """
    Service class to interact with Google's Gemini API.
    Handles query generation and response customization.
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Gemini service with API key.
        """
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError(
                "Gemini API key not found. Please set GEMINI_API_KEY environment variable."
            )
        
        genai.configure(api_key=self.api_key)
        
        # First, list available models to see what's actually available
        print("Initializing Gemini Service...")
        available_model_names = []
        try:
            print("Fetching available models from API...")
            all_models = genai.list_models()
            for m in all_models:
                if 'generateContent' in m.supported_generation_methods:
                    # Extract model name (remove 'models/' prefix if present)
                    model_name = m.name.split('/')[-1] if '/' in m.name else m.name
                    available_model_names.append(model_name)
                    print(f"Found available model: {model_name}")
        except Exception as e:
            print(f"Warning: Could not list models from API: {e}")
            # If listing fails, we'll try common model names
            available_model_names = []
        
        # Priority order of models to try (newer models first)
        preferred_models = ['gemini-1.5-flash', 'gemini-1.5-pro', 'gemini-pro', 'gemini-1.0-pro']
        
        # If we have a list of available models, use the first preferred one that's available
        if available_model_names:
            models_to_try = [m for m in preferred_models if m in available_model_names]
            # If none of preferred models are available, use the first available model
            if not models_to_try:
                models_to_try = [available_model_names[0]]
        else:
            # If we couldn't list models, try preferred models in order
            models_to_try = preferred_models
        
        self.model = None
        
        # Try each model in order
        for model_name in models_to_try:
            try:
                print(f"Initializing model: {model_name}")
                self.model = genai.GenerativeModel(model_name)
                self.current_model_name = model_name
                print(f"Successfully initialized model: {model_name}")
                break
            except Exception as e:
                print(f"Model {model_name} initialization failed: {e}")
                continue
        
        if self.model is None:
            raise ValueError(
                f"No working Gemini model found. "
                f"Tried models: {models_to_try}. "
                f"Available models from API: {available_model_names if available_model_names else 'Could not fetch'}. "
                f"Please check your API key and model availability."
            )
        
        # Store available models for fallback if current model fails
        self.available_models = available_model_names if available_model_names else models_to_try
        self.current_model_name = models_to_try[0] if models_to_try else None  # Track which model we're using
    def generate_query(
        self,
        user_input: str,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate an enhanced/optimized query from user input.
        
        Args:
            user_input: The original user query/input
            context: Optional context dictionary for query enhancement
            
        Returns:
            Enhanced query string
        """
        context_str = ""
        if context:
            context_str = f"\nContext: {context}"
        
        prompt = f"""You are a pharmaceutical research assistant. 
Given the user's input, generate an optimized and comprehensive query for pharmaceutical analysis.

User Input: {user_input}
{context_str}

Generate a well-structured query that:
1. Clarifies the molecule/drug name
2. Identifies key analysis dimensions needed
3. Includes relevant pharmaceutical terminology
4. Is suitable for pharmaceutical market research

Return only the optimized query, nothing else:"""

        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            print(f"Error generating query with Gemini (model: {getattr(self, 'current_model_name', 'unknown')}): {e}")
            # Try to use a fallback model if available
            if hasattr(self, 'available_models') and self.available_models:
                for fallback_model_name in self.available_models:
                    if fallback_model_name != getattr(self, 'current_model_name', ''):
                        try:
                            print(f"Trying fallback model: {fallback_model_name}")
                            fallback_model = genai.GenerativeModel(fallback_model_name)
                            response = fallback_model.generate_content(prompt)
                            # Update to use the working model
                            self.model = fallback_model
                            self.current_model_name = fallback_model_name
                            print(f"Successfully switched to model: {fallback_model_name}")
                            return response.text.strip()
                        except Exception as fallback_error:
                            print(f"Fallback model {fallback_model_name} also failed: {fallback_error}")
                            continue
            # If all models fail, return original input
            print("All Gemini models failed, using original query")
            return user_input

    def customize_response(
        self,
        raw_report: str,
        query: str,
        customization_instructions: Optional[str] = None
    ) -> str:
        """
        Customize and enhance the generated report using Gemini.
        
        Args:
            raw_report: The raw report content to customize
            query: Original query for context
            customization_instructions: Optional specific customization instructions
            
        Returns:
            Customized report string
        """
        instructions = customization_instructions or (
            "Enhance this pharmaceutical analysis report to be more professional, "
            "insightful, and actionable. Maintain all factual data but improve "
            "readability, add strategic insights, and ensure executive-level clarity."
        )
        
        prompt = f"""You are a pharmaceutical business analyst expert. 
Customize and enhance the following analysis report based on the original query.

Original Query: {query}

Customization Instructions: {instructions}

Raw Report:
{raw_report}

Please provide a customized, professional, and enhanced version of this report that:
1. Maintains all factual accuracy
2. Improves clarity and readability
3. Adds strategic insights and recommendations
4. Uses professional pharmaceutical industry terminology
5. Is suitable for executive presentation

Return the complete customized report:"""

        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            print(f"Error customizing response with Gemini: {e}")
            # Fallback to original report
            return raw_report

    def generate_insights(
        self,
        agent_results: list,
        query: str
    ) -> str:
        """
        Generate additional insights from agent results using Gemini.
        
        Args:
            agent_results: List of agent result summaries
            query: Original query for context
            
        Returns:
            Generated insights string
        """
        results_summary = "\n".join([
            f"- {result.agent_name}: {result.summary}"
            for result in agent_results
        ])
        
        prompt = f"""You are a pharmaceutical strategy consultant.
Based on the following analysis results for the query "{query}", generate strategic insights and recommendations.

Analysis Results:
{results_summary}

Provide:
1. Key strategic insights
2. Risk assessment
3. Actionable recommendations
4. Market opportunities

Format as a concise, professional analysis:"""

        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            print(f"Error generating insights with Gemini: {e}")
            return "Additional insights could not be generated at this time."

