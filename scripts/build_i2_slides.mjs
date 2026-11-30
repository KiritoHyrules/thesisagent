// Run with the bundled Node, passing runtime dependencies and presentations skill paths.
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
const [runtime, skill] = process.argv.slice(2);
if (!runtime || !skill) throw new Error('Pass runtime dependencies directory and presentations skill directory');
const { Presentation, PresentationFile } = await import(pathToFileURL(path.join(runtime, 'node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs')));
const { finalizePresentation, applyPresentationChartFont } = await import(pathToFileURL(path.join(skill, 'container_tools/artifact_tool_utils.mjs')));
const workspaceDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const stats = JSON.parse(await fs.readFile(path.join(workspaceDir, 'results/i2/corpus_stats.json'), 'utf8'));
const build = path.join(workspaceDir, '.local/i2_slides');
const out = path.join(workspaceDir, 'deliverables/presentation');
await fs.mkdir(build, {recursive:true}); await fs.mkdir(out, {recursive:true});
const presentation = Presentation.create({slideSize:{width:1280,height:720}});
function text(slide, value, x, y, w, h, size=25, color='#182b3a', bold=false) {
  const shape = slide.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},
    fill:'none',line:{fill:'none',width:0}});
  shape.text=value; shape.text.style={fontFamily:'Arial',fontSize:size,color,bold}; return shape;
}
function slide(title, note) {
  const s = presentation.slides.add(); s.background.fill='#ffffff';
  text(s,title,70,55,1140,100,44,'#153d5c',true);
  text(s,'ThesisAgent AI · Borrador I2 · Pendiente de integración',70,662,1040,26,17,'#596b78');
  text(s,String(presentation.slides.items.length),1170,662,40,26,17,'#596b78');
  s.speakerNotes.text=note; return s;
}
function paragraphs(s, items) {
  items.forEach((item,i)=>text(s,item,76,185+i*110,1100,95,29));
}
let s=slide('Datos y recuperación para ThesisAgent AI',
  'Introducción. Farid presenta la contribución I2. El sistema completo aún no está integrado. Fuentes: docs/PLAN_OPERATIVO.md y results/i2/corpus_stats.json.');
text(s,`${stats.document_count} documentos científicos`,76,225,1090,90,58,'#153d5c',true);
text(s,'Un corpus trazable y un motor TF-IDF local',76,335,1080,80,32);
text(s,'Farid · PC4 Grupo 4 · FIIS UNI\n30 de noviembre de 2026',76,490,1000,90,25);
s=slide('Problema de investigación',
  'Problema. La propuesta requiere antecedentes verificables. La búsqueda no prueba originalidad ni disponibilidad de datasets. Fuente: plan operativo, objetivo y alcance.');
paragraphs(s,['El estudiante necesita antecedentes que pueda consultar y contrastar.',
 'Los agentes necesitan identificadores y resultados de herramientas verificables.',
 'La cobertura de fuentes y los resúmenes disponibles limitan la propuesta.']);
s=slide('Objetivos de la contribución I2',
  'Objetivos. D01 fuentes, D02 corpus, D04 recuperación, D03 EDA. No confundir implementación local con cierre de tarjetas.');
paragraphs(s,['Construir un corpus con fuentes, fechas y reglas de inclusión.',
 'Recuperar documentos con una interfaz común para I1 e I3.',
 'Describir la calidad y entregar evidencia reproducible para la evaluación.']);
s=slide('Marco teórico',
  'CRISP-ML(Q): Studer et al., https://arxiv.org/abs/2003.05155v2, 3.1–3.2. AutoGen: Wu et al., https://arxiv.org/abs/2308.08155v2, 2.1–2.2. CAMEL: Li et al., https://arxiv.org/abs/2303.17760v2, 3.1–3.2. Son fundamentos, no evidencia de mejora en esta aplicación.');
paragraphs(s,['CRISP-ML(Q): requisitos, riesgos y calidad durante el proceso.',
 'AutoGen: agentes conversables y herramientas. Integración a cargo de I1.',
 'CAMEL: especificación de tareas y cooperación mediante roles.']);
s=slide('Metodología de datos',
  'Muestra de conveniencia. OpenAlex: 35 artículos por consulta, 2020–2026. ALICIA: hasta 8 fichas UNI-Tesis por consulta, sin filtro temporal. Seis exclusiones por señal temática; cero duplicados en el snapshot. Fuente: data/source_manifest.json.');
