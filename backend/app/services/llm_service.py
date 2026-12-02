"""
Google Gemini LLM service using the official `google-genai` Python SDK.

Provides:
1. Structured JSON output parsing into Pydantic models.
2. Conversational tool-calling turns routed through a controlled backend dispatcher.
3. Grounded job-match explanations.
4. Graceful error/rate-limit handling without fabricating LLM responses.
"""

import logging
from typing import Any, List, Optional, Tuple, Type, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMUnavailableError(RuntimeError):
    """Raised when Gemini cannot be reached or no API key is configured."""


class LLMService:
    """Thin, safe wrapper around the official google-genai Client."""

    def __init__(self, api_key: Optional[str] = None, model_name: Optional[str] = None):
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self.model_name = model_name or settings.gemini_model
        self._client: Optional[genai.Client] = None

    @property
    def is_available(self) -> bool:
        key = self.api_key
        return bool(key) and "your_" not in key.lower() and "placeholder" not in key.lower()

    def _get_client(self) -> genai.Client:
        if not self.is_available:
            raise LLMUnavailableError(
                "GEMINI_API_KEY is not configured. Add a valid key to backend/.env to enable Gemini features."
            )
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_structured(
        self,
        prompt: str,
        schema: Type[T],
        system_instruction: Optional[str] = None,
        temperature: float = 0.1,
    ) -> T:
        """
        Use Gemini structured outputs (`response_schema`) to guarantee a response
        matching the supplied Pydantic model.
        """
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=schema,
        )
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )
            if response.parsed is not None and isinstance(response.parsed, schema):
                return response.parsed
            if response.text:
                return schema.model_validate_json(response.text)
            raise LLMUnavailableError("Gemini returned an empty structured response.")
        except genai_errors.APIError as exc:
            logger.warning("Gemini APIError during structured generation: %s", exc)
            raise LLMUnavailableError(f"Gemini API error ({exc.code}): {exc.message}") from exc
        except Exception as exc:
            logger.warning("Unexpected error during Gemini structured generation: %s", exc)
            raise LLMUnavailableError(f"Gemini request failed: {exc}") from exc

    def generate_text(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.3,
    ) -> str:
        """Generate plain text grounded in the provided prompt."""
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        )
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )
            return (response.text or "").strip()
        except genai_errors.APIError as exc:
            logger.warning("Gemini APIError during text generation: %s", exc)
            raise LLMUnavailableError(f"Gemini API error ({exc.code}): {exc.message}") from exc
        except Exception as exc:
            logger.warning("Unexpected error during Gemini text generation: %s", exc)
            raise LLMUnavailableError(f"Gemini request failed: {exc}") from exc

    def run_tool_calling_conversation(
        self,
        contents: List[types.Content],
        tool_declarations: List[types.FunctionDeclaration],
        system_instruction: str,
        execute_tool_fn,
        max_steps: int = 5,
    ) -> Tuple[str, List[dict]]:
        """
        Execute a controlled multi-step Gemini function-calling loop.

        We disable SDK automatic function execution and instead validate and run
        every requested function call through `execute_tool_fn` (our ToolDispatcher).
        """
        client = self._get_client()
        tools = [types.Tool(function_declarations=tool_declarations)]
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools,
            temperature=0.2,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        conversation_contents = list(contents)
        executed_traces: List[dict] = []

        for _ in range(max_steps):
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=conversation_contents,
                    config=config,
                )
            except genai_errors.APIError as exc:
                logger.warning("Gemini APIError in tool loop: %s", exc)
                raise LLMUnavailableError(f"Gemini API error ({exc.code}): {exc.message}") from exc
            except Exception as exc:
                logger.warning("Unexpected error in Gemini tool loop: %s", exc)
                raise LLMUnavailableError(f"Gemini request failed: {exc}") from exc

            function_calls = response.function_calls or []
            if not function_calls:
                return (response.text or "").strip(), executed_traces

            # Append model turn requesting tool call(s)
            if response.candidates and response.candidates[0].content:
                conversation_contents.append(response.candidates[0].content)

            # Execute each validated tool call and return FunctionResponse parts
            response_parts: List[types.Part] = []
            for fc in function_calls:
                name = fc.name or ""
                args = dict(fc.args or {})
                tool_result, trace = execute_tool_fn(name, args)
                executed_traces.append(trace)
                response_parts.append(
                    types.Part.from_function_response(
                        name=name,
                        response={"result": tool_result},
                    )
                )

            conversation_contents.append(types.Content(role="user", parts=response_parts))

        # Safety stop if max tool steps reached: ask for final synthesis without tools
        try:
            final_resp = client.models.generate_content(
                model=self.model_name,
                contents=conversation_contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.2,
                ),
            )
            return (final_resp.text or "").strip(), executed_traces
        except Exception as exc:
            raise LLMUnavailableError(f"Gemini final synthesis failed: {exc}") from exc


def get_llm_service() -> LLMService:
    """Create an LLMService reflecting current settings."""
    return LLMService()
