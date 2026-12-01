import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';
const [runtime,skill]=process.argv.slice(2);
if(!runtime||!skill) throw Error('Provide bundled runtime and presentation skill paths');
process.env.RUNTIME_NODE_MODULES=path.join(runtime,'node/node_modules');
const {Presentation,PresentationFile}=await import(pathToFileURL(path.join(runtime,'node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs')));
const {finalizePresentation}=await import(pathToFileURL(path.join(skill,'container_tools/artifact_tool_utils.mjs')));
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const build=await fs.mkdtemp(path.join(root,'.local/academic-slides-'));
const out=path.join(root,'deliverables/presentation');
const deck=Presentation.create({slideSize:{width:1280,height:720}});
const content=[
['ThesisAgent AI','Propuestas de tesis con evidencia documental','Alex · Farid · César','Borrador consolidado — resultados V03 pendientes'],
['Problema y objetivos','Convertir un interés en una propuesta verificable.','Antecedentes trazables, método y plan compatibles con recursos.','Asistencia preliminar sujeta a revisión de un asesor.'],
['Marco teórico','CRISP-ML(Q): riesgos y calidad durante el proceso.','AutoGen: conversaciones y herramientas autorizadas.','CAMEL: especificación y cooperación mediante roles.'],
['Metodología del proyecto','Fuentes → corpus → TF-IDF → EDA.','Especificación → diálogo → validación → corrección acotada.','Freeze → comparación pareada → evaluación humana.'],
['Materiales y métodos de datos','119 documentos: 105 artículos y 14 tesis.','125 registros iniciales; 6 exclusiones por alcance.','Muestra de conveniencia; procedencia, licencias y hash.'],
['Composición del corpus'],
['Arquitectura revisada de I1','Especificación, grounding, coordinación y análisis.','Validación determinista y auditoría semántica independiente.','Corrección acotada, revalidación e informe desde la propuesta real.'],
['Recuperación local y calidad de datos','TF-IDF sobre título, resumen y palabras clave.','Fit solo en corpus; coseno positivo y empates por ID.','73 resúmenes ausentes de 119; cobertura e idioma limitan la búsqueda.'],
['Resultados técnicos y revisión DEV','119/119 pruebas offline del PR28 e9dbfac.','P@5 DEV de I2: 0,20 / 0,80 / 0,80; media 0,60.','I3 con metadatos locales: 0,2667; cinco desacuerdos conservados.'],
['Experimento V03 pendiente','Baseline y multiagente con casos y configuración congelados.','Rúbrica 0–2: pregunta, datos, evaluación y cronograma.','Resultados, latencia, consumo y fallos se incorporan tras el lote real.'],
['Conclusiones y recomendaciones','Corpus y recuperación reproducibles; integración verificada offline.','La utilidad comparativa requiere resultados reales de V03.','Revisión humana, cobertura limitada y trazabilidad de cada afirmación.']
];
function text(s,value,x,y,w,h,size,color,bold=false){const t=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});t.text=value;t.text.style={fontFamily:'Arial',fontSize:size,color,bold};}
for(const [index,[title,...lines]] of content.entries()){
 const s=deck.slides.add();s.background.fill=index===0?'#102d42':'#ffffff';
 text(s,title,70,55,1130,100,index===0?60:44,index===0?'#ffffff':'#153d5c',true);
 lines.forEach((line,i)=>text(s,line,80,210+i*115,1100,90,29,index===0?'#ffffff':'#182b3a'));
 if(index===5){s.images.add({blob:await fs.readFile(path.join(root,'results/figures/i2/topics.png')),contentType:'image/png',position:{left:150,top:145,width:980,height:470}});text(s,'Muestra de conveniencia OpenAlex y ALICIA · n=119 · Categorías de consulta',80,630,1130,60,22,'#182b3a');}
 s.speakerNotes.text='Borrador al 1 diciembre 2026. Alex: arquitectura y demo; Farid: datos y EDA; protocolo de César: evaluación. Fuentes: PR28 e9dbfac, PR30 83e53d3, PR29 revisión 6139082852, evaluation/rubric.csv, data/source_manifest.json y results/i2/corpus_stats.json. Papers: arXiv:2003.05155v2, 2308.08155v2 y 2303.17760v2. I2 e I3 usaron distinta evidencia para relevancia; no hay consenso en cinco juicios. DEV01 y V03 reales pendientes. Confirmar con Alex descripción técnica reconstruida de código; archivos de aportes I1/I3 aún pendientes.';
 const png=await deck.export({slide:s,format:'png',scale:1});await fs.writeFile(path.join(build,`slide-${index+1}.png`),new Uint8Array(await png.arrayBuffer()));
}
const candidatePath=path.join(build,'candidate.pptx');await(await PresentationFile.exportPptx(deck)).save(candidatePath);
const finalPath=path.join(out,'ThesisAgent_consolidado_borrador.pptx');
await finalizePresentation({workspaceDir:root,candidatePath,finalPath,
 pythonExecutable:path.join(runtime,'python/python.exe'),
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],
 explicitTotalSlideCount:11,fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,
 receiptPath:path.join(build,'validation.json')});
console.log(build);
