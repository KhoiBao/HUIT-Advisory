import logging
import os
from google import genai
from google.genai import types
from services.config_service import config
from services.prompt_service import SYSTEM_INSTRUCTION

logger = logging.getLogger(__name__)


class GeminiLLM:
    def __init__(self):
        self.model = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash')
        self.client = genai.Client(
            api_key=config['gemini_api_key'],
            http_options=types.HttpOptions(timeout=120000),
        )

    def stream_answer(self, prompt, conversation=()):
        contents = []
        for msg in conversation[-8:]:
            if msg.get('role') not in ('user', 'assistant') or not msg.get('content'):
                continue
            contents.append(types.Content(
                role='user' if msg['role'] == 'user' else 'model',
                parts=[types.Part(text=msg['content'][:4000])],
            ))
        contents.append(types.Content(role='user', parts=[types.Part(text=prompt)]))
        # Gemini 3 supports levels rather than a numeric thinking budget.
        # Other model families keep their own default configuration.
        thinking = None
        if self.model.startswith('gemini-3'):
            level = os.getenv('GEMINI_THINKING_LEVEL', 'low').strip().lower()
            if level not in ('low', 'high', 'default'):
                raise ValueError('GEMINI_THINKING_LEVEL must be low, high or default')
            if level != 'default':
                thinking = types.ThinkingConfig(thinking_level=level)
        stream = self.client.models.generate_content_stream(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.1,
                max_output_tokens=int(os.getenv('CHAT_MAX_OUTPUT_TOKENS', '4096')),
                thinking_config=thinking,
            ),
        )
        try:
            for chunk in stream:
                for candidate in chunk.candidates or []:
                    reason = getattr(candidate, 'finish_reason', None)
                    if reason and str(getattr(reason, 'value', reason)) not in ('STOP', 'FINISH_REASON_UNSPECIFIED'):
                        raise RuntimeError(f'Generation did not finish normally: {reason}')
                    for part in getattr(candidate.content, 'parts', None) or []:
                        if part.text and not getattr(part, 'thought', False):
                            yield part.text
                if chunk.usage_metadata:
                    logger.info('Gemini model=%s usage=%s', self.model, chunk.usage_metadata)
        finally:
            close = getattr(stream, 'close', None)
            if close:
                close()

    def call_gemini_api(self, prompt, conversation=()):
        return ''.join(self.stream_answer(prompt, conversation))

    def is_meaningful(self, text):
        # Unanswered logging must not add another LLM round trip.
        return len(text.strip()) >= 3 and text.strip().lower() not in {
            'chào', 'hi', 'hello', 'xin chào', 'cảm ơn', 'thanks', 'ok', 'tạm biệt',
        }
