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
['ThesisAgent AI','Propuestas de tesis con evidencia documental','Alexander Adolfo Canales Lujan · Cesar Cuno Jhullanca · Farid Anthony Roman Calderon','V03 real ejecutado · evaluación humana pendiente'],
['Problema y objetivos','Convertir un interés en una propuesta verificable.','Antecedentes trazables, método y plan compatibles con recursos.','Asistencia preliminar sujeta a revisión de un asesor.'],
['Marco teórico','CRISP-ML(Q): riesgos y calidad durante el proceso.','AutoGen: conversaciones y herramientas autorizadas.','CAMEL: especificación y cooperación mediante roles.'],
['Metodología del proyecto','Fuentes → corpus → TF-IDF → EDA.','Especificación → diálogo → validación → corrección acotada.','Freeze → comparación pareada → evaluación humana.'],
['Materiales y métodos de datos','119 documentos: 105 artículos y 14 tesis.','125 registros iniciales; 6 exclusiones por alcance.','Muestra de conveniencia; procedencia, licencias y hash.'],
['Composición del corpus'],
['Arquitectura revisada de I1','Especificación, grounding, coordinación y análisis.','Validación determinista y auditoría semántica independiente.','Corrección acotada, revalidación e informe desde la propuesta real.'],
['Recuperación local y calidad de datos','TF-IDF sobre título, resumen y palabras clave.','Fit solo en corpus; coseno positivo y empates por ID.','73 resúmenes ausentes de 119; cobertura e idioma limitan la búsqueda.'],
['Resultados técnicos y revisión DEV','7cb042d combinado con main: 132/132 pruebas offline OK.','P@5 DEV de I2: 0,20 / 0,80 / 0,80; media 0,60.','I3 con metadatos locales: 0,2667; cinco desacuerdos conservados.'],
['Tres corridas DEV01 reales reportadas','e9dbfac: 44,797 s · 9 llamadas · 30 983 tokens.','e5f2461: 47,656 s · 9 llamadas · 30 983 tokens.','7cb042d: 44,516 s · 9 llamadas · 30 928 tokens.'],
['DEV01 aceptado técnicamente por I1','Las tres corridas terminaron PARTIAL/REVISE, sin errores API.','En 7cb042d funcionaron ambas auditorías semánticas.','El rechazo final preserva una limitación legítima de disponibilidad de datos.'],
['V03: ocho pares reales sin repeticiones','16 ejecuciones con Gemini sobre los ocho casos originales.','SHA 30a0c91, freeze registrado antes de ejecutar.','Sin repeticiones: variabilidad entre ejecuciones no estimada.'],
['V03: estados operativos, ocho por brazo','A: 2 FAILED · 3 PARTIAL · 3 NEEDS_CLARIFICATION.','B: 2 SUCCESS · 2 PARTIAL · 4 NEEDS_CLARIFICATION.','Estados del software; evaluación humana aún pendiente.'],
['V03: métricas de checkpoints completos','Latencia media A: 8,482 s · B: 17,127 s.','Llamadas registradas A: 9 · B: 27; tokens conocidos: 93 199.','Consumo total puede ser mayor por una ejecución interrumpida.'],
['V03: incidente y límites de comparación','Dos fallos TLS del baseline conservados; entorno CA ajustado.','Mismo freeze y lote: 3 checkpoints reutilizados y 13 nuevos.','Sin superioridad demostrada; fallos asimétricos y juicio humano pendiente.'],
['Conclusiones y recomendaciones','Flujo técnico aceptado por I1; propuesta DEV01 aún no aprobada.','V03 ejecutado con incidente de entorno; sin conclusión de superioridad.','Revisión humana, cobertura limitada y trazabilidad de cada afirmación.']
];
function text(s,value,x,y,w,h,size,color,bold=false){const t=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});t.text=value;t.text.style={fontFamily:'Arial',fontSize:size,color,bold};}
for(const [index,[title,...lines]] of content.entries()){
 const s=deck.slides.add();s.background.fill=index===0?'#102d42':'#ffffff';
 text(s,title,70,55,1130,100,index===0?60:44,index===0?'#ffffff':'#153d5c',true);
 lines.forEach((line,i)=>text(s,line,80,210+i*115,1100,90,29,index===0?'#ffffff':'#182b3a'));
 if(index===5){s.images.add({blob:await fs.readFile(path.join(root,'results/figures/i2/topics.png')),contentType:'image/png',position:{left:150,top:145,width:980,height:470}});text(s,'Muestra de conveniencia OpenAlex y ALICIA · n=119 · Categorías de consulta',80,630,1130,60,22,'#182b3a');}
 s.speakerNotes.text='Borrador al 1 diciembre 2026. Alex confirmó la arquitectura y aceptación técnica DEV01 en 7cb042d. La auditoría semántica final usa solicitud directa al proveedor con JSON Schema estricto, manteniendo el presupuesto común; no atribuir esa llamada a CAMEL. Tres corridas DEV01 reales reportadas por I1: e9dbfac 44.797 s/30983 tokens; e5f2461 47.656 s/30983; 7cb042d 44.516 s/30928. Todas 9 llamadas, PARTIAL/REVISE y cero errores API; las dos primeras reportan 2 sesiones, la tercera no cuantifica sesiones ni reintentos en el mensaje. En la tercera ambas auditorías válidas y el rechazo por disponibilidad no confirmada de datos individuales es legítimo. Datos reportados por el operador, sin trazas originales auditadas aquí. No son comparación A/B ni V03. V03 real completado: ocho casos AB, 16 checkpoints, sin repeticiones. Alcance y decisión registrados antes del freeze; software SHA 30a0c91. A: 2 FAILED, 3 PARTIAL, 3 NEEDS_CLARIFICATION. B: 2 SUCCESS, 2 PARTIAL, 4 NEEDS_CLARIFICATION. Dos fallos TLS A preservados; almacén de CA del entorno alineado con Windows, sin desactivar TLS ni cambiar código. Se interrumpió una corrida B antes del checkpoint: consumo adicional no conciliado. Reanudación mismo lote/freeze, 3 checkpoints reutilizados, 13 nuevos. La desviación de entorno y fallos asimétricos limitan validez confirmatoria; no afirmar superioridad. Medias de latencia 8.482 s A / 17.127 s B sobre ocho checkpoints por brazo, con fallos y aclaraciones. Llamadas 9 A /27 B; tokens conocidos 14432 A /78767 B; dos ejecuciones A sin tokens informados. Evaluación humana interna pendiente y exposición por declarar. Fuentes adicionales: results/i2/v03/automatic_aggregate.json, freeze_public_metadata.json y README.md. El paper final LaTeX lo consolida Alex con estas limitaciones. Fuentes: results/i2/dev01_real_reported.json, PR31 review 6141473372, actualizaciones de Alex transmitidas por Farid, PR28 7cb042d (132/132 offline en main combinado), PR30 83e53d3, PR29 review 6139082852 y evaluation/rubric.csv. No hay consenso en cinco juicios DEV. Papers: arXiv:2003.05155v2, 2308.08155v2 y 2303.17760v2.';
 const png=await deck.export({slide:s,format:'png',scale:1});await fs.writeFile(path.join(build,`slide-${index+1}.png`),new Uint8Array(await png.arrayBuffer()));
}
const candidatePath=path.join(build,'candidate.pptx');await(await PresentationFile.exportPptx(deck)).save(candidatePath);
const finalPath=path.join(build,'final','ThesisAgent_consolidado_borrador.pptx');
await fs.mkdir(path.dirname(finalPath),{recursive:true});
await finalizePresentation({workspaceDir:root,candidatePath,finalPath,
 pythonExecutable:path.join(runtime,'python/python.exe'),
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],
 explicitTotalSlideCount:16,fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,
 receiptPath:path.join(build,'validation.json')});
await fs.copyFile(finalPath,path.join(out,'ThesisAgent_consolidado_borrador.pptx'));
console.log(build);
