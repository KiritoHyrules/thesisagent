"""Build an evidence-bound academic draft; never inserts experimental scores."""
from pathlib import Path
import json
from copy import deepcopy
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]

SECTIONS = [
('Introducción y problema', [
'La formulación de una propuesta de tesis exige relacionar un interés de investigación con antecedentes, una pregunta verificable, un método y recursos disponibles. ThesisAgent AI organiza ese trabajo mediante recuperación documental y roles de asistencia. Su salida es preliminar y requiere revisión de un asesor humano.',
'El objetivo del proyecto es producir alternativas y una propuesta estructurada sustentada en documentos identificables, con metodología, requisitos de datos, evaluación y planificación compatibles con las restricciones declaradas. La aplicación se limita a inteligencia artificial, analítica de datos e ingeniería de software; no garantiza originalidad, aprobación institucional ni acceso a datasets externos.',
'El estudio reúne el corpus y EDA de I2, la arquitectura de I1 y el protocolo de validación y evaluación de I3. Alex confirmó en la revisión formal del PR #31 que la descripción coincide sustancialmente con la implementación. Se distingue la revisión del software de la aceptación de sus propuestas. Las observaciones de desarrollo se utilizan para identificar fallos y no para afirmar eficacia confirmatoria.',
]),
('Marco teórico y metodología', [
'CRISP-ML(Q) [1] orienta la adaptación del proceso mediante objetivos, riesgos y aseguramiento de calidad. En este proyecto se aplica a disponibilidad y preparación de datos, trazabilidad, pruebas y revisión de resultados. La adaptación no implica entrenar un LLM ni certifica la calidad científica de sus respuestas.',
'AutoGen [2] fundamenta la programación de conversaciones y herramientas; CAMEL [3] aporta especificación de tareas y cooperación mediante roles. Los resultados de esos trabajos no se presentan como prueba de mejora de nuestro sistema. La eficacia de ThesisAgent AI debe contrastarse mediante su propio experimento.',
'El procedimiento comprende verificación de fuentes, corpus normalizado, recuperación TF-IDF, análisis exploratorio, integración de roles, validación determinista y semántica, estabilización, comparación pareada con baseline y revisión humana. Se distinguen datos de desarrollo y un holdout custodiado inicialmente por César y transferido a Farid. Los prompts y parámetros se congelan antes del experimento final.',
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
'El presupuesto común limita la ejecución a 18 llamadas y 180 segundos, como máximo dos sesiones, tres pares iniciales y un par correctivo. Se registran trazas con identificadores, etapas, estado y consumo. Se realizaron dos ejecuciones reales DEV01 con Gemini, reportadas por Alex, sobre e9dbfac y e5f2461. Ambas terminaron PARTIAL/REVISE; la ejecución está realizada y la aceptación integral continúa pendiente.',
]),
('Evaluación y resultados disponibles', [
'Los resultados descriptivos del corpus son 42 registros en IA, 37 en analítica y 40 en ingeniería de software. Son categorías de consulta, no etiquetas expertas mutuamente validadas. Hay 73 resúmenes ausentes (61,34 %), 16 DOI ausentes (13,45 %) y ocho instituciones ausentes (6,72 %). El rango temporal es 2009–2026. Las cuatro figuras EDA se reproducen desde el snapshot.',
'La evidencia complementaria DEV del PR #29 contiene tres consultas y 15 posiciones revisadas. Los juicios finales asistidos de I2 producen P@5 de 0,20, 0,80 y 0,80 (media 0,60). César registró una revisión independiente limitada a título y palabras clave con media 0,2667 y cinco desacuerdos. Esas cifras usan distinto acceso a evidencia; no prueban superioridad de un evaluador ni constituyen consenso. El acuerdo 10/10 comunicado por I3 se refiere solo al subconjunto con evidencia local suficiente, no a los 15 juicios.',
'La suite de PR #28 e9dbfac fue reproducida con 119/119 pruebas correctas. Para PR #30 83e53d3 se reprodujeron 11/11 pruebas del runner y 35/35 de evaluación. Son resultados técnicos offline, sin llamadas reales al proveedor ni ejecución del holdout. No equivalen a tasa de éxito de propuestas.',
'El holdout original está recibido bajo custodia de Farid y su tamaño y SHA-256 fueron verificados localmente. V03 sigue sin ejecutarse y requiere integración, freeze y alcance acordado antes de lanzar el lote. Una comparación A/B con los cuatro casos DEV públicos sería exclusivamente exploratoria, en una sección separada, sin sustituir el holdout ni justificar inferencia confirmatoria.',
'Los resultados confirmatorios solo se incorporarán con freeze.json, SHA de versión, metadatos del lote real, calificaciones individuales y consenso cuando exista. No se incluyen cifras sintéticas de dry-run. La independencia de evaluadores debe declararse según su acceso al código, casos y asignación de brazos; la participación de Alex como operador no equivale a una revisión ciega.',
]),
('Discusión y conclusiones provisionales', [
'El componente de datos aporta trazabilidad y recuperación reproducible sin consumir una API de LLM. La asimetría lingüística, los resúmenes ausentes y la búsqueda léxica limitan cobertura y soporte metodológico. Las nueve líneas preliminares requieren ratificación institucional y no se presentan como reglamento oficial.',
'La validación determinista reduce errores verificables de estructura y referencias; la auditoría semántica puede señalar incoherencias que requieren revisión. Las pruebas simuladas verifican el recorrido del software, pero no establecen utilidad académica en ejecución real. La comparación final debe conservar fallos y analizar categorías para evitar que un promedio oculte restricciones.',
'Se dispone de un corpus de 119 registros, un motor TF-IDF y un flujo integrado revisado offline. La conclusión sobre calidad relativa frente al baseline queda pendiente de V03. Antes de entregar deben incorporarse resultados reales, confirmar la descripción técnica con Alex y revisar formato y extensión contra el enunciado y plantilla oficiales. Este archivo es un borrador consolidado, no una entrega LACCEI final.',
])]