paragraphs(s,['Obtención acotada desde OpenAlex y ALICIA UNI-Tesis.',
 'Normalización, filtro temático y comprobación de duplicados.',
 '125 registros iniciales y 6 exclusiones documentadas. Quedan 119.',
 'Versionado mediante SHA-256 y procedencia por documento.']);
s=slide('Materiales y método de recuperación',
  'Python 3.12.10 y versiones en requirements-i2.lock.txt. TF-IDF con unigramas/bigramas, TF sublineal, IDF suavizado y L2. La consulta solo se transforma. Coseno positivo, empate por ID. Sin traducción ni embeddings. Fuente: src/data_engine.py.');
paragraphs(s,['Texto disponible: título, resumen y palabras clave.',
 'TF-IDF ajustado una vez al corpus. Consultas sin reajuste.',
 'Similitud coseno para ordenar hasta cinco coincidencias positivas.',
 'La puntuación mide coincidencia léxica, no calidad científica.']);
function chart(s,categories,values,title){
 const ch=s.charts.add('bar',{position:{left:80,top:175,width:780,height:415},
  categories,series:[{name:'Documentos',values,fill:'#235789'}],title,
  titleTextStyle:{typeface:'Arial',fontSize:23},hasLegend:false,
  barOptions:{direction:'column'},dataLabels:{showValue:true,position:'outEnd',textStyle:{typeface:'Arial',fontSize:22}},
  xAxis:{textStyle:{typeface:'Arial',fontSize:21}},yAxis:{min:0,numberFormatCode:'0',textStyle:{typeface:'Arial',fontSize:19}}});
 applyPresentationChartFont(ch,{fontFamily:'Arial'});
}
s=slide('Resultados del corpus',
  'Fuente: results/i2/corpus_stats.json y data/documents.csv. Categorías derivadas de consultas, no clasificación experta. La muestra no representa la producción científica. N=119.');
chart(s,['IA','Analítica','Software'],[stats.distributions.topic.IA,stats.distributions.topic['Analítica de datos'],stats.distributions.topic['Ingeniería de software']],'Documentos por categoría de consulta');
text(s,'105 artículos\n14 tesis UNI\n\n9 líneas FIIS\npreliminares',905,235,300,285,30);
s=slide('Resultados de calidad',
  'Fuente: results/i2/missing.csv. n=119. 73 resúmenes ausentes incluyen omisiones por licencia. 105 artículos en inglés y 14 tesis en español. Precision@5 pendiente de relevancia humana; no existen resultados multiagente.');
chart(s,['Resumen','DOI','Institución'],[stats.missing.abstract,stats.missing.doi,stats.missing.institution],'Registros con campos vacíos');
text(s,'73 sin resumen\n61,34% del corpus\n\nPrecision@5\npendiente',905,225,300,280,29);
s=slide('Conclusiones y recomendaciones',
  'Conclusiones del aporte I2. Revisar pertinencia con I3, reconciliar interfaces y dependencias con I1, completar experimento y plantilla docente antes de la entrega final. No se afirma superioridad multiagente ni aprobación de tesis.');
paragraphs(s,['El corpus y el motor local están disponibles para integración.',
 'El idioma y la falta de resúmenes limitan la recuperación.',
 'I2 e I3 deben revisar relevancia y calcular Precision@5.',
 'El cierre académico requiere A03, aportes del equipo y resultados V03.']);
for(const [i,s] of presentation.slides.items.entries()){
 const png=await presentation.export({slide:s,format:'png',scale:1});
 await fs.writeFile(path.join(build,`slide-${i+1}.png`),new Uint8Array(await png.arrayBuffer()));
}
const candidatePath=path.join(build,'candidate.pptx');
await (await PresentationFile.exportPptx(presentation)).save(candidatePath);
const finalPath=path.join(build,'verified.pptx');
await fs.rm(finalPath,{force:true});
await finalizePresentation({workspaceDir,candidatePath,finalPath,
 pythonExecutable:path.join(runtime,'python/python.exe'),
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],
 explicitTotalSlideCount:9,requiredNativeChartOwnerSlides:[7,8],
 materializeLiteralChartWorkbooks:true,fontPolicy:{basis:'design',families:['Arial']},
 verifyArtifactToolImport:true,receiptPath:path.join(build,'validation.json')});
const outputPath=path.join(out,'I2_borrador.pptx');
await fs.copyFile(finalPath,outputPath);
console.log(outputPath);
console.log('Exportar PDF con LibreOffice desde este PPTX; ver docs/I2_GUIA.md.');
