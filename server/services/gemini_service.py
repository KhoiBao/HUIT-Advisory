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
        # Call Gemini API with the specified model
        response = client.models.generate_content(
            model="gemini-2.5-flash", contents=contents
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

    @property
    def _identifying_params(self):
        return {"model": "gemini-2.0-flash"}
