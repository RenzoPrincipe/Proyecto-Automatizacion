Ejecuta la canalización de entrenamiento de AutolandLLM y resume los resultados:

1. `python scripts/generate_data.py` (regenera datos simulados; si $ARGUMENTS pide más ejemplos, ajusta `configs/training.yaml`).
2. `python scripts/train_heads.py` y muestra exactitud, Brier y ECE.
3. Verifica GPU con `python -c "import torch;print(torch.cuda.is_available())"`. Si hay GPU: `python scripts/train_qlora.py`; si no, explica la alternativa (Colab/AWS) sin ejecutar.
4. `python scripts/eval_model.py` y compara contra `python scripts/eval_model.py --reglas`.
