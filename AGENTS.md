# Instrucciones del repositorio — ThesisAgent AI

Fusión de `docs/cierre-final/AGENTS_FRAGMENTO.md` (v1.6) con las reglas vigentes del repositorio. No reemplaza las reglas existentes: las complementa para la etapa de cierre.

- Ejecutar el cierre según `docs/cierre-final/12_EJECUCION_FLASH.md`. Leer RESUME de `08_REGISTRO_CIERRE.md`, `01_FLUJO_KANBAN.md` para estados/dependencias y `ejecucion/RUTA.md` para la microtarea. Cargar contratos y criterios selectivamente con `ejecucion/foco.py` o por rangos manuales. No auto-inyectar todos los documentos.
- WIP 1; una modificación pequeña y prueba verificable cada vez. Actualizar 08 al terminar microtarea/antes de compactar; no pedir permiso por cada paso seguro. Cualquier aprobación necesaria conserva su validez real, no la asumas.
- Preservar cambios del usuario, V03, corpus, A03, holdout privado y paper/presentación. No acceder a secretos/holdout ni ejecutar llamadas reales sin autorización. No reset/clean/stash/push forzado ni sobrescribir trabajos ajenos. S/0 adicional.
- DeepSeek/OpenCode es desarrollador, Gemini es runtime. No cambiar modelos, configurar credenciales, activar pagos, elevar permisos o modificar configuración global. No inventar resultados, APIs, rutas ni PASS. Notebook real y Colab sin LLM obligatorios; estudiante es único usuario de la app.
- Usar MCP según `docs/cierre-final/13_MCP_DESARROLLO.md`: CodeGraph para navegación transversal con índice de este repo verificado; Context7 para dudas de API y versión; Engram para memoria selectiva del proyecto confirmado. No repetir consultas automáticas, ni confiar en memoria frente a 01/08/código/tests. Si fallan, usar lectura local/docs versionadas/RESUME. No tocar configuración global, activar sync, indexar sin autorización ni incluir MCP en la release.
