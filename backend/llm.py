"""VoiceBrief structured generation, with local validation and no quota sleeps."""
from typing import TypeVar

from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from .config import GEMINI_MODEL, get_gemini_client

Result = TypeVar("Result", bound=BaseModel)


class GenerationError(RuntimeError):
    pass


def generate_json(*, system: str, prompt: str, schema: type[Result],
                  temperature: float = 0.0) -> Result:
    config = types.GenerateContentConfig(
        system_instruction=system, temperature=temperature,
        response_mime_type="application/json",
        response_json_schema=schema.model_json_schema(),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    try:
        response = get_gemini_client().models.generate_content(
            model=GEMINI_MODEL, contents=prompt, config=config,
        )
        return schema.model_validate_json(response.text or "", strict=True)
    except errors.APIError as exc:
        if exc.code == 429:
            raise GenerationError("Gemini quota reached. Try later.") from None
        raise GenerationError("Gemini request failed.") from None
    except ValidationError:
        raise GenerationError("Missing or invalid structured reply.") from None
