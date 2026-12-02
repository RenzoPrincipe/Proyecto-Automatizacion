"""AutolandLLM: Llama 3.2 3B Instruct local (transformers) + adaptador QLoRA, expuesto como ChatModel de LangChain.

Además del chat, ofrece `score_options()`: probabilidad de cada opción (log-verosimilitud
normalizada con softmax). Es lo que usa la capa de decisión cuando DECISION_BACKEND=llm.
"""
from __future__ import annotations

import json
import logging
import math
import re
import threading
import uuid
from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict

log = logging.getLogger(__name__)

_LOCK = threading.Lock()  # los subagentes paralelos comparten un solo modelo en GPU

ROLE = {"human": "user", "ai": "assistant", "system": "system", "tool": "tool"}


def to_chat(messages: list[BaseMessage]) -> list[dict]:
    out = []
    for m in messages:
        d = {"role": ROLE.get(m.type, "user"), "content": str(m.content)}
        if getattr(m, "tool_calls", None):  # turno del asistente que pidió herramientas
            d["tool_calls"] = [{"type": "function", "function": {"name": tc["name"], "arguments": tc["args"]}}
                               for tc in m.tool_calls]
        out.append(d)
    return out


def parse_tool_calls(texto: str) -> list[dict]:
    """Llama 3.2 emite las llamadas como JSON {"name": ..., "parameters": {...}} (una o varias, separadas por ';')."""
    llamadas = []
    for parte in re.split(r";\s*(?=\{)", texto.strip()):
        try:
            d = json.loads(parte)
        except json.JSONDecodeError:
            return []
        if not isinstance(d, dict) or "name" not in d:
            return []
        llamadas.append({"name": d["name"], "args": d.get("parameters") or d.get("arguments") or {},
                         "id": "call_" + uuid.uuid4().hex[:8]})
    return llamadas


class LocalLlamaChat(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    model: Any = None
    tokenizer: Any = None
    model_path: str = ""
    adapter_path: str | None = None
    max_new_tokens: int = 256
    temperature: float = 0.0
    herramientas: list[dict] = []   # esquemas OpenAI de las herramientas enlazadas con bind_tools

    def bind_tools(self, tools, **kwargs: Any) -> "LocalLlamaChat":
        """Tool calling nativo de Llama 3.2: el chat template recibe los esquemas de las herramientas."""
        from langchain_core.utils.function_calling import convert_to_openai_tool

        return self.model_copy(update={"herramientas": [convert_to_openai_tool(t) for t in tools]})

    @classmethod
    def load(cls, base_dir: Path, adapter_dir: Path | None, merged_dir: Path | None,
             load_in_4bit: bool = True, max_new_tokens: int = 256) -> "LocalLlamaChat":
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        # Prioridad: modelo fusionado > base + adaptador > base sola
        use_merged = merged_dir is not None and (merged_dir / "config.json").exists()
        model_dir = merged_dir if use_merged else base_dir
        if not (model_dir / "config.json").exists():
            raise FileNotFoundError(
                f"No encuentro el modelo en {model_dir}. Ejecuta: python scripts/download_model.py")

        kwargs: dict[str, Any] = {}
        if torch.cuda.is_available():
            try:
                import bitsandbytes  # noqa: F401
            except ImportError:
                if load_in_4bit:
                    log.warning("bitsandbytes no instalado: se carga en bf16 (~7 GB de VRAM)")
                load_in_4bit = False
            if load_in_4bit:
                from transformers import BitsAndBytesConfig

                kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True, bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
            else:
                kwargs["dtype"] = torch.bfloat16
            kwargs["device_map"] = "auto"
        else:
            log.warning("Sin GPU: el modelo corre en CPU (lento, ~12 GB de RAM).")
            kwargs["dtype"] = torch.float32

        tok = AutoTokenizer.from_pretrained(model_dir)
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        model = AutoModelForCausalLM.from_pretrained(model_dir, **kwargs)

        adapter_used = None
        if not use_merged and adapter_dir is not None and (adapter_dir / "adapter_config.json").exists():
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, adapter_dir)
            adapter_used = str(adapter_dir)
            log.info("Adaptador QLoRA cargado: %s", adapter_dir)
        elif not use_merged:
            log.warning("Sin adaptador entrenado: se usa el modelo base. Entrena con scripts/train_qlora.py")
        model.eval()
        return cls(model=model, tokenizer=tok, model_path=str(model_dir),
                   adapter_path=adapter_used, max_new_tokens=max_new_tokens)

    @property
    def _llm_type(self) -> str:
        return "autoland-llama32-local"

    # ---------- generación ----------
    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None,
                  run_manager: Any = None, **kwargs: Any) -> ChatResult:
        import torch

        chat = to_chat(messages)
        extra = {"tools": self.herramientas} if self.herramientas else {}
        inputs = self.tokenizer.apply_chat_template(
            chat, add_generation_prompt=True, return_tensors="pt", return_dict=True, **extra).to(self.model.device)
        gen_kwargs = dict(max_new_tokens=kwargs.get("max_new_tokens", self.max_new_tokens),
                          pad_token_id=self.tokenizer.pad_token_id)
        if self.temperature > 0:
            gen_kwargs.update(do_sample=True, temperature=self.temperature, top_p=0.9)
        else:
            gen_kwargs.update(do_sample=False)
        with _LOCK, torch.no_grad():
            out = self.model.generate(**inputs, **gen_kwargs)
        text = self.tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        if stop:
            for s in stop:
                text = text.split(s)[0]
        llamadas = parse_tool_calls(text) if self.herramientas else []
        if llamadas:
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=llamadas))])
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    # ---------- puntuación de opciones (capa de decisión) ----------
    def score_options(self, system: str, user: str, options: list[str]) -> dict[str, float]:
        """P(opción | prompt) normalizada por longitud y softmax."""
        import torch

        chat = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt_ids = self.tokenizer.apply_chat_template(chat, add_generation_prompt=True, return_tensors="pt")
        if isinstance(prompt_ids, dict) or hasattr(prompt_ids, "input_ids"):
            prompt_ids = prompt_ids["input_ids"]
        scores = {}
        for opt in options:
            opt_ids = self.tokenizer(opt, add_special_tokens=False, return_tensors="pt").input_ids
            ids = torch.cat([prompt_ids, opt_ids], dim=1).to(self.model.device)
            with _LOCK, torch.no_grad():
                logits = self.model(ids).logits[0, :-1]
            logp = torch.log_softmax(logits.float(), dim=-1)
            target = ids[0, 1:]
            n = opt_ids.shape[1]
            lp = logp[-n:].gather(1, target[-n:].unsqueeze(1)).sum().item() / n
            scores[opt] = lp
        m = max(scores.values())
        exp = {k: math.exp(v - m) for k, v in scores.items()}
        z = sum(exp.values())
        return {k: v / z for k, v in exp.items()}
