"""Log de trazas (formato LangSmith) de una conversación: árbol de runs con tiempos en ms y datos personales enmascarados."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import traza_langsmith  # noqa: E402


def test_traza_local_de_la_conversacion(tmp_path):
    r = traza_langsmith.ejecutar("multi", tmp_path, enviar=False)
    assert r["raices"] == 3 and r["por_tipo"].get("llm") and r["por_tipo"].get("tool")
    log = r["log"].read_text(encoding="utf-8")
    for paso in ("autoland_chat", "orquestador", "ag01_reservas", "r_disp", "esperar", "coordinador",
                 "ag02_expedientes", "c_decidir", "sintesis", "ChatPromptTemplate", "StrOutputParser", "politicas_buscar"):
        assert paso in log, paso
    assert "PAUSA" in log and " ms " in log                      # el interrupt HITL y los tiempos en ms
    assert "45781236" not in log and "[DNI]" in log              # datos personales enmascarados
    datos = json.loads(r["json"].read_text(encoding="utf-8"))
    assert len(datos["runs"]) == r["runs"] and "45781236" not in r["json"].read_text(encoding="utf-8")
    assert all(f["duracion_ms"] >= 0 for f in datos["runs"])
    assert datos["turnos"][1]["desenlace"] == "Reserva confirmada · Crédito aprobado"


def test_anonimizador_para_langsmith():
    an = traza_langsmith._anonimizador()
    assert an({"texto": "DNI 45781236, cel 987654321"}) == {"texto": "DNI [DNI], cel [CELULAR]"}
