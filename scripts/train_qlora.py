"""Ajuste fino QLoRA de Llama 3.2 3B Instruct con los datos simulados de Autoland (PEFT + TRL).

- Modelo base en 4 bits (NF4, bitsandbytes) + adaptadores LoRA en todas las proyecciones.
- Dataset conversacional prompt/completion: la pérdida se calcula solo sobre la respuesta del asistente.
- Guarda el adaptador en models/adapters/autoland-qlora (el backend hf lo carga automáticamente).

Requisitos: GPU NVIDIA (8 GB+ VRAM), pip install -r requirements-train.txt
Uso:  python scripts/train_qlora.py [--epochs 2] [--max-steps 50 para una prueba rápida]
      [--output-dir RUTA] [--save-steps N]   (si RUTA ya tiene checkpoint-*, retoma desde el último)
"""
from __future__ import annotations

import argparse
import inspect
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.config import settings  # noqa: E402


def kwargs_validos(cls, **kw):
    """Compatibilidad entre versiones de TRL (p. ej. max_length vs max_seq_length)."""
    params = inspect.signature(cls.__init__).parameters
    return {k: v for k, v in kw.items() if k in params}


def usar_bf16(capacidad: tuple[int, int]) -> bool:
    """bf16 solo con soporte nativo (capacidad ≥ 8.0). `torch.cuda.is_bf16_supported()` cuenta el bf16 EMULADO y
    devuelve True en una T4: entrenar así es varias veces más lento que fp16, que la T4 sí ejecuta en tensor cores."""
    return capacidad >= (8, 0)


def entrenables_a_fp32(model) -> int:
    """Pasa a fp32 los parámetros entrenables (LoRA) que hayan quedado en bf16/fp16. Devuelve cuántos cambió.

    Con fp16 el GradScaler exige gradientes fp32 (`_amp_foreach_non_finite_check_and_unscale_cuda not implemented for
    'BFloat16'`): las versiones nuevas de TRL/PEFT crean los adaptadores en el dtype del modelo (bf16 en Llama 3.2).
    Los pesos maestros de LoRA en fp32 son la práctica estándar de QLoRA; el cómputo sigue en fp16 por autocast."""
    import torch

    n = 0
    for param in model.parameters():
        if param.requires_grad and param.dtype != torch.float32:
            param.data = param.data.float()
            n += 1
    return n


def ultimo_checkpoint(directorio: Path) -> str | None:
    """Ruta del checkpoint-N más reciente en `directorio` (para retomar tras una desconexión de Colab), o None."""
    cks = [p for p in Path(directorio).glob("checkpoint-*") if p.is_dir() and p.name.split("-")[-1].isdigit()]
    return str(max(cks, key=lambda p: int(p.name.split("-")[-1]))) if cks else None


def compat_gpu_antigua(capacidad: tuple[int, int]) -> bool:
    """GPU con capacidad < 8.0 (T4 de Colab, V100): desactiva el `addmm(..., out_dtype=float32)` de TRL ≥ 1.x.

    Los núcleos de pérdida por bloques de TRL multiplican en bf16/fp16 con salida fp32, operación que CUDA solo admite
    desde la capacidad 8.0 (`RuntimeError: gemm input type ... compute capability 8.0 or higher`). TRL ya trae el camino
    alternativo (convierte a fp32 antes de multiplicar); aquí se fuerza para esas GPU. Devuelve True si aplicó el ajuste.
    """
    if capacidad >= (8, 0):
        return False
    import importlib

    for nombre in ("trl.kernels.chunked_logprob", "trl.kernels.chunked_divergence"):
        try:
            modulo = importlib.import_module(nombre)
        except ImportError:
            continue
        if hasattr(modulo, "_MM_OUT_DTYPE"):
            modulo._MM_OUT_DTYPE = False
    return True


