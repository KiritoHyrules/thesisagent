"""Build an evidence-bound academic draft; never inserts experimental scores."""
from pathlib import Path
import json
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]

SECTIONS = [
('Introducción y problema', [
'La formulación de una propuesta de tesis exige relacionar un interés de investigación con antecedentes, una pregunta verificable, un método y recursos disponibles. ThesisAgent AI organiza ese trabajo mediante recuperación documental y roles de asistencia. Su salida es preliminar y requiere revisión de un asesor humano.',
'El objetivo del proyecto es producir alternativas y una propuesta estructurada sustentada en documentos identificables, con metodología, requisitos de datos, evaluación y planificación compatibles con las restricciones declaradas. La aplicación se limita a inteligencia artificial, analítica de datos e ingeniería de software; no garantiza originalidad, aprobación institucional ni acceso a datasets externos.',
'Este borrador reúne el corpus y EDA de I2, la arquitectura revisada de I1 y el protocolo de validación y evaluación de I3. Los archivos de aportes I1.md e I3.md en main todavía son marcadores pendientes; las secciones correspondientes se reconstruyen del código y los PR revisados, sin atribuirles redacción personal. Alex debe confirmar la descripción tras la integración definitiva.',
]),
('Marco teórico y metodología', [
'CRISP-ML(Q) [1] orienta la adaptación del proceso mediante objetivos, riesgos y aseguramiento de calidad. En este proyecto se aplica a disponibilidad y preparación de datos, trazabilidad, pruebas y revisión de resultados. La adaptación no implica entrenar un LLM ni certifica la calidad científica de sus respuestas.',
'AutoGen [2] fundamenta la programación de conversaciones y herramientas; CAMEL [3] aporta especificación de tareas y cooperación mediante roles. Los resultados de esos trabajos no se presentan como prueba de mejora de nuestro sistema. La eficacia de ThesisAgent AI debe contrastarse mediante su propio experimento.',
'El procedimiento comprende verificación de fuentes, corpus normalizado, recuperación TF-IDF, análisis exploratorio, integración de roles, validación determinista y semántica, estabilización, comparación pareada con baseline y revisión humana. Se distinguen datos de desarrollo y un holdout custodiado externamente. Los prompts y parámetros se congelan antes del experimento final.',
]),
('Materiales y métodos de datos', [
'La recolección acotada del 30 de noviembre de 2026 produjo 125 registros de OpenAlex y ALICIA UNI-Tesis. Se excluyeron seis por alcance y se conservaron 119: 105 artículos en inglés y 14 tesis en español. La muestra es de conveniencia y no representa exhaustivamente la producción de los campos estudiados.',
'OpenAlex se consultó con machine learning, data analytics y software engineering, hasta 35 artículos por consulta, con fechas 2020–2026 y exclusión de retractados. ALICIA se consultó con aprendizaje automatico, mineria de datos e ingenieria de software, filtrando UNI-Tesis, sin la misma restricción temporal. Se preservaron nueve líneas FIIS identificadas como preliminares.',
'Se normalizaron DOI, URL, año y tipos; los IDs derivan de DOI o URL mediante hash estable. Se registraron procedencia, fecha y exclusiones; no se completaron campos por inferencia. Se comprobaron duplicados por DOI, URL y título/año. Los 46 resúmenes conservados tienen licencia explícita admitida según el procedimiento documentado; se omitieron los resúmenes de tesis por falta de permiso acreditado de redistribución.',
'DataEngine ajusta TF-IDF únicamente al corpus, concatenando título, resumen y palabras clave disponibles. Las consultas se transforman sin reajuste. La similitud coseno ordena hasta k resultados positivos y los empates se resuelven por ID. retrieve, get_document, corpus_stats y topic_stats ofrecen el contrato compartido. Una puntuación positiva no garantiza pertinencia científica.',
]),
('Arquitectura y validación implementadas', [
'La versión revisada del PR #28, e9dbfac, implementa especificación de tarea, grounding, coordinación, análisis, validación e informe, además del proxy de herramientas. Los roles combinan agentes conversacionales y funciones locales deterministas; no se describen como seis llamadas independientes a un LLM. El proxy recupera evidencia mediante funciones autorizadas del motor.',
'El flujo aplica grounding preventivo, recupera antecedentes y ejecuta la díada coordinador–analista. Se extrae la propuesta realmente emitida por el analista. Si no existe una propuesta elaborada, selected queda en null y el sistema cierra explícitamente de forma parcial o fallida, sin rellenar cronogramas o métricas mediante plantillas.',
'V01 comprueba campos, referencias, evidencia, restricciones y coherencia estructural. Una auditoría semántica independiente añade hallazgos sin eliminar controles críticos deterministas. Un hallazgo crítico puede activar grounding correctivo y una sesión acotada que recibe tarea, evidencia, borrador y hallazgos previos. Se revalida la propuesta y el informe consume el resultado corregido.',
'El presupuesto común limita la ejecución a 18 llamadas y 180 segundos, como máximo dos sesiones, tres pares iniciales y un par correctivo. Se registran trazas con identificadores, etapas, estado y consumo; los errores no deben convertirse en aprobación falsa. La prueba offline revisada usa frameworks reales y transporte HTTP simulado. La aceptación con Gemini en DEV01 sigue pendiente de la evidencia de Alex.',
]),
('Evaluación y resultados disponibles', [
'Los resultados descriptivos del corpus son 42 registros en IA, 37 en analítica y 40 en ingeniería de software. Son categorías de consulta, no etiquetas expertas mutuamente validadas. Hay 73 resúmenes ausentes (61,34 %), 16 DOI ausentes (13,45 %) y ocho instituciones ausentes (6,72 %). El rango temporal es 2009–2026. Las cuatro figuras EDA se reproducen desde el snapshot.',
'La evidencia complementaria DEV del PR #29 contiene tres consultas y 15 posiciones revisadas. Los juicios finales asistidos de I2 producen P@5 de 0,20, 0,80 y 0,80 (media 0,60). César registró una revisión independiente limitada a título y palabras clave con media 0,2667 y cinco desacuerdos. Esas cifras usan distinto acceso a evidencia; no prueban superioridad de un evaluador ni constituyen consenso. El acuerdo 10/10 comunicado por I3 se refiere solo al subconjunto con evidencia local suficiente, no a los 15 juicios.',
'La suite de PR #28 e9dbfac fue reproducida con 119/119 pruebas correctas. Para PR #30 83e53d3 se reprodujeron 11/11 pruebas del runner y 35/35 de evaluación. Son resultados técnicos offline, sin llamadas reales al proveedor ni ejecución del holdout. No equivalen a tasa de éxito de propuestas.',
'V03 comparará baseline y multiagente sobre las mismas consultas, corpus, modelo y configuración ratificada, incluyendo fallos y repeticiones preseleccionadas. La rúbrica humana puntúa de 0 a 2 coherencia pregunta–objetivo, método–datos, método–evaluación y factibilidad del cronograma. Se registrarán relevancia y soporte bibliográfico por separado, con denominadores y N/A explícitos.',
'RESULTADOS V03 PENDIENTES. Insertar únicamente después de recibir freeze.json, SHA de versión, metadatos del lote real, calificaciones individuales y consenso cuando exista, scores.csv y figuras. No se incluyen cifras sintéticas de dry-run. La independencia de dos evaluadores debe declararse según quién tuvo acceso al código, casos y asignación de brazos.',
]),
('Discusión y conclusiones provisionales', [
'El componente de datos aporta trazabilidad y recuperación reproducible sin consumir una API de LLM. La asimetría lingüística, los resúmenes ausentes y la búsqueda léxica limitan cobertura y soporte metodológico. Las nueve líneas preliminares requieren ratificación institucional y no se presentan como reglamento oficial.',
'La validación determinista reduce errores verificables de estructura y referencias; la auditoría semántica puede señalar incoherencias que requieren revisión. Las pruebas simuladas verifican el recorrido del software, pero no establecen utilidad académica en ejecución real. La comparación final debe conservar fallos y analizar categorías para evitar que un promedio oculte restricciones.',
'Se dispone de un corpus de 119 registros, un motor TF-IDF y un flujo integrado revisado offline. La conclusión sobre calidad relativa frente al baseline queda pendiente de V03. Antes de entregar deben incorporarse resultados reales, confirmar la descripción técnica con Alex y revisar formato y extensión contra el enunciado y plantilla oficiales. Este archivo es un borrador consolidado, no una entrega LACCEI final.',
])]

