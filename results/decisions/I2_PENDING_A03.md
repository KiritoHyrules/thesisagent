# Decisiones I2 propuestas para A03

Estas decisiones son implementaciones locales autorizadas por Farid, no acuerdos ratificados del equipo.

- Se conservan las cinco firmas existentes de DataEngine y las columnas CSV v1.
- Se añade un manifiesto de procedencia separado, sin modificar el contrato de retrieve.
- Motor: scikit-learn TF-IDF de unigramas/bigramas, coseno, exclusión de ceros, desempate por ID.
- Corpus: muestreo de conveniencia con categorías de consulta, no líneas oficiales. IDs derivados de DOI o URL con SHA-256 truncado; no se reasignan por orden de filas.
- Se entrega requirements-i2.txt y lock separado para que I1 reconcilie versiones, sin tocar sus dependencias ni módulos.
- Las nueve líneas FIIS se conservan como preliminares.
- Resúmenes sin permiso verificado se omiten; los antecedentes sin resumen tienen menor evidencia semántica.
- No hay etiquetas humanas de relevancia, holdout, evaluación multiagente ni afirmación de mejora.
- Los borradores académicos quedan condicionados a plantilla docente, aportes de I1/I3 y resultados V03.
