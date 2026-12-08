# ThesisAgent AI · PC4 Grupo 4 · FIIS-UNI

**Estado:** V3 candidata a ratificación del coordinador; fundación, no sistema implementado. Equipo de tres: I1, I2, I3. Entrega martes 1/12/2026 (hora por confirmar). **Python local + VS Code + GitHub** para desarrollo, experimentación, ejecución y exposición. No se requiere notebook. No empezar hasta autorización del coordinador.

## Comienza aquí (orden obligatorio)

1. [Guía Git y GitHub](docs/GUIA_GIT.md): clonado, rama por tarjeta, commits, push, PR, revisión, conflictos y entrega.
2. [Plan operativo único](docs/PLAN_OPERATIVO.md): alcance, arquitectura, [contratos técnicos (§5)](docs/PLAN_OPERATIVO.md#5-contratos-técnicos-v1-acordar-antes-de-trabajo-paralelo) y 17 tarjetas con dependencias y criterios de cierre. Lee §§1–5, 8–9, 13–14 y tu tarjeta.
3. [Control de calidad](docs/CONTROL_CALIDAD.md): criterios CRISP-ML(Q), riesgos y evaluación. [Revisión científica](docs/REVISION_CIENTIFICA.md): fundamentos y límites. Consulta el enunciado original en el canal oficial del curso.
4. [GitHub Issues](https://github.com/KiritoHyrules/thesisagent/issues): consulta las tarjetas y su estado operativo. El [CSV](docs/ISSUES.csv) es solo un índice inicial. Tras la autorización del coordinador: I1 → A01, I2 → D01, I3 → A02. A03 ratifica contratos, fuentes, stack, hora interna y criterios.

## Entorno local (cada integrante)

Instalar Git, VS Code y Python 3.12 (candidato hasta A01). Clonar usando guía Git. Desde raíz en PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Linux/macOS: `python3.12 -m venv .venv` y `.venv/bin/python -m unittest discover -s tests -v`. Si Windows no tiene Python 3.12 registrado en `py` pero ya está instalado con `uv`, puede usarse `uv venv --python 3.12 --seed .venv`. En VS Code elegir el intérprete virtual. Los tests iniciales solo verifican la fundación. Para el candidato aislado de A01, desde su rama:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

El candidato de A01 **no** se mezcla con el lock de I2: A03 debe ratificar el entorno común. Consultar [la evidencia de A01](results/poc/I1.md) para reproducir la comprobación y ver qué falta. `.env.example` es una plantilla sin claves; `.env` está ignorado y no se carga automáticamente. Cada integrante usa su propia clave en variables de entorno de la sesión; nunca pegar claves en Git, issues o logs. No activar facturación sin autorización.

La prueba real de A01 se ejecuta con `python -m scripts.a01_gemini --confirm-free-tier` **solo** después de verificar en Google AI Studio que la clave pertenece a un proyecto Free Tier sin facturación. Las instrucciones para introducirla sin eco y retirarla al terminar están en la evidencia de A01.

## Qué modifica cada integrante

| I1 | I2 | I3 |
|---|---|---|
| `src/agents.py`, `src/pipeline.py`, `main.py`, config, requirements | `src/data_engine.py`, corpus, líneas, manifest, EDA | `src/validation.py`, `src/evaluation.py`, reglas, evaluación, QA y demo |

Cada persona escribe tests y evidencia de sus tarjetas. Cambios compartidos por acuerdo y PR. Ramas iniciales: `i1/a01-poc`, `i2/d01-sources`, `i3/a02-quality`; **rama nueva por tarjeta desde main actualizado**. No push directo a main. Ver guía Git para todos los comandos, publicación inicial y flujo de revisión. No ejecutar el código de otro integrante antes de instalar las mismas dependencias.

## Ejecución final prevista (NO disponible aún)

`python main.py --query "Quiero investigar IA aplicada al tráfico"` desde entorno virtual, tras M02. Los módulos contienen firmas sin implementar; los CSV son plantillas. No simular éxito. [Demo local](docs/DEMO_LOCAL.md) se completa en E01. `results/` almacena evidencias verificadas; `evaluation/` contiene casos dev y rúbrica, holdout reservado hasta freeze. Paper y presentación se guardan en `deliverables/`, los tres aportan desde sus tarjetas. El coordinador confirma formato de entrega docente si exige un único main.py; la modularidad facilita trabajo paralelo sin duplicar implementación. No se promete aprobación de tesis ni viabilidad de datos no confirmados.

## Uso del producto (cierre v1.6)

La aplicación abre en **modo local** sin red ni clave: recupera antecedentes reales del corpus y deja la generación deshabilitada. La ejecución viva exige una configuración explícita de sesión Free Tier y consume el cupo local compartido entre CLI y GUI.

```powershell
# Modo local (sin red, sin clave): evidencia y estado real
.\.venv\Scripts\python.exe main.py --query "Quiero investigar IA aplicada al tráfico" --months 4 --budget 0

# Ejecución viva autorizada (la clave va SOLO en la variable de entorno LLM_API_KEY)
.\.venv\Scripts\python.exe main.py --query "Tu consulta" --months 4 --budget 0 `
  --live --free-tier-confirmed --consent --margin 23 --rpm 15 --tpm 250000 --authorize 18
```

Cada ejecución crea `results/runs/<run_id>/` con `run.json`, `report.md` y la traza; el ledger local de intentos vive en `%LOCALAPPDATA%\ThesisAgentAI\` y nunca guarda la clave ni la consulta. Límites locales: 18 intentos por ejecución y 36 en ventana móvil de 24 h; el preflight exige margen verificado para 18 intentos. El notebook analítico para Google Colab se entrega por separado y no consume Gemini. El profesor del curso evalúa los artefactos; no es usuario ni rol de la aplicación.
