import re
import time
from google import genai
from google.genai import types, errors
from rich.console import Console
from config import GEMINI_API_KEY, GEMINI_CHAT_MODEL, GEMINI_MAX_OUTPUT_TOKENS
from rag.indexer import retrieve, detect_car_types
from memory.conversation import (
    new_session, load_session, save_session,
    add_message, to_gemini_history,
)

_gemini_client: genai.Client | None = None
console = Console(highlight=False)


def _get_client() -> genai.Client:
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    return _gemini_client


def _parse_retry_delay(error_message: str) -> int:
    """Extrai o delay sugerido pela API no erro 429."""
    match = re.search(r"retry in (\d+(?:\.\d+)?)s", error_message)
    if match:
        return max(int(float(match.group(1))) + 2, 10)
    return 30


def _is_daily_limit(error_message: str) -> bool:
    return "PerDay" in error_message


def _stream_with_retry(chat, prompt: str, max_retries: int = 3) -> str:
    """Envia mensagem com retry automático em caso de rate limit (429)."""
    for attempt in range(max_retries):
        try:
            text = ""
            for chunk in chat.send_message_stream(prompt):
                if chunk.text:
                    print(chunk.text, end="", flush=True)
                    text += chunk.text
            print()
            return text
        except errors.ClientError as e:
            if e.code == 429 and attempt < max_retries - 1:
                msg = str(e)
                if _is_daily_limit(msg):
                    console.print(
                        "\n[red bold]Cota diaria do Gemini atingida.[/red bold]\n"
                        "[yellow]A API gratuita tem limite de requests por dia.\n"
                        f"Modelo atual: {GEMINI_CHAT_MODEL}\n"
                        "Opcoes:\n"
                        "  1. Aguarde ate amanha para a cota resetar\n"
                        "  2. Troque para outro modelo no .env: GEMINI_CHAT_MODEL=gemini-1.5-flash[/yellow]"
                    )
                    raise
                wait = _parse_retry_delay(msg)
                console.print(
                    f"\n[yellow]Rate limit temporario. Aguardando {wait}s...[/yellow]"
                )
                time.sleep(wait)
            else:
                raise
    return ""


class BaseAgent:
    SYSTEM_PROMPT = ""
    AGENT_TYPE = ""

    def __init__(self, session_id: str | None = None):
        self.session = (
            load_session(session_id) if session_id else new_session(self.AGENT_TYPE)
        )
        if self.session is None:
            raise ValueError(f"Sessao '{session_id}' nao encontrada.")
        self._init_chat()

    def _init_chat(self):
        history = to_gemini_history(self.session["messages"])
        cfg = types.GenerateContentConfig(
            temperature=0.7,
            max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS,
            system_instruction=self.SYSTEM_PROMPT,
        )
        self.chat = _get_client().chats.create(
            model=GEMINI_CHAT_MODEL,
            config=cfg,
            history=history,
        )

    def _build_context(self, query: str) -> str:
        car_types = detect_car_types(query)
        results = retrieve(query, car_types=car_types, top_k=4)
        if not results:
            return ""
        ctx_parts = []
        for r in results:
            score_pct = int(r["score"] * 100)
            ctx_parts.append(f"[Relevancia: {score_pct}%]\n{r['documento']}")
        return "\n\n---\n\n".join(ctx_parts)

    def _build_prompt(self, user_query: str, context: str) -> str:
        if context:
            return (
                f"Contexto com dados atualizados dos veiculos:\n\n{context}\n\n"
                f"---\n\nPergunta do usuario: {user_query}"
            )
        return user_query

    def chat_turn(self, user_input: str) -> str:
        context = self._build_context(user_input)
        prompt = self._build_prompt(user_input, context)

        console.print()
        response_text = _stream_with_retry(self.chat, prompt)

        add_message(self.session, "user", user_input)
        add_message(self.session, "model", response_text)
        save_session(self.session)

        return response_text

    @property
    def session_id(self) -> str:
        return self.session["session_id"]
