# Revisión local de A02 por I2

Fecha: 2026-12-01. PR #20, commit revisado `f61434af74a6ab38c0b431984d05ea08f1e71288`.
Revisión publicada como REQUEST_CHANGES:
https://github.com/KiritoHyrules/thesisagent/pull/20#pullrequestreview-6132336255.
No constituye aprobación ni modifica los archivos de I3.

## Resultado

La especificación cubre rúbrica, cuatro casos dev, métricas con denominadores,
pruebas inyectadas y custodia externa. No contiene implementación de V01/V02.
Recomiendo solicitar alineación documental con A03 antes de aprobar: César
aceptó los cambios en el issue #4, pero el commit revisado todavía conserva
las propuestas anteriores. No se consultó ningún holdout.

## Cambios concretos solicitados

1. `results/poc/I3.md` §§1, 2.1, 4.1, 5.1 y GR008; `evaluation/cases_dev.csv`, DEV01:
   pasar de seis a siete campos bloqueantes incluyendo `data_requirements`.
   Actualmente una propuesta sin requisitos de datos podría pasar los seis controles.
2. `results/poc/I3.md` §§2.1, 2.2 y DEV02: retirar mínimos arbitrarios de 15/10
   caracteres y de dos preguntas como condiciones del runner. Evaluar campos
   sustantivos y los vacíos esenciales; distinguir criterios de un fixture de
   condiciones generales de ejecución.
3. `results/poc/I3.md` §§5.1, 5.3, 6 y caso INJ05a: retirar el umbral
   `min_relevance_score` sin calibración y cualquier equivalencia entre coseno
   positivo y cobertura útil. Mantener el comportamiento de DataEngine y evaluar
   pertinencia por separado, usando solo dev para calibración.
4. `evaluation/cases_dev.csv`, DEV01, y tabla §4.1: separar SUCCESS técnico de
   la rúbrica humana post-hoc. El resultado debe depender de evidencia pertinente,
   no exigir éxito incondicional para un tema con cobertura no demostrada.
5. `results/poc/I3.md` §§3.1 y 6: reemplazar la propuesta de `validation_history`
   por eventos `validation.initial` y `validation.final`; no añadir el CSV auxiliar
   de entrada que A03 descartó. Propagar restricciones estructuradas declaradas.
6. INJ05b: aplicar la misma regla que abre §4.3: PARTIAL si conserva avance útil;
   FAILED si no existe salida útil recuperable. El texto actual exige FAILED siempre.

## Acuerdos que sí son compatibles con I2

- Las cinco columnas de casos y ocho de scores permanecen intactas.
- Precision@5 mantiene denominador cinco y posiciones ausentes igual a cero.
- Calificaciones independientes I2/I3 y posterior consenso, sin inventar resultados.
- IDs autorizados del EvidencePack, faltantes explícitos y límites de resúmenes.
- Mismo corpus, consulta efectiva y validador para ambos brazos.
- Custodia externa del holdout; compartir solo confirmación, conteos, fecha y hash.

## Fuentes de la revisión

- https://github.com/KiritoHyrules/thesisagent/pull/20
- https://github.com/KiritoHyrules/thesisagent/issues/4#issuecomment-7303364893
- https://github.com/KiritoHyrules/thesisagent/issues/4#issuecomment-7303834606
- https://github.com/KiritoHyrules/thesisagent/issues/4#issuecomment-7303929108