def main():
    doc=Document()
    for border in list(doc.styles.element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
    sec=doc.sections[0]
    sec.top_margin=sec.bottom_margin=Inches(.7)
    sec.left_margin=sec.right_margin=Inches(.8)
    for name in ('Normal','Title','Subtitle','Heading 1','Heading 2'):
        doc.styles[name].font.name='Calibri'
        doc.styles[name].font.color.rgb=RGBColor(0,0,0)
    doc.styles['Normal'].font.size=Pt(11)
    doc.styles['Normal'].paragraph_format.space_after=Pt(8)
    doc.styles['Normal'].paragraph_format.line_spacing=1.08
    sec.header.paragraphs[0].text='ThesisAgent AI · Borrador consolidado · 1 diciembre 2026'
    sec.footer.paragraphs[0].text='Resultados V03 y formato docente pendientes · '
    field=OxmlElement('w:fldSimple'); field.set(qn('w:instr'),'PAGE'); sec.footer.paragraphs[0]._p.append(field)
    doc.add_paragraph('Asistencia para propuestas de tesis con evidencia documental y validación', 'Title')
    doc.add_paragraph('Alex · Farid · César | PC4 Analítica de Datos | FIIS UNI')
    doc.add_paragraph('BORRADOR CONSOLIDADO. Implementación revisada offline y resultados descriptivos comprobados. La prueba real DEV01, el experimento V03 y la conformidad con la plantilla docente están pendientes.')
    doc.add_heading('Resumen provisional',1)
    doc.add_paragraph('ThesisAgent AI combina recuperación documental local con un flujo de especificación, análisis y validación de propuestas de tesis. Se preparó un corpus trazable de 119 documentos de OpenAlex y ALICIA y un motor TF-IDF con similitud coseno. La integración revisada incorpora auditoría semántica y una corrección acotada, preservando la autoridad de controles deterministas. Se verificó técnicamente mediante pruebas offline. La evaluación comparativa real y sus conclusiones se incorporarán tras la congelación y ejecución del experimento.')
    for i,(title,paragraphs) in enumerate(SECTIONS):
        if i in (1,2,3,4,5): doc.add_page_break()
        doc.add_heading(title,1)
        for p in paragraphs: doc.add_paragraph(p)
        if i==4:
            doc.add_picture(str(ROOT/'results/figures/i2/topics.png'),width=Inches(6.3))
            doc.add_paragraph('Figura 1. Documentos por categoría de consulta. Fuente: snapshot OpenAlex y ALICIA, n=119. Muestra de conveniencia.')
    doc.add_heading('Referencias y evidencia de trabajo',1)
    refs=[
    '[1] S. Studer et al., Towards CRISP-ML(Q): A Machine Learning Process Model with Quality Assurance Methodology, arXiv:2003.05155v2, 2021.',
    '[2] Q. Wu et al., AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation, arXiv:2308.08155v2, 2023.',
    '[3] G. Li et al., CAMEL: Communicative Agents for Mind Exploration of Large Language Model Society, arXiv:2303.17760v2, 2023.',
    'Corpus y procedencia: data/source_manifest.json; data/document_provenance.json; results/i2/corpus_stats.json.',
    'Integración revisada: PR #28 e9dbfac; ejecutor experimental: PR #30 83e53d3; rúbrica: evaluation/rubric.csv.',
    'Juicios DEV: PR #29, revisión de César #pullrequestreview-6139082852. Sin consenso final en los cinco desacuerdos.',
    'Conformidad D02 y D03: issues #5/#6, comentarios 7321252053 y 7321288232.'
    ]
    for p in refs: doc.add_paragraph(p)
    target=ROOT/'deliverables/paper/ThesisAgent_consolidado_borrador.docx'
    doc.save(target)
    print(target)

if __name__=='__main__': main()
