# 06 · Distribución, ejecución y entrega técnica

> **Ejecución v1.6 (Flash + MCP):** La entrega no incluye el agente de desarrollo, sus instrucciones globales, historial OpenCode, configuraciones de proveedores ni este lector de especificaciones. Construir allowlists y artefactos desde una única fuente; verificar instalación y manifiesto en CF-06/08. Mantener notebook/bundle separados del producto. Excluir también índices CodeGraph, bases Engram, caches, credenciales, configuración MCP y cualquier exportación de memoria del ZIP técnico y Colab.

## 1. Estructura propuesta de salida

No crear esta estructura vacía y declararla entrega. Adaptar rutas al paquete existente de CF-01 y reportar rutas reales. Separar repo de ingeniería, distribución y soporte de sustentación académica:

```
thesisagent/                     # repo modular, rama de cierre posterior
  AGENTS.md                     # referencia breve a specs
  docs/cierre-final/            # estos documentos versionados
  src/ ... tests/ ... scripts/   # fuente de ingeniería y generador existente
  results/i2/...                # evidencia autorizada y trazable
  notebooks/ThesisAgent_Analitica_CRISP_MLQ.ipynb  # entregable real

<salida técnica>/ThesisAgentAI/
  main.py                       # única implementación runtime, comentada
  Iniciar_ThesisAgent.bat         # doble clic, no código de negocio
  ejecutar_consulta.ps1          # CLI opcional seguro existente o adaptado
  requirements.txt              # dependencias reales app
  README.md                     # manual completo
  config/                       # no claves
  data/                         # CSV, líneas y reglas autorizadas
  evidencias/                   # solo artefactos autorizados y mínimos
  MANIFEST.json                 # sha de archivos y referencias de versión

<soporte de sustentación académica separado>/
  ThesisAgent_Analitica_CRISP_MLQ.ipynb
  ThesisAgent_Colab.zip          # datos + código analítico exacto + evidence + deps
  GUIA_COLAB.md                   # pasos de ejecución y aceptación
```

El notebook y sus archivos de apoyo se mantienen como evidencia de reproducción académica de la PC4 fuera del runtime monolítico; se entrega para el profesor que califica el curso, no para un usuario docente de la aplicación. La estructura no implica entregar un segundo producto ni implementar una integración GUI–Colab. Aunque el notebook pueda usar el repo fijo, entregar también el bundle `ThesisAgent_Colab.zip` y una ruta de datos portable y reproducible; por decisión del coordinador entregar bundle offline para evitar dependencia de red/repositorio en el momento de clase. No publicar archivos no autorizados. Los documentos de dirección técnica son del repositorio; no meter el ZIP de especificaciones entero al paquete de alumno si no aporta valor.

## 2. Instalación única y lanzamiento

En Windows observado: `py -3.12` no encuentra runtime, `python` global 3.15.2; `uv venv --python 3.12.16 .venv` funciona. Verificar y reutilizar `.venv` sano; no destruirlo, no reinstalar globalmente. Ejemplo de instalación nueva (verificar pin y ruta desde paquete):

```powershell
uv venv --python 3.12.16 .venv
uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt
uv pip check --python .\.venv\Scripts\python.exe
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m tkinter
```

`uv venv` sin seed puede carecer de pip; usar uv pip o crear con seed documentado. Para sistemas con Python 3.12 registrado se admite `py -3.12 -m venv .venv` y pip vía intérprete. No afirmar que todas las máquinas tienen uv/Tk; documentar prerequisitos y diagnóstico. Si se puede ofrecer instalación por doble clic sin elevar permisos ni ocultar descargas, es opcional y debe ser explícita; no gastar tiempo en instalador complejo.

Launcher `.bat`: ruta relativa a `%~dp0`, comillas en rutas con espacios/acentos, `cd /d` o equivalente, detectar `.venv\Scripts\python.exe`, comprobar modo `--gui` real, mensajes de error y salida visible en fallo. No usar API key como argumento. No instalar paquetes ni disparar red automáticamente al abrir. GUI puede iniciarse sin key para editar idea o explorar antecedentes; llamada requiere sesión viva verificada, consentimiento, margen, clave + clic según 10. CLI usa el mismo guard. El comando de fallback CLI real se documenta después de inspeccionar opciones implementadas; no inventar flags. Mantener PowerShell seguro (`Read-Host -AsSecureString`) si se usa CLI, no almacenar clave en `.env` ni historial. La GUI evita solicitarla repetidamente dentro de la sesión. Evitar exponer secretos en logs de excepción.

