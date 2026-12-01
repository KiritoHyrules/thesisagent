# Decisiones I2 y ratificación de A03

Farid ratificó los seis acuerdos de A03 el 1 de diciembre de 2026:
https://github.com/KiritoHyrules/thesisagent/issues/4#issuecomment-7312940237.
El cierre e integración de A03 y la hora de congelación corresponden a la coordinación del equipo.

## Revisión del 1 de diciembre de 2026

Ratificación personal de Farid publicada en #4, junto a las conformidades de I1 e I3.

1. Entorno: aceptar los pines candidatos de A03; I1 conserva la responsabilidad
   del lock común. I2 reconcilia sus dependencias y prueba el componente sin API.
2. Recuperación: conservar título y palabras clave disponibles cuando no hay
   resumen, fit único, top cinco positivos y desempate por ID. Misma consulta
   efectiva original en A/B; términos bilingües solo si se fijan antes del freeze.
   No equiparar coseno positivo con evidencia pertinente ni añadir umbral sin dev.
3. Payloads: conservar firmas, siete campos críticos de propuesta y restricciones
   declaradas; trazas inicial/final en vez de validation_history o CSV adicional.
4. Éxito: PASS, pertinencia e integridad final; rúbrica humana post-hoc. I2
   coevalúa independientemente, registra desacuerdos y no inventa relevancia.
5. Presupuesto: 18 llamadas/180 s, dos sesiones, límite compartido de 12 RPM y
   cinco segundos entre inicios. Contar intentos/reintentos y esperas; sin facturación.
6. Lote: ocho casos y cuatro repeticiones pareadas, sujetos a saldo y tiempo;
   contingencia de 5–6 pares fijada antes del holdout. I3 custodia fuera de Git.
   La cuota reportada por I1 es 500 RPD, 15 RPM y 250 000 TPM de entrada, no
   saldo disponible verificado por I2. La hora de congelación sigue pendiente.

Fuentes: comentarios 7303364893, 7303589498, 7303834606 y 7303929108 en
https://github.com/KiritoHyrules/thesisagent/issues/4.
La revisión del PR #20 está en `I2_REVISION_PR20.md`: se solicitan ajustes
documentales ya aceptados por I3 en A03 antes de una aprobación formal.

## Decisiones de la implementación inicial

- Se conservan las cinco firmas existentes de DataEngine y las columnas CSV v1.
- Se añade un manifiesto de procedencia separado, sin modificar el contrato de retrieve.
- Motor: scikit-learn TF-IDF de unigramas/bigramas, coseno, exclusión de ceros, desempate por ID.
- Corpus: muestreo de conveniencia con categorías de consulta, no líneas oficiales. IDs derivados de DOI o URL con SHA-256 truncado; no se reasignan por orden de filas.
- Se entrega requirements-i2.txt y lock separado para que I1 reconcilie versiones, sin tocar sus dependencias ni módulos.
- Las nueve líneas FIIS se conservan como preliminares.
- Resúmenes sin permiso verificado se omiten; los antecedentes sin resumen tienen menor evidencia semántica.
- No hay etiquetas humanas de relevancia, holdout, evaluación multiagente ni afirmación de mejora.
- Los borradores académicos quedan condicionados a plantilla docente, aportes de I1/I3 y resultados V03.
