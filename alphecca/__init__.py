"""alphecca — der Agent, der ein fremdes Backend annimmt.

Kein Modell im Paket, keine GPU-Erkennung: der Nutzer bringt sein Backend mit (llama.cpp,
LM Studio, Ollama, vLLM, OpenRouter), alphecca prüft es und stellt sich darauf ein.
"""
import os as _os

# Umzug altair -> alphecca: alte Umgebungsvariablen (ALTAIR_*) gelten weiter, solange die neue
# Form (ALPHECCA_*) nicht gesetzt ist. So bleibt eine bestehende Installation beim Update heil.
for _name, _wert in list(_os.environ.items()):
    if _name.startswith("ALTAIR_"):
        _os.environ.setdefault("ALPHECCA_" + _name[len("ALTAIR_"):], _wert)

__version__ = "1.1.1"