## 3. Dependencias y versiones

Ratificado `requirements-common.lock.txt` como referencia de versiones, no el requirements de probe A01. La distribución previa reportó 8 pins directos y 61 resueltos, pero no incluye necesariamente pandas/matplotlib en runtime; verificar dependencia real y conservarlas donde se utilicen. El enunciado requiere pandas/NumPy/visualizaciones en proyecto; notebook debe usarlos de forma efectiva. Si requirements.txt de app no incluye dependencia necesaria para sus funciones, corregir. Crear requirements analítico complementario para Colab si necesario, sin instalar AutoGen/CAMEL/Tk si recorrido offline no los usa. Mantener versión del retriever y lock exacto o justificar compatibilidad. Probar instalación nueva y `pip check`/uv pip check, imports, ejecución. No presentar lock de 73 como instalado si solo hay 61. Registrar Python y distribuciones reales en cada evidencia. No migrar modelo o frameworks.

## 4. README final mínimo

- Qué hace y qué no hace el sistema; requisitos y alcance corpus.
- Inicio rápido tras instalación única: doble clic, clave propia, preflight Free Tier, consentimiento, consulta libre, contexto, aclaraciones, resultados, exportación y modo local sin LLM.
- CLI reproducible con request estructurado según opción implementada; ejemplos y explicación de estados, errores, UTF-8.
- Arquitectura: TaskSpecifier/grounding/diálogo/validación/reporte, seis roles funcionales, herramientas autorizadas y límites; no seis servicios LLM.
- Modelado: corpus, preparación, TF-IDF, coseno, Top-5, `EvidencePack`; evaluación: offline, DEV01/V03, incidentes y humano pendiente; CRISP-ML(Q) y riesgos.
- Colab: nombre ipynb, bundle y guía exacta, ejecutar todo CPU, cambiar consulta. La GUI es local; notebook no consume Gemini. Compatibilidad probada vs pendiente.
- Separación de snapshot `30a0c915...`, resultados `c20c443...` y versión de release. Indicar qué cambios son posteriores y cómo se verifica paridad.
- Resolución de errores (`py` no registrado, venv uv sin pip, Tk ausente, API timeout/429/TLS, TaskSpec ausente, permisos de escritura). Nunca recomendar desactivar TLS. No prometer cuota. Incluir tabla de acciones de 10 §4, límites locales, distinción de métricas y enlaces AI Studio.
- Ruta de informes y privacidad; código único y soporte notebook independiente; evidencia de tests nueva.

## 5. Empaquetado, manifest y control de entrega

Generar manifest con versión de release, commit/árbol de base, commit/hash de cambios posteriores, hash corpus, fuente V03, archivos relativos y SHA-256; evitar manifest que se hashea a sí mismo (registrar hash externo del ZIP si procede). Incluir solo archivos explícitamente permitidos. No empaquetar venv, caches, temporales, `.env`, secretos, logs privados, ledger de consumo, configuración de sesión, holdout ni checkpoints. Los resultados de demostración personal contienen consulta y posiblemente detalles privados; exportar solo versión autorizada y redactada o mantener fuera del ZIP. Separar evidencia real grabada de fixtures y dry-run.

No copiar/modificar PDF, LaTeX ni presentación. Alex los incorpora de forma independiente. No ocultar requisito de extensión oficial de paper, aunque Alex no lo trate como bloqueo técnico. No mover PR o ramas protegidas sin permiso. Si se incorpora V03 a paquete, conservar archivos públicos y procedencia exacta de #31; no presentar como ya fusionado. El informe de cierre debe indicar si la contribución técnica se integró o solo se copió con hash/atribución.

## 6. Acta de entrega y tareas humanas

Al llegar a G2/G3, dar al coordinador solo acciones indispensables: ubicación exacta de launcher + consulta pública de demo, abrir, confirmar proyecto Free Tier/margen, utilizar clave personalmente según O11; ubicación de ipynb, bundle y guía, pasos para subir y ejecutar en Colab; señalar los bloques de EDA, modelado, evaluación, interpretación y decisiones para sustentar el trabajo ante el profesor del curso. Incorporar matriz VIS01–18 y auditoría N13–N16 como evidencia del notebook. No pedir acceso a credenciales por chat. Guardar evidencia local con IDs, hashes y estado; Alex confirma ejecución en vivo y Colab. Si faltan datos para juicio humano V03, no inventar puntuaciones; no abrir holdout para resolverlo. Si la verificación en segunda máquina exigida históricamente no existe, registrar.