def construir_trainer(model, tok, cfg: dict, epochs: float, max_steps: int, bf16: bool, fp16: bool, optim: str,
                      output_dir: Path, save_steps: int):
    from datasets import load_dataset
    from peft import LoraConfig
    from trl import SFTConfig, SFTTrainer

    lora = LoraConfig(r=cfg["lora"]["r"], lora_alpha=cfg["lora"]["alpha"], lora_dropout=cfg["lora"]["dropout"],
                      target_modules=cfg["lora"]["target_modules"], bias="none", task_type="CAUSAL_LM")
    ds = load_dataset("json", data_files={"train": str(ROOT / cfg["data"]["train_file"]),
                                          "eval": str(ROOT / cfg["data"]["eval_file"])})
    ds = ds.remove_columns(["tarea"])
    t = cfg["train"]
    args = SFTConfig(**kwargs_validos(
        SFTConfig,
        output_dir=str(output_dir), num_train_epochs=epochs, max_steps=max_steps,
        per_device_train_batch_size=t["batch_size"], per_device_eval_batch_size=t["batch_size"],
        gradient_accumulation_steps=t["grad_accum"], learning_rate=t["lr"], lr_scheduler_type="cosine",
        warmup_ratio=t["warmup_ratio"], logging_steps=t["logging_steps"],
        eval_strategy="steps", eval_steps=t["eval_steps"], save_steps=save_steps, save_total_limit=2,
        bf16=bf16, fp16=fp16, optim=optim, gradient_checkpointing=t["gradient_checkpointing"],
        max_length=t["max_seq_len"], max_seq_length=t["max_seq_len"], completion_only_loss=True,
        report_to="none", seed=42))
    return SFTTrainer(model=model, args=args, train_dataset=ds["train"], eval_dataset=ds["eval"], peft_config=lora,
                      **kwargs_validos(SFTTrainer, processing_class=tok, tokenizer=tok))


def main() -> None:
    import torch
    from peft import prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    cfg = yaml.safe_load(open(ROOT / "configs" / "training.yaml", encoding="utf-8"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=float, default=cfg["train"]["epochs"])
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--output-dir", type=Path, default=ROOT / cfg["train"]["output_dir"],
                    help="carpeta del adaptador y de los checkpoints (p. ej. en Google Drive)")
    ap.add_argument("--save-steps", type=int, default=cfg["train"]["save_steps"])
    a = ap.parse_args()

    base = settings.base_model_dir
    if not (base / "config.json").exists():
        raise SystemExit("No hay modelo base. Ejecuta primero: python scripts/download_model.py")
    if not torch.cuda.is_available():
        raise SystemExit("QLoRA necesita una GPU NVIDIA con CUDA. Revisa la instalación de torch (ver README).")

    tok = AutoTokenizer.from_pretrained(base)
    tok.pad_token = tok.pad_token or "<|finetune_right_pad_id|>"
    tok.padding_side = "right"

    if compat_gpu_antigua(torch.cuda.get_device_capability(0)):
        print("GPU con capacidad < 8.0: se usa la multiplicación fp32 de TRL (compatibilidad T4/V100).")
    bf16 = usar_bf16(torch.cuda.get_device_capability(0))
    print(f"Precisión de entrenamiento: {'bf16' if bf16 else 'fp16'}")
    dtype = torch.bfloat16 if bf16 else torch.float16
    model = AutoModelForCausalLM.from_pretrained(
        base, device_map="auto", dtype=dtype,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                               bnb_4bit_compute_dtype=dtype, bnb_4bit_use_double_quant=True))
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=cfg["train"]["gradient_checkpointing"])

    salida = a.output_dir if a.output_dir.is_absolute() else ROOT / a.output_dir
    trainer = construir_trainer(model, tok, cfg, a.epochs, a.max_steps, bf16=bf16, fp16=not bf16,
                                optim="paged_adamw_8bit", output_dir=salida, save_steps=a.save_steps)
    if not bf16 and (n := entrenables_a_fp32(trainer.model)):
        print(f"{n} tensores entrenables pasados a fp32 (requisito de fp16 con GradScaler).")
    trainer.model.print_trainable_parameters()
    previo = ultimo_checkpoint(salida)
    if previo:
        print(f"Retomando desde {previo}")
    trainer.train(resume_from_checkpoint=previo)
    trainer.save_model(str(salida))
    tok.save_pretrained(str(salida))
    print(f"Adaptador QLoRA guardado en {salida}")
    print("Siguiente: python scripts/eval_model.py  ·  luego uvicorn autoland.api.main:app")


if __name__ == "__main__":
    main()
