# Guía obligatoria Git y GitHub — PC4 G4

**Para I1, I2 e I3.** No empezar hasta que el coordinador autorice el inicio. [ThesisAgent AI](https://github.com/KiritoHyrules/thesisagent) es el repositorio público y la única fuente de código. Usar PowerShell desde la raíz en Windows; no se requiere GitHub CLI. El navegador se utiliza para issues y PR. No enviar archivos por WhatsApp ni trabajar en otro repo.

## 0. Preparación (solo coordinador, una vez)

1. Auditar el commit inicial de `main` y las 17 tarjetas de [GitHub Issues](https://github.com/KiritoHyrules/thesisagent/issues). No volver a importar el [índice](ISSUES.csv) ni duplicar tarjetas.
2. En Settings → Collaborators, invitar únicamente a los otros dos integrantes cuando se conozcan sus cuentas y confirmar su aceptación. En A03, registrar el mapeo I1/I2/I3 y la hora límite. No usar cuentas inventadas.
3. Verificar la protección de `main`: PR y una aprobación de otro integrante, sin checks de CI obligatorios. Si no hay protección técnica, aplicar las mismas reglas por acuerdo. No hacer push directo a `main`.
4. La publicación de la fundación y el estado Ready no autorizan el trabajo. Solo el coordinador puede anunciar el inicio después de auditar y ratificar la fundación.

## 1. Cada integrante: clonar y configurar (una vez)

Aceptar invitación, instalar Git, VS Code, Python candidato 3.12 (A01 lo ratifica). Abrir PowerShell en una carpeta de trabajo fuera de otro repo.

```powershell
git clone https://github.com/KiritoHyrules/thesisagent.git
cd thesisagent
git remote -v
git status
git switch main
git pull --ff-only origin main
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
code .
```

Si `code` no está en PATH, abrir VS Code → File → Open Folder. En VS Code seleccionar intérprete `.venv\Scripts\python.exe` (Ctrl+Shift+P → Python: Select Interpreter). No hace falta activar el entorno si se invoca su Python con ruta explícita. En Linux/macOS usar `python3.12 -m venv .venv` y `.venv/bin/python`. Si falla `py -3.12`, comprobar `py -0p`, instalar versión ratificada o usar ejecutable equivalente. No instalar dependencias definitivas hasta A01; después `...python.exe -m pip install -r requirements.txt` y `...python.exe -m pip check`. Cada persona usa credencial propia: configurar variables de entorno según README tras A01, jamás versionar `.env`.

## 2. Qué rama debo crear y cuándo

Una rama por tarjeta, nunca una rama eterna por integrante. Siempre partir de `main` actualizado y limpio. Primera tarjeta asignada:

| I1 | I2 | I3 |
|---|---|---|
| `i1/a01-poc` | `i2/d01-sources` | `i3/a02-quality` |

Secuencia de ramas y tarjetas (el ID siempre coincide con el issue; consultar [dependencias del plan (§8)](PLAN_OPERATIVO.md#8-kanban-operativo-para-tres-integrantes), no saltarlas):

- I1: A01 `i1/a01-poc`, A03 `i1/a03-contracts`, M01 `i1/m01-dialogue`, M02 `i1/m02-integration`, M03 `i1/m03-stability`, E04 `i1/e04-release`.
- I2: D01 `i2/d01-sources`, D02 `i2/d02-corpus`, D04 `i2/d04-retrieval`, D03 `i2/d03-eda`, E02 `i2/e02-paper`, E03 `i2/e03-slides`.
- I3: A02 `i3/a02-quality`, V01 `i3/v01-validation`, V02 `i3/v02-baseline`, E01 `i3/e01-local-demo`, V03 `i3/v03-experiment`.
- Los aportes al paper pueden hacerse en los archivos `deliverables/paper/aportes/I1.md`, `I2.md`, `I3.md` desde la rama de la tarjeta técnica propia; I2 consolida. A03 y E04 son coordinación conjunta con un dueño de merge. No abrir ramas para una reunión sin cambios; registrar el acuerdo como comentario/archivo por PR.

Ejemplo exacto para I2 en D01 (los demás sustituyen la rama y el ID):

```powershell
git status --short
git switch main
git pull --ff-only origin main
git switch -c i2/d01-sources
git branch --show-current
```

Mover el issue D01 de Ready a In Progress en GitHub (si se usan etiquetas, cambiar `ready` por `in-progress`). Leer la tarjeta. No tocar módulos de otra persona sin acuerdo. Si falta una dependencia, comentar el bloqueo y marcar `blocked`; no improvisar contratos. Una tarjeta principal en curso por persona.

## 3. Guardar, probar y subir mi parte

Ejemplo I2 D01; adaptar rutas a los archivos de TU tarjeta, no copiar rutas ajenas. Guardar en VS Code, comprobar y luego subir:

```powershell
git status --short
git diff
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
git add data/sample_documents.csv data/source_manifest.json results/poc/I2.md
git diff --cached
git commit -m "D01: document verified scientific sources"
git push -u origin i2/d01-sources
```

Si el archivo de evidencia todavía no existe, crearlo según la tarjeta. Añadir archivos explícitos; no `git add .` rutinario. Un commit es local; `git push` publica la rama, no fusiona main. Puedes hacer más commits en esa rama (`git push` sin `-u` después). No subir credenciales, datasets privados, cachés o logs sin revisar. Para dejar una evidencia parcial, abrir Draft PR y declarar qué falta; no cerrar issue aún.

## 4. Abrir PR y solicitar revisión

GitHub → Pull requests → New pull request → base `main`, compare tu rama. Título `[D01] ...`. Completar plantilla: archivos, comandos, resultados reales, riesgos y dependencia desbloqueada. En el cuerpo usar `Closes #NUMERO_REAL` únicamente cuando la tarjeta se complete (si es avance parcial, `Refs #NUMERO_REAL`). Solicitar al revisor indicado por la tabla del plan y mover el issue a Review. Añadir hash/PR al issue. Nunca declarar una prueba no ejecutada como aprobada.

Revisor: revisar Files changed, reproducir la comprobación indicada con el intérprete virtual y fuentes autorizadas, comparar criterios Done. Para revisar localmente sin pisar trabajo propio, cerrar/commitear primero cambios locales y usar:

```powershell
git fetch origin
git switch -c review-d01 origin/i2/d01-sources
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
git switch main
```

Si ya existe `review-d01`, usar nombre distinto o actualizar esa rama limpia. En GitHub → Files changed → Review changes → Approve o Request changes (si el rol lo permite). Si hace falta corregir, el autor vuelve a su rama, añade commits y push; no abrir nuevo PR para el mismo cambio. No aprobar solo por aparecer código en pantalla.

## 5. Actualizar una rama y resolver conflictos

Antes de integrar y si main cambió:

```powershell
git switch i2/d01-sources
git status --short
git fetch origin
git merge origin/main
```

Si hay cambios sin commit, guardarlos en su rama con commit de avance antes de merge; no perderlos con reset. Si aparece conflicto, abrir VS Code Source Control, resolver con el dueño del archivo, conservar el contrato acordado, eliminar marcadores, ejecutar prueba. `git add RUTA_RESUELTA`, `git commit` si Git lo solicita, `git push`. Si no sabes resolverlo, `git merge --abort` (solo si hay merge en curso) y avisar al coordinador; no usar `git push --force`, `git reset --hard` ni aceptar todo indiscriminadamente. Si estás en rama equivocada con cambios, no borres nada: avisa, guarda cambios en rama de rescate y acuerda cómo trasladarlos.

## 6. Fusionar, cerrar y empezar la siguiente tarjeta

El coordinador I1 fusiona el PR revisado en GitHub (Squash and merge preferido, mantener ID en mensaje). Si se dispone de aprobación técnica, exigirla; si no, comentario explícito del revisor con evidencia. Nadie se autoaprueba; I2/I3 revisan a I1. Confirmar commit en main, cerrar issue si no lo cerró GitHub, mover a Done y habilitar dependientes que ya satisfagan sus requisitos de arranque. No marcar Done antes del merge ni mientras falte una dependencia de cierre. Autor:

```powershell
git switch main
git pull --ff-only origin main
git status --short
# La próxima rama se crea solo cuando su tarjeta esté Ready.
git switch -c i2/d02-corpus
```

No reutilizar ramas fusionadas; puede eliminarse la rama remota desde GitHub una vez aprobada y fusionada. Si otro integrante bloquea, revisar su PR o avanzar documentación/casos dev permitidos, no construir dependencias con interfaces inventadas.

## 7. Trabajo paralelo y comunicación

- I1: `agents.py`, `pipeline.py`, `main.py`, configuración/dependencias. I2: `data_engine.py`, corpus, manifest, EDA. I3: `validation.py`, `evaluation.py`, reglas, casos y QA. Tests por componente y evidencia por dueño. Cambios a firmas, esquemas o config compartida se acuerdan en A03 o issue de cambio, con dueño y revisión.
- Sincronizar al inicio y antes de integrar: completado, siguiente tarjeta, bloqueo, PR, dependencia. Usar [un solo flujo de estados](PLAN_OPERATIVO.md#3-metodología-y-gestión) en GitHub. Bloqueo: comando, error redactado, evidencia, alternativa y tarjeta afectada. No enviar claves ni respuestas privadas al chat.
- I3 custodia el holdout fuera del repositorio público, registra hash y fecha y no lo usa para ajustar el sistema. Publicar solo evidencia expresamente autorizada y revisada.

## 8. Release y entrega

Después de E04 y aprobación conjunta, coordinador desde main limpio:

```powershell
git switch main
git pull --ff-only origin main
git rev-parse HEAD
git tag -a pc4-final -m "PC4 G4 final reviewed submission"
git push origin pc4-final
```

No reutilizar un tag ya publicado; crear uno nuevo si hay corrección y registrar qué versión se evaluó. GitHub Releases → Draft a new release → elegir tag existente → incluir enlaces a paper/presentación, instrucciones y limitaciones. Entregar conforme al canal del docente. Verificar que se puede clonar el tag desde una segunda computadora y que las evidencias corresponden a la versión realmente evaluada. El coordinador decide formato final si el docente exige un único main.py; no anunciar entrega hasta realizarla.
