"""Build the I2 academic draft with the bundled authoring Python runtime."""
import json
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]


def main():
    stats = json.loads((ROOT/'results/i2/corpus_stats.json').read_text(encoding='utf-8'))
    manifest = json.loads((ROOT/'data/source_manifest.json').read_text(encoding='utf-8'))
    n = stats['document_count']
    doc = Document()
    for border in list(doc.styles.element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = Inches(.7)
    section.left_margin = section.right_margin = Inches(.8)
    for name in ('Normal', 'Title', 'Subtitle', 'Heading 1', 'Heading 2'):
        style = doc.styles[name]
        style.font.name = 'Calibri'
        style.font.color.rgb = RGBColor(0, 0, 0)
    doc.styles['Normal'].font.size = Pt(11)
    doc.styles['Normal'].paragraph_format.space_after = Pt(7)
    doc.styles['Normal'].paragraph_format.line_spacing = 1.08
    doc.styles['Title'].font.size = Pt(23)
    doc.styles['Heading 1'].font.size = Pt(16)
    section.header.paragraphs[0].text = 'ThesisAgent AI   /   PC4 Grupo 4   /   Borrador de contribución I2'
    footer = section.footer.paragraphs[0]
    footer.text = '30 de noviembre de 2026   ·   Pendiente de integración y revisión docente   ·   '
    field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)
    contribution = []
    def heading(text):
        doc.add_heading(text, 1); contribution.append('\n## '+text+'\n')
    def paragraph(text):
        doc.add_paragraph(text); contribution.append(text+'\n')
    def page():
        doc.add_page_break()
    def picture(name, caption):
        doc.add_picture(str(ROOT/'results/figures/i2'/name), width=Inches(6.6))
        p = doc.add_paragraph(caption)
        p.paragraph_format.space_after = Pt(9)
        for run in p.runs: run.font.size = Pt(9)
    doc.add_paragraph('Corpus científico y recuperación textual para ThesisAgent AI', 'Title')
    paragraph('Farid · Integrante I2 · Analítica de Datos · FIIS UNI')
    paragraph('BORRADOR ACADÉMICO. Este documento desarrolla la contribución de datos y analítica. '
              'No es el paper final LACCEI ni demuestra el funcionamiento multiagente. Faltan la plantilla y el enunciado '
              'originales, la arquitectura implementada de I1 y los resultados experimentales de I3. No se declara cumplimiento de 9–10 páginas.')
    heading('Resumen')
    paragraph(f'Se implementó un componente local de recuperación documental para apoyar la preparación de propuestas de tesis. '
              f'Una recolección acotada de OpenAlex y ALICIA produjo {manifest["raw_count"]} registros. '
              f'Tras excluir {manifest["scope_excluded_count"]} registros por alcance, se conservó un corpus de {n} documentos: '
              '105 artículos y 14 tesis de la Universidad Nacional de Ingeniería. Se registraron fuentes, fechas, '
              'reglas de inclusión y huella SHA-256. El motor emplea TF-IDF y similitud coseno sobre campos disponibles '
              'y ofrece una interfaz reutilizable por los agentes y el baseline. El análisis exploratorio describe '
              'cobertura y faltantes. La calidad de relevancia y la comparación multiagente permanecen pendientes de evaluación humana.')
    heading('Introducción')
    paragraph('El proyecto plantea transformar intereses de investigación en alternativas de tema, metodología y planificación. '
              'Para que una propuesta pueda contrastarse, sus antecedentes deben remitir a registros identificables. '
              'Esta contribución prepara esa base documental y una búsqueda reproducible. No verifica por sí sola la originalidad '
              'de un tema, la disponibilidad de datos experimentales ni su aprobación por un asesor.')
    paragraph('El objetivo de I2 es construir un corpus trazable, describir sus características y facilitar recuperación '
              'léxica desde Python. El alcance temático comprende IA, analítica de datos e ingeniería de software, '
              'incluidas aplicaciones en otras disciplinas. Estas categorías operativas no sustituyen las líneas institucionales.')
    heading('Fundamento metodológico')
    paragraph('CRISP-ML(Q) propone vincular objetivos, disponibilidad y calidad de datos, riesgos y controles durante el ciclo '
              'de desarrollo [1, secciones 3.1–3.2]. Aquí se adapta mediante muestreo documentado, validación del esquema, '
              'registro de exclusiones y reproducibilidad. AutoGen aporta agentes conversables y programación de conversaciones '
              '[2, secciones 2.1–2.2]; CAMEL describe especificación de tareas y cooperación mediante roles '
              '[3, secciones 3.1–3.2]. Estos últimos fundamentan el diseño previsto de I1, sin probar eficacia en tesis.')

    page(); heading('Materiales y métodos')
    paragraph('La recolección se realizó el 30 de noviembre de 2026. Para artículos se consultó OpenAlex con machine learning, '
              'data analytics y software engineering, seleccionando los primeros 35 resultados por relevancia de cada consulta, '
              'tipo article y fechas entre 2020-01-01 y 2026-11-30. Se descartaron registros marcados como retractados. '
              'Es un muestreo de conveniencia y no una revisión sistemática.')
    paragraph('Para tesis se consultó ALICIA con aprendizaje automatico, mineria de datos e ingenieria de software, '
              'filtrando UNI-Tesis y visitando hasta ocho fichas por consulta. No se aplicó el filtro temporal de los artículos. '
              'La portada del repositorio UNI respondió como aplicación JavaScript; se utilizó su espejo bibliográfico en ALICIA. '
              'Se transcribieron nueve líneas de Sistemas de FIIS preservando la condición preliminary [4].')
    paragraph('Cada fila conserva título, autores, año, tipo, institución, idioma, resumen disponible, palabras clave, categoría '
              'de consulta, DOI, URL de registro, fuente y fecha. Los identificadores derivan de DOI o URL mediante hash estable. '
              'Se comprobaron duplicados por DOI normalizado, URL, destino primario y título normalizado/año. '
              'No hubo coincidencias duplicadas en los registros admitidos. Los campos desconocidos permanecen vacíos.')
    paragraph('Un filtro conservador exige señales temáticas en títulos o palabras clave de tesis. Excluyó cinco registros '
              'de minería de minerales y una simulación Monte Carlo sin señal explícita de IA. La regla queda disponible '
              'para revisión y puede producir falsos negativos. No equivale a una calificación humana de relevancia por consulta.')
    heading('Licencias y trazabilidad')
    paragraph('Los metadatos de OpenAlex se ofrecen bajo CC0 [5]. Para copiar resúmenes se exigió además una ubicación '
              'del trabajo con licencia cc-by, cc0 o public-domain informada por la fuente. Los resúmenes de tesis se omitieron '
              'porque acceso abierto no acredita por sí mismo permiso de redistribución. No se descargaron textos completos. '
              'Las URLs del editor y handles se conservan como procedencia, pero no se verificó cada destino externo.')
    heading('Recuperación textual')
    paragraph('Se concatenan título, resumen y palabras clave disponibles. El vectorizador normaliza minúsculas y acentos, '
              'conserva unigramas/bigramas y usa frecuencia de término sublineal, IDF suavizado y norma L2. '
              'Se ajusta una vez al corpus; las consultas solo se transforman. Se ordenan similitudes coseno positivas '
              'y los empates exactos se resuelven por ID. El score expresa similitud, no probabilidad. '
              'No se emplean traducción automática, embeddings, stemming ni eliminación de palabras funcionales.')

    page(); heading('Resultados descriptivos del corpus')
    paragraph(f'El corpus incluye {n} documentos. Hay 42 en la categoría de consulta IA, 37 en analítica de datos y 40 '
              'en ingeniería de software. Las etiquetas describen cómo se recolectaron, no una clasificación experta. '
              'Los 105 artículos están en inglés y las 14 tesis en español. La concentración depende de la selección '
              'y del orden de relevancia del proveedor; no representa la producción científica de cada campo.')
    picture('topics.png', 'Figura 1. Distribución por categoría de consulta. Fuente: cálculo propio desde el snapshot, n=119.')
    paragraph('Los años abarcan 2009–2026. El registro de 2009 y el de 2017 son tesis admitidas sin restricción temporal. '
              'El grupo más numeroso corresponde a 2020 (33 registros), seguido de 2022 (25) y 2021 (24). '
              'Estos conteos no permiten inferir crecimiento o decrecimiento de la investigación.')
    heading('Ejecución técnica')
    paragraph('El motor y el EDA se ejecutaron con Python 3.12.10 en un entorno virtual aislado. Se probaron '
              'ranking, empates, consultas vacías y fuera del vocabulario, argumentos inválidos, errores de corpus '
              'y conservación del vocabulario. Las pruebas de integración contrastan hashes, muestras, procedencia '
              'y totales. Los comandos y la evidencia de ejecución se entregan con el repositorio.')

    page(); heading('Calidad y límites de la evidencia')
    picture('missing.png', 'Figura 2. Campos vacíos del snapshot, n=119. Los resúmenes incluyen omisiones deliberadas por licencia.')
    paragraph('No hay faltantes en IDs, títulos, autores, años, tipos, idiomas, URLs, fuentes ni fechas de recuperación. '
              'Hay 73 resúmenes ausentes (61,34%), 16 DOI ausentes (13,45%) y 8 instituciones ausentes (6,72%). '
              'Los registros sin resumen se recuperan con título y palabras clave; su utilidad para respaldar '
              'afirmaciones metodológicas exige revisar la fuente original.')
    paragraph('La búsqueda es léxica y sensible al idioma. Una consulta en español puede omitir artículos pertinentes en inglés. '
              'Tampoco reconoce automáticamente sinónimos ni garantiza la adecuación del método de una tesis. '
              'Las palabras clave de ALICIA pueden incluir URIs de clasificación; su presencia se conserva como limitación '
              'de esta versión. La curación inicial requiere revisión independiente del equipo.')
    heading('Evaluación pendiente')
    paragraph('Se generaron tres consultas de desarrollo y dos controles de lógica, con resultados rastreables al snapshot. '
              'Se entrega una plantilla de relevancia vacía para I2 e I3. Precision@5 debe calcularse como documentos '
              'relevantes entre los primeros cinco divididos por cinco, incluyendo posiciones vacías como cero. '
              'No se reporta un valor sin juicios humanos. No se accedió al holdout ni se ejecutó el baseline o el sistema multiagente.')

    page(); heading('Discusión e integración pendiente')
    paragraph('El aporte comprobado es un motor documental local con datos rastreables y salidas reproducibles. '
              'CRISP-ML(Q) ayuda a hacer explícitos riesgos de cobertura, permisos y reproducibilidad; no certifica '
              'la calidad científica de las propuestas. La misma función de recuperación debe utilizarse en ambas '
              'configuraciones del experimento para evitar atribuir al número de agentes una diferencia del corpus.')
    paragraph('I1 debe integrar las herramientas, ratificar dependencias y documentar la arquitectura realmente ejecutada. '
              'I3 debe aportar rúbrica, comparación, latencia, recursos y fallos. La sección experimental global queda '
              'pendiente de esos entregables. El presente documento no afirma superioridad multiagente, significancia '
              'estadística ni aprobación institucional.')
    heading('Conclusiones de I2')
    paragraph('Se construyó un corpus de 119 documentos con procedencia y nueve líneas institucionales preliminares. '
              'La recuperación TF-IDF permite integrar búsquedas y estadísticas sin depender de una llamada LLM. '
              'Los faltantes de resumen y la asimetría lingüística restringen la evidencia disponible. '
              'El siguiente cierre técnico es la revisión de pertinencia con I3 y la integración reproducible con I1. '
              'El paper final requiere plantilla docente, resultados experimentales y revisión de los tres integrantes.')
    heading('Referencias de trabajo')
    refs = [
        '[1] S. Studer et al., “Towards CRISP-ML(Q): A Machine Learning Process Model with Quality Assurance Methodology,” arXiv:2003.05155v2, 2021. https://arxiv.org/abs/2003.05155v2',
        '[2] Q. Wu et al., “AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation,” arXiv:2308.08155v2, 2023. https://arxiv.org/abs/2308.08155v2',
        '[3] G. Li et al., “CAMEL: Communicative Agents for Mind Exploration of Large Language Model Society,” arXiv:2303.17760v2, 2023. https://arxiv.org/abs/2303.17760v2',
        '[4] FIIS UNI, “Líneas de Investigación,” consulta: 30 nov. 2026. https://www.fiis.uni.edu.pe/lineas-de-investigacion',
        '[5] OpenAlex, “Licenses,” consulta: 30 nov. 2026. https://help.openalex.org/data/licenses/',
        '[6] scikit-learn, “Pairwise metrics, affinities and kernels.” https://scikit-learn.org/stable/modules/metrics.html',
    ]
    for reference in refs:
        p = doc.add_paragraph(reference)
        for run in p.runs: run.font.size = Pt(9)
    contribution.extend(['\n## Referencias\n', *refs])
    path = ROOT/'deliverables/paper/I2_borrador.docx'
    doc.save(path)
    (ROOT/'deliverables/paper/aportes/I2.md').write_text(
        '# Aporte I2 de Farid\n\nBorrador local, pendiente de revisión e integración.\n'+ '\n'.join(contribution)+'\n', encoding='utf-8')
    print(path)


if __name__ == '__main__':
    main()