Al finalizar, reportar: (i) ruta exacta del `Iniciar_ThesisAgent.bat`, (ii) ruta exacta del `main.py` y paquete técnico, (iii) ipynb y bundle/guía, (iv) comandos de instalación inicial y CLI, (v) tabla PASS/FAIL/PENDIENTE por gate con evidencia, (vi) versión y pruebas reales, (vii) límites científicos, (viii) acciones humanas restantes. No afirmar entrega al profesor ni cierre total si no se confirmó.

## Integración documental de release (v1.2)

Incluir el manifiesto de integración de 09 como evidencia de ingeniería en el paquete técnico y el bundle Colab (misma versión de código/datos y resúmenes autorizados de pruebas R15–R18). No incluir mensajes completos al proveedor, secretos, consultas privadas ni checkpoints. Incorporar módulos puros necesarios para la reproducción académica solo como copia exacta trazable en el bundle separado, no como dependencia oculta de main.py. La guía Colab explica que no ejecuta la GUI ni requiere credenciales y que muestra un ejemplo de validación determinista y pruebas de transferencia del entorno de producto, además de EDA/modelado/evaluación. La guía del estudiante explica documentos recuperados vs citados y límites de cobertura. Si se añadió el uso de las líneas preliminares o el cableado de herramientas en release, declararlo como modificación posterior a V03; no atribuirlo al experimento ni recalcularlo. Verificar hashes y procedencia tras regenerar monolito y bundle.

## Operación y riesgo residual en entrega v1.3

README de estudiante: instalación única sin facturación, configurar Gemini con enlace Projects/API keys/Rate limits/Usage, confirmar proyecto gratuito, privacidad y margen, ingresar clave una vez por sesión, explorar localmente si no acepta o no hay cuota, distinguir consumo local (36/24 h, 18/run) de cuota real, cuándo esperar/revisar cuota vs no reintentar, cómo conservar informe y revocar clave expuesta. No mostrar comandos con claves ni pedir que comparta su configuración privada. Documentar flags reales de CLI para ambos modos. Si no hay Tk, mantener opción local de doble clic con límites; no declarar UX aceptada si falla GUI. Registro operativo bajo ruta estable de usuario, fuera de repo/ZIP, sin claves: comprobar exclusión GUI/CLI, permisos y persistencia con pruebas temporales. No empaquetar estado real del ledger ni cuenta; puede incluir ejemplo sintético etiquetado y contrato, no datos reales de usuario. Añadir 10 y matriz de riesgos/evidencias redactada a documentación de ingeniería, no una nueva aplicación.

El acta de cierre reporta O01–O14 y OP01–22 con estado y limitaciones, especialmente verificación real de cuenta/plan por Alex (no por el agente), riesgo de datos del Free Tier, fecha de retirada del modelo y candidato no probado, ausencia de garantía de proveedor, contingencia local y evidencia grabada etiquetada. Registrar costo real solo si hay evidencia autorizada, nunca inferirlo de tokens totales; no introducir facturación. Guía Colab aclara 0 solicitudes de inferencia, aunque instalación/runtimes pueden requerir red. Preparar demo única con G1 y reserva, no ping extra ni prueba de carga; G2 bloqueado si no hay propuesta real con validación. Si G3 no se ejecutó en Colab, marcar pendiente. No entregar como versión aceptada si fallan gates; mantener candidato reproducible y acciones específicas.

## Revisión de entrega v1.4

Separar tres identidades: snapshot experimental (inmutable), código de ingeniería release y monolito derivado. Registrar SHA/hash del generador y entradas, y hash del main.py generado; el monolito debe reproducirse desde la fuente seleccionada sin editar dos versiones a mano. Si generación no es byte-idéntica por metadata variable, aislar/documentar diferencia y comprobar contenido semántico y paridad. Ejecutar instalación limpia realmente desde paquete, no desde repo donde `src/` esté accidentalmente disponible. Fijar dependencias resueltas o lock probado; no afirmar reproducibilidad exacta de requirements solo con pins directos. Registrar divergencias del runtime Colab aparte. Usar manifest de archivos permitidos sin auto-hash; verificar tras extraer. ZIP limpio excluye claves, ledger, historial, caches, holdout y salidas privadas. Un SHA no es firma ni auditoría de malware. Exportar solo artefactos necesarios, no logs completos, no incluir nuevas fuentes académicas no autorizadas. No cambiar paper/presentación. Un único README orientado al estudiante más GUIA_COLAB para la sustentación de la PC4; no nuevo manual de administrador. Si G2 o G3 pendiente, identificar candidato sin afirmar entrega aceptada.
