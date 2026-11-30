# Demo local — E01 (pendiente de implementación)

Responsable I3; revisa I1. No es prueba de funcionamiento. Actualizar esta guía durante E01 con comandos reales y SHA.

1. Seguir README para instalar el entorno virtual y credenciales propias.
2. Ejecutar `python -m unittest discover -s tests -v` y `python -m pip check` usando el intérprete virtual.
3. Una vez M02 esté integrado, ejecutar `python main.py --query "Quiero investigar IA aplicada al tráfico"` (ejemplo, no evidencia). Registrar una consulta válida, una fuera del corpus y una que requiera corrección.
4. I2 proporciona comando EDA real y figuras; I3 proporciona comando de evaluación, que no se ejecuta por defecto. Abrir figuras y trazas locales con VS Code o visor normal.
5. Informar al estudiante que el resultado es preliminar y requiere revisión de asesor; no presentar supuestos como hechos.
6. Si falla la API, mostrar trazas reales previamente guardadas, identificadas como grabadas; nunca simular llamada en vivo.
7. Otro integrante clona el SHA candidato y repite una consulta; guarda evidencia en `results/qa/local_smoke.md`.
