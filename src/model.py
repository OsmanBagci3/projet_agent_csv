"""Fabrique du modele. 
Stack gelee : Claude Haiku 5.5.
"""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

MODEL = "anthropic:claude-haiku-5-5"
REASONING_EFFORT = "low"  # Haiku 5.5 reflechit par defaut en 'medium' : trop lent/cher ici
MAX_TOKENS = 1024


def get_model(**overrides):
    """Renvoie le chat model gele du projet.

    Si premier appel echoue en parlant de 'temperature' ou de 'thinking',
    passer REASONING_EFFORT a None.
    """
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY absente : copie .env.example vers .env")
    kwargs = {"max_tokens": MAX_TOKENS}
    if REASONING_EFFORT:
        kwargs["reasoning_effort"] = REASONING_EFFORT
    kwargs.update(overrides)
    return init_chat_model(MODEL, **kwargs)
