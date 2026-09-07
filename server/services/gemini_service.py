from langchain.llms.base import LLM
import logging
from google import genai
from services.config_service import config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class GeminiLLM(LLM):
    """Custom LLM wrapper for Gemini using the genai library."""

    @property
    def _llm_type(self) -> str:
        return "gemini"

    def call_gemini_api(self, prompt: str) -> str:
        client = genai.Client(api_key=config["gemini_api_key"])
        # Prepare contents for the API call
        contents = [{"parts": [{"text": prompt}]}]
        # Call Gemini API with generation config for deterministic, concise output
        from google.genai import types
        response = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=1024,
                top_p=0.95,
            )
        )
        usage = response.usage_metadata
        logger.info(
            f"Tokens - prompt: {usage.prompt_token_count} | "
            f"response: {usage.candidates_token_count} | "
            f"total: {usage.total_token_count}"
        )
        response_text = response.text
        logging.info("[Gemini response]: %s", response_text)
        return response_text

    def _call(self, prompt: str, stop: list = None) -> str:
        # Use our custom call_gemini_api to obtain the response text.
        response_text = self.call_gemini_api(prompt)
        return response_text

    def is_meaningful(self, text: str) -> bool:
        """
        Classifies if a query is meaningful (seeking information) or 
        just noise (greetings, simple thanks, etc.)
        """
        if not text or len(text.strip()) < 3:
            return False
            
        # Heuristic for common Vietnamese greetings
        common_greetings = ["chào", "hi", "hello", "xin chào", "tạm biệt", "cảm ơn", "thanks", "ok", "được", "ừ"]
        if text.strip().lower() in common_greetings:
            return False
            
        # Use LLM for more complex classification
        prompt = f"""
        Classify if the following user query is a meaningful question seeking information, 
        or if it is just a greeting, simple acknowledgment, or noise.
        Query: "{text}"
        Respond with only 'MEANINGFUL' or 'NOISE'.
        """
        response = self.call_gemini_api(prompt).strip().upper()
        return "MEANINGFUL" in response

    @property
    def _identifying_params(self):
        return {"model": "gemini-2.5-flash"}