def main():
    import argparse
    import csv
    import hashlib
    parser=argparse.ArgumentParser()
    parser.add_argument('--template', type=Path, default=ROOT/'.local/laccei2026/Template_LACCEI-2026-Antes_revision-SPANISH-Fase01.docx')
    args=parser.parse_args()
    template_hash=hashlib.sha256(args.template.read_bytes()).hexdigest()
    doc=Document(args.template)
    body=doc._element.body
    for node in list(body):
        if node.tag != qn('w:sectPr'): body.remove(node)
    # Preserve the reference package/styles; replace its instructional content.
    for style in doc.styles:
        if style.type==1:
            style.font.color.rgb=RGBColor(0,0,0)
    normal=doc.styles['Normal']
    normal.font.name='Times New Roman'; normal.font.size=Pt(10)
    normal.paragraph_format.space_after=Pt(6)
    normal.paragraph_format.line_spacing=1
    normal.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.first_line_indent=Inches(.25)
    for name in ('Heading 1','Heading 2','Reference entry'):
        num=doc.styles[name].element.find(qn('w:pPr'))
        if num is not None:
            numbering=num.find(qn('w:numPr'))
            if numbering is not None: num.remove(numbering)
        doc.styles[name].paragraph_format.first_line_indent=Inches(0)
    sec=doc.sections[0]
    cols=sec._sectPr.find(qn('w:cols'))
    cols.set(qn('w:num'),'1')
    for p in sec.footer.paragraphs: p.clear()
    footer=sec.footer.paragraphs[0]
    footer.text='PC4 · UNI FIIS · 1 diciembre 2026 · Borrador con evidencia DEV · '
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
    for r in footer.runs:r.font.name='Times New Roman';r.font.size=Pt(8)
    authors='Alexander Adolfo Canales Lujan · Cesar Cuno Jhullanca · Farid Anthony Roman Calderon'
    emails='alexander.canales.l@uni.pe · cesar.cuno.j@uni.pe · farid.roman.c@uni.pe'
    title='Asistencia para propuestas de tesis con evidencia documental y validación'
    def p(text,style=None): return doc.add_paragraph(text,style)
    def h(text): return doc.add_heading(text,1)
    def paragraphs(values):
        for value in values:p(value)
    def figure(name,caption):
        doc.add_picture(str(ROOT/'results/figures/i2'/name),width=Inches(3.45))
        x=p(caption,'Figure Caption');x.paragraph_format.keep_with_next=False
    def table(headers,rows):
        t=doc.add_table(rows=1,cols=len(headers));t.autofit=False
        for column in t.columns:column.width=Inches(3.45/len(headers))
        table_width=t._tbl.tblPr.find(qn('w:tblW'))
        table_width.set(qn('w:type'),'dxa');table_width.set(qn('w:w'),str(round(3.45*1440)))
        for c,v in zip(t.rows[0].cells,headers):c.text=str(v)
        for row in rows:
            for c,v in zip(t.add_row().cells,row):c.text=str(v)
        header_repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(header_repeat)
        for ri,row in enumerate(t.rows):
            row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for cell in row.cells:
                cell.width=Inches(3.45/len(headers))
                tcPr=cell._tc.get_or_add_tcPr()
                borders=OxmlElement('w:tcBorders')
                for edge in ('top','left','bottom','right'):
                    e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
                tcPr.append(borders)
                if ri==0:
                    shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'EAF0F5');tcPr.append(shade)
                for para in cell.paragraphs:
                    para.paragraph_format.first_line_indent=Inches(0);para.paragraph_format.space_after=Pt(4)
                    for r in para.runs:r.font.name='Times New Roman';r.font.size=Pt(8);r.bold=ri==0
        p('')
    def page(title):h(title)
    p('Thesis proposal assistance with documentary evidence and validation','Título')
    p(authors,'Authors');p('Universidad Nacional de Ingeniería, FIIS, Lima, Perú','IEEE Author Affiliation');p(emails,'IEEE Author Affiliation')
    p('Abstract—ThesisAgent AI combines a local documentary corpus with task specification, collaborative dialogue and proposal validation. A convenience sample of 119 records was assembled from OpenAlex and ALICIA, with provenance, exclusions and a stable corpus hash. Retrieval uses TF-IDF and cosine similarity. The reviewed pipeline preserves deterministic critical findings and uses structured semantic audits, with a bounded corrective session. Offline integration tests passed. Three real development runs on DEV01 were reported by the operator and all ended PARTIAL/REVISE; the latest run completed both semantic audits and retained a legitimate data-availability restriction. These observations demonstrate development behavior, not comparative effectiveness. The original holdout has been received and its size and SHA-256 verified locally. Confirmatory V03 remains unexecuted and requires a frozen integrated version and an agreed execution scope.','Abstract and Keywords')
    p('Keywords—multiagent systems; thesis assistance; TF-IDF; data quality; validation.','Abstract and Keywords')
    p('Working manuscript for PC4. The supplied reference is LACCEI 2026; the assignment names LACCEI 2025. The year discrepancy requires confirmation. Development evidence is kept separate from confirmatory results.')
    doc.add_page_break()
    p(title,'Título');p(authors,'Authors');p('Universidad Nacional de Ingeniería, FIIS, Lima, Perú','IEEE Author Affiliation');p(emails,'IEEE Author Affiliation')
    section=doc.add_section(WD_SECTION.CONTINUOUS)
    section._sectPr.find(qn('w:cols')).set(qn('w:num'),'2')
    p('Resumen—Se presenta un prototipo de asistencia para propuestas de tesis con 119 documentos trazables, recuperación TF-IDF y validación determinista y semántica. La integración revisada se comprobó mediante pruebas offline. Alex reportó tres corridas reales del caso DEV01: todas terminaron PARTIAL/REVISE. En la última funcionaron ambas auditorías y se conservó un rechazo legítimo por disponibilidad de datos no confirmada. Se distingue la aceptación técnica del flujo de la aprobación de una propuesta. No se reporta comparación A/B ni V03 confirmatorio ejecutado en la evidencia disponible.','Abstract and Keywords')
    p('Palabras clave—sistemas multiagente; tesis; TF-IDF; calidad de datos; validación.','Abstract and Keywords')
    h('I Introducción')
    paragraphs(SECTIONS[0][1])
    p('La pregunta de desarrollo es si el flujo puede organizar evidencia y restricciones sin convertir un cierre conversacional en una propuesta aprobada. La pregunta comparativa es si el sistema multiagente mejora la coherencia y fundamentación frente a un baseline con recursos equiparados. La primera se examina mediante trazas y controles; la segunda exige el protocolo experimental y todavía no tiene respuesta confirmatoria.')
    p('El aporte se divide en datos y recuperación, integración conversacional y evaluación. Esa división permite revisar separadamente hechos bibliográficos, ejecución del software y calidad académica. Un identificador válido no acredita que una fuente respalde una afirmación; del mismo modo, una llamada HTTP correcta no acredita que la respuesta cumpla el esquema ni que la tesis sea viable.')
    page('II Estado del arte y enfoque metodológico')
    paragraphs(SECTIONS[1][1])
    p('La elección de roles se apoya en las abstracciones de conversación y especificación descritas en [2] y [3]. En nuestra adaptación, el coordinador propone instrucciones y el analista responde con soluciones acotadas. El cierre local termina la sesión; la autoridad para aceptar los campos verificables se mantiene en controles posteriores. Esta separación evita interpretar el token de terminación como un certificado de calidad.')
    p('La recuperación de información complementa el conocimiento del modelo con registros de un snapshot local. Se utiliza TF-IDF por su ejecución reproducible, costo local y posibilidad de inspeccionar coincidencias léxicas. No se presume comprensión semántica del campo ni se confunde similitud con evidencia de pertinencia. Las limitaciones lingüísticas y de metadatos se trasladan a la discusión del sistema completo.')
    p('La adaptación de CRISP-ML(Q) organiza decisiones y riesgos según su evidencia disponible. La Tabla I explicita esa correspondencia sin afirmar entrenamiento o despliegue productivo de un modelo propio.')
    p('Tabla I. Adaptación metodológica al prototipo.','Table Caption')
    table(['Actividad','Aplicación y evidencia'],[
        ('Objetivos y datos','Alcance de tesis, restricciones y fuentes viables D01.'),
        ('Preparación','Normalización, exclusiones, licencias y procedencia D02.'),
        ('Modelado','TF-IDF y programación de roles; LLM externo, sin entrenamiento propio.'),
        ('Evaluación','Pruebas técnicas, juicios DEV y protocolo V03 separado.'),
        ('Uso local','CLI y demo; verificación cruzada E01 pendiente de evidencia final.'),
        ('Seguimiento','Trazas, hashes, presupuesto y registro de fallos; sin servicio productivo.')])
    p('Los artículos metodológicos no evalúan este corpus, esta rúbrica ni la tarea universitaria específica. Por ello se citan como fundamento de diseño y no como resultados transferibles al proyecto. La contribución empírica se limita a lo observado y registrado en nuestras fuentes y ejecuciones.')
    page('III Metodología de fuentes y preparación')
    paragraphs(SECTIONS[2][1][:3])
    p('La Tabla II conserva la asimetría entre las fuentes: la ventana 2020–2026 corresponde a artículos y no se aplica a las tesis. Los documentos se obtuvieron por orden de relevancia del proveedor; no se enumeró una población ni se calculó una muestra probabilística. La fecha de corte, las consultas y las restricciones quedan en el manifiesto.')
    p('Tabla II. Recolección y resultado del snapshot.','Table Caption')
    table(['Fuente','Crudos','Admitidos','Restricción'],[('OpenAlex',105,105,'Tres consultas; 35 artículos por consulta.'),('ALICIA UNI',20,14,'Tres consultas; tesis sin ventana temporal común.'),('Total',125,119,'Seis exclusiones de alcance; cero duplicados admitidos.')])
    p('Las exclusiones se registran para poder revisar los falsos negativos. Cinco registros correspondían a minería de minerales y otro a simulación Monte Carlo sin señal temática suficiente para el filtro aplicado. Ese filtro conservador no reemplaza el juicio experto ni garantiza que todo documento admitido sea pertinente a cualquier consulta posterior.')
    p('Se conservaron URLs y referencias bibliográficas como procedencia, sin descargar textos completos. Los vacíos permanecen explícitos. El resumen ausente no significa que el trabajo carezca de resumen en su fuente: puede deberse a cobertura del proveedor o a omisión deliberada por licencia. Esta distinción importa para interpretar las métricas de faltantes.')
    p('La versión del corpus es su SHA-256 ecd1d0f4c12c205ec40e0b09b60df7719f251b5659fe2aaa3f7f426ec28744ba. Los 119 IDs se corresponden con la procedencia por documento. Un cambio de bytes exige otra versión; la consulta del motor no debe modificar esa identidad.')
    figure('types.png','Fig. 1. Tipos documentales, n=119. Fuente: snapshot OpenAlex y ALICIA, muestra de conveniencia.')
    page('IV Recuperación y contratos de datos')
    p(SECTIONS[2][1][3])
    p('La configuración concatena los campos disponibles, normaliza minúsculas y acentos y conserva unigramas y bigramas. Emplea frecuencia de término sublineal, IDF suavizado y normalización L2. La consulta se transforma con el vocabulario ya fijado; una consulta vacía o sin vocabulario compartido no produce documentos con puntaje artificial.')
    p('Si x es el vector de una consulta y y el de un documento, su similitud es s(x,y) = (x·y)/(||x|| ||y||). La norma se aplica a los vectores del espacio TF-IDF. El orden decreciente y el desempate por identificador hacen reproducible el ranking para las mismas entradas. Se excluyen puntajes cero y no se devuelven coincidencias inventadas para completar k.')
    p('Tabla III. Interfaz compartida de recuperación.','Table Caption')
    table(['Operación','Uso verificable'],[('DataEngine(ruta)','Carga y valida el snapshot; ajusta el vectorizador al corpus.'),('retrieve(query,k)','Hasta k coincidencias positivas con ID, metadatos y score.'),('get_document(id)','Consulta un registro por ID según el comportamiento explícito del motor.'),('corpus_stats()','Conteos y distribuciones del corpus cargado.'),('topic_stats(query)','Coincidencias y denominador sobre el corpus; no frecuencia poblacional.')])
    p('I1 consume la recuperación para construir la evidencia de la conversación; I3 utiliza el mismo snapshot para el baseline y los controles. Las estadísticas describen el universo cargado, no el conocimiento científico total. El informe final debe conservar los IDs autorizados y no introducir fuentes nuevas durante su renderizado.')
    p('El identificador y la URL apoyan trazabilidad, mientras título, resumen y palabras clave apoyan la búsqueda. Año, idioma, tipo y fuente permiten describir cobertura. DOI e institución son campos incompletos; no se rellenan por suposición. Las líneas FIIS se conservan aparte del corpus documental y mantienen su etiqueta preliminar.')
    p('Las pruebas del componente contemplan IDs únicos, trazabilidad, faltantes, empates, consultas vacías y fuera de vocabulario, valores inválidos de k, documentos inexistentes, corpus/vocabulario vacíos y conservación del vectorizador. La reproducción técnica no evalúa por sí misma si las primeras cinco coincidencias son antecedentes adecuados para una propuesta.')
    p('La búsqueda léxica no traduce español a inglés, no representa sinónimos de forma contextual y no aplica embeddings. Un tema expresado con vocabulario diferente puede perder documentos pertinentes. Esa limitación se conserva en el análisis y no se corrige ajustando el motor al holdout.')
    page('V Arquitectura y validación')
    paragraphs(SECTIONS[3][1][:3])
    p('En 7cb042d la auditoría semántica solicita directamente al proveedor un JSON Schema estricto a través del presupuesto compartido. La configuración de la díada sigue usando los componentes conversacionales revisados. Se evita atribuir a CAMEL la llamada directa de auditoría; los roles funcionales no equivalen a seis instancias de LLM idénticas.')
    p('Tabla IV. Contribución de los roles.','Table Caption')
    table(['Rol','Contribución'],[('Especificación','Convierte la consulta en tarea y restricciones.'),('Coordinación','Dirige instrucciones y cierre local.'),('Análisis','Formula la propuesta desde evidencia recuperada.'),('Grounding','Aplica reglas y hallazgos preventivos/correctivos.'),('Validación','Combina controles deterministas y auditoría semántica.'),('Informe','Renderiza la propuesta resultante sin añadir fuentes.'),('Proxy','Despacha herramientas autorizadas de evidencia.')])
    p('La salida estructurada de auditoría requiere findings y, por hallazgo, code, field, severity, message y action. La severidad se restringe a CRITICAL, WARNING o INFO. La validación local mantiene el rechazo de contenido vacío, JSON inválido y esquema incompleto. Un error del proveedor o del esquema no se convierte en una lista vacía de hallazgos.')
    p('El presupuesto permite 18 llamadas, 180 segundos, dos sesiones, tres pares iniciales y un par correctivo, con cadencia compartida. La corrección recibe borrador y hallazgos previos en una sesión separada. Los diagnósticos distinguen fallos de proveedor, formato y presupuesto sin publicar el texto privado de respuestas rechazadas.')
    p('Los estados finales separan progreso y aceptación. SUCCESS exige las validaciones requeridas; PARTIAL conserva evidencia útil y limitaciones cuando no se puede aceptar la propuesta; FAILED expresa un fallo sin resultado suficiente. Un cierre legítimamente parcial constituye comportamiento técnico correcto cuando la restricción detectada está sustentada.')
    page('VI Resultados descriptivos y relevancia DEV')
    paragraphs(SECTIONS[4][1][:2])
    figure('topics.png','Fig. 2. Categorías de consulta, n=119. Las etiquetas corresponden a recolección, no clasificación experta.')
    figure('missing.png','Fig. 3. Faltantes del snapshot, n=119. Incluye resúmenes omitidos por permisos.')
    p('Los 105 artículos están en inglés y las 14 tesis en español. Esa relación refleja las fuentes y filtros utilizados. En los años del snapshot predominan 2020, 2022 y 2021; no se infiere evolución de producción científica a partir de esa distribución. Las comparaciones de cobertura deben mantener los denominadores y la condición de muestra de conveniencia.')
    p('La discrepancia de relevancia DEV depende del material consultado. I2 resolvió cinco dudas con fuentes adicionales; I3 calificó primero con título y palabras clave. La revisión de I3 aprobó la trazabilidad de la evidencia complementaria, sin convertir los cinco desacuerdos en consenso. Las etiquetas iniciales y aclaraciones de intención se conservan.')
    page('VII Ejecuciones reales de desarrollo')
    records=json.loads((ROOT/'results/i2/dev01_real_reported.json').read_text(encoding='utf-8'))
    p('La Tabla V resume tres corridas reales de DEV01 con Gemini reportadas por Alex. Corresponden al mismo caso público sobre versiones distintas. No constituyen comparación baseline/multiagente ni repeticiones de una versión congelada. I2 incorporó los reportes del operador y no repitió llamadas al proveedor ni recibió aquí las trazas originales para una auditoría independiente de cada métrica.')
    p('Tabla V. Corridas DEV01 reportadas por I1.','Table Caption')
    table(['Medida','e9dbfac','e5f2461','7cb042d'],[
        ('Estado','PARTIAL','PARTIAL','PARTIAL'),('Validación','REVISE','REVISE','REVISE'),
        ('Tiempo (s)','44,797','47,656','44,516'),('Llamadas','9','9','9'),('Tokens reportados','30 983','30 983','30 928'),
        ('Errores API','0','0','0'),('Sesiones','2','2','No reportado')])
    p('En e9dbfac se registró SEMANTIC_AUDIT_UNAVAILABLE. La actualización e5f2461 añadió diagnóstico que permitió distinguir invalid_schema en la auditoría final. La versión 7cb042d solicita salida estructurada; Alex confirmó que ambas auditorías funcionaron. El resultado PARTIAL/REVISE persistió porque no está confirmada la disponibilidad de los datos individuales necesarios para la tesis. Alex aceptó técnicamente ese comportamiento y descartó cambios adicionales.')
    p('La aceptación técnica del flujo no equivale a aprobar la propuesta académica. Tampoco la ausencia de errores API acredita calidad o conformidad del contenido. Las dos primeras corridas mostraron una incidencia de auditoría; la última conservó una restricción legítima con auditorías válidas. No se calcula una mejora porcentual de latencia ni se atribuye causalidad a tres versiones evaluadas sobre un único caso.')
    p('La suite de e9dbfac pasó 119/119 pruebas offline. I2 reprodujo la combinación de e5f2461 con main 85be799 y los tests del runner: 132/132, en 40,891 s. La combinación con 7cb042d también pasó 132/132 en 35,150 s. Esos tiempos pertenecen a la suite local, no al tiempo de inferencia. Los transportes simulados prueban contratos y recorridos sin consumir Gemini.')
    p('Los registros reportados se conservan en results/i2/dev01_real_reported.json y remiten a la revisión formal del PR31 y las actualizaciones de I1. Los valores no comunicados permanecen como no reportados; por ejemplo, no se infieren sesiones ni reintentos de la tercera corrida a partir del número de llamadas.')
    page('VIII Evaluación humana y condiciones de V03')
    p('V03 confirmatorio se ejecutará únicamente tras integrar la versión aprobada, congelar casos/configuración y verificar el SHA-256 del holdout original. Farid recibió el archivo original en hod/cases_holdout.csv: se verificaron 8 075 bytes y coincidencia exacta del SHA-256 proporcionado por César. La comprobación no abrió las consultas ni ejecutó el experimento; la recepción verificada no constituye un resultado de V03.')
    p('El holdout documentado contiene ocho casos: tres normales, dos ambiguos, dos restringidos y uno fuera de alcance. Su hash esperado es 1b98f3fc4b2e7994fe4c9a963abf7b7d30f8a8efe8fd91846d3aa496e23762ec. Las consultas y sus salidas se mantienen fuera de GitHub. El freeze debe corresponder al mismo código, corpus, modelo y configuración utilizados por ambos brazos.')
    p('La comparación pareada incluye fallos y repeticiones preseleccionadas, sin repetir selectivamente resultados favorables. El runner vincula lote y checkpoints a modo, casos incluyendo consulta, configuración efectiva y freeze. Las incompatibilidades se rechazan antes de reutilizar resultados. Las calificaciones individuales y los IDs neutrales se conservan al reanudar.')
    p('Tabla VI. Rúbrica humana resumida; cada criterio se puntúa 0–2 según evaluation/rubric.csv.','Table Caption')
    table(['Criterio','Puntuación máxima exige'],[('Pregunta y objetivo','Relación específica y verificable con la consulta.'),('Método y datos','Método pertinente y acceso realista a datos.'),('Método y evaluación','Métricas y comparación alineadas con el objetivo.'),('Factibilidad','Plan semanal compatible con plazo y recursos.')])
    p('Precision@5 usa relevantes entre las primeras cinco posiciones dividido entre cinco, con posiciones no devueltas contadas como cero según protocolo. El soporte bibliográfico cuenta afirmaciones respaldadas entre afirmaciones evaluables. Si no hay afirmaciones evaluables se registra N/A y su motivo, no un 100 % automático. Ambas mediciones se mantienen separadas de validez de ID y coherencia de la propuesta.')
    p('Farid y Alex deben registrar sus identidades y exposición real. Alex es desarrollador y operador y puede conocer la asignación de brazos; no se describe su revisión como ciega o independiente de implementación. Si solo existe un evaluador sin exposición, se informa esa limitación y no se fabrica consenso. Los desacuerdos se guardan antes de discutirlos.')
    p('Si el tiempo o la cuota impiden el plan completo, solo puede aplicarse la contingencia ratificada y documentada antes de ejecutar. Una comparación A/B con cuatro casos DEV públicos sería exploratoria y se reportaría en otra sección: casos conocidos, sin sustitución del holdout y sin inferencia confirmatoria. En la evidencia disponible todavía no existe ese lote exploratorio.')
    page('IX Discusión y conclusiones')
    paragraphs(SECTIONS[5][1][:2])
    p('Las tres corridas reales muestran por qué deben separarse controles y utilidad de una propuesta. Primero fue necesario observar fallos del formato de auditoría; después, con auditorías válidas, la disponibilidad de datos mantuvo un rechazo legítimo. Relajar ese rechazo para obtener SUCCESS alteraría la interpretación del sistema y del experimento. Los resultados parciales se conservan como evidencia y deben incluirse en la discusión final.')
    h('Conclusiones')
    p('Se dispone de corpus trazable, recuperación reproducible e integración revisada con 132 pruebas offline correctas al combinar los componentes. Alex confirmó aceptación técnica de DEV01 sobre 7cb042d. La conclusión sobre eficacia comparativa permanece pendiente del experimento V03. No se afirma superioridad multiagente, significancia estadística ni aprobación de tesis.')
    h('Referencias')
    refs=[
        '[1] S. Studer et al., “Towards CRISP-ML(Q): A Machine Learning Process Model with Quality Assurance Methodology,” arXiv:2003.05155v2, 2021. [En línea]. Disponible: https://arxiv.org/abs/2003.05155v2',
        '[2] Q. Wu et al., “AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation,” arXiv:2308.08155v2, 2023. [En línea]. Disponible: https://arxiv.org/abs/2308.08155v2',
        '[3] G. Li, H. A. A. K. Hammoud, H. Itani, D. Khizbullin y B. Ghanem, “CAMEL: Communicative Agents for Mind Exploration of Large Language Model Society,” arXiv:2303.17760v2, 2023. [En línea]. Disponible: https://arxiv.org/abs/2303.17760v2',
        '[4] Equipo ThesisAgent AI, “Corpus, procedencia, protocolo y evidencias de desarrollo,” repositorio KiritoHyrules/thesisagent, 2026. [En línea]. Disponible: https://github.com/KiritoHyrules/thesisagent. Consulta: 1 dic. 2026.'
    ]
    for item in refs:
        ref=p(item,'Reference entry');ref.paragraph_format.keep_together=True
    h('Anexo de reproducción y trazabilidad')
    p('El snapshot se reproduce mediante scripts/collect_i2.py y scripts/analyze_i2.py según el manifiesto. La revisión de relevancia DEV se comprueba con python -m scripts.verify_i2_relevance. Las pruebas se ejecutan con CPython 3.12 y requirements-common.lock.txt; la entrada de aplicación es main.py. El runner experimental es scripts/run_v03.py y no se ejecuta automáticamente al abrir los entregables [4].')
    p('La revisión formal de I1 está en PR31, review 6141473372; la aprobación de 7cb042d en PR28, review 6141799268. Las conformidades de D02 y D03 quedaron en issues #5/#6. Las trazas completas de revisión offline se conservaron localmente; los resultados publicados distinguen datos reportados por el operador y comprobaciones propias de I2 [4].')
    p('Este manuscrito usa el archivo de plantilla 2026 proporcionado por Farid. El enunciado PC4 nombra la edición 2025; esa diferencia y el requisito de código en un único archivo main.py requieren confirmación de Alex en la auditoría E04. La adaptación documental no acredita por sí sola el cumplimiento de esas condiciones ni cierra V03.')
    target=ROOT/'deliverables/paper/ThesisAgent_consolidado_borrador.docx'
    doc.save(target)
    assert hashlib.sha256(args.template.read_bytes()).hexdigest()==template_hash
    print(target)

if __name__=='__main__': main()
