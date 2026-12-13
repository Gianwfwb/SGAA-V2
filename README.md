# Materias Pendientes

Plataforma web para que las escuelas secundarias argentinas lleven el seguimiento de las **materias pendientes de recuperación** y las **materias previas**.
Varias escuelas conviven en la misma instalación y ninguna ve los datos de otra. Cada persona entra según su rol:

| Rol | Qué hace |
|---|---|
| **Owner** | Crea y administra las escuelas. Ve el detalle de cada una. Es la única cuenta que se crea desde la pantalla «Primera configuración». |
| **Director** (administrador de la escuela) | Importa personas, arma cursos y materias, fija períodos y plazos, mira estadísticas y configura la escuela. |
| **Preceptor** | Carga las planillas de notas de sus cursos (Excel, CSV, foto o PDF) y las notas de los exámenes. |
| **Profesor** | Ve a los alumnos que adeudan su materia, sube materiales, programa evaluaciones y responde consultas. |
| **Alumno** | Ve qué debe, en qué fecha rinde, el material de estudio, hace consultas y usa el asistente de estudio. |

> **Versión:** se muestra al pie de la pantalla de ingreso («Versión 2.0 · 12/12/2026») y en el menú lateral. Sirve para comprobar qué versión quedó publicada.

## Qué contiene este repositorio

```
render.yaml        Plano para publicar en Render (apunta a la carpeta «plataforma»)
iniciar.bat        Inicia la plataforma en tu computadora con Windows
README.md          Este archivo
plataforma/        Todo el programa
  app.py …         Servidor (FastAPI + SQLite)
  static/          Pantallas (HTML, CSS y JavaScript, sin dependencias externas)
  datos_de_prueba/ Archivos ficticios para probar los importadores (leer LEEME.txt)
  test_*.py        Pruebas automáticas del servidor
  prueba_navegador.py  Prueba completa en un navegador real
```

## Publicarla en internet (Render, para probar)

1. En GitHub creá un repositorio **privado y vacío** y subí **el contenido** de esta carpeta (que en la raíz queden `render.yaml`, `README.md`, `iniciar.bat` y la carpeta `plataforma`).
2. En [render.com](https://render.com) entrá con tu cuenta de GitHub → **New** → **Blueprint** → elegí el repositorio.
3. Render pide una sola vez la variable `CLAVE_INSTALACION`: inventá una de **12 caracteres o más** y anotala.
4. Cuando termine, abrí la dirección `https://…onrender.com`. Tocá **Primera configuración: crear la cuenta Owner**, escribí esa clave, tu correo y una contraseña de 12 caracteres o más.
5. Entrá con **Iniciar sesión**. En el menú del Owner, **Escuela de demostración** crea una escuela completa con datos ficticios y una cuenta por rol.

### Plan gratuito: límites que hay que conocer

Según la documentación de Render, un servicio gratuito **se duerme tras 15 minutos sin visitas** (despertarlo tarda alrededor de un minuto) y **todo lo que se guarda en el disco local se pierde al reiniciarse, redesplegarse o dormirse**. Eso incluye la base de datos SQLite. Además **no puede enviar correo** (bloquea los puertos 25, 465 y 587) ni tener un disco permanente. Sirve para probar, **no para usar con datos reales**. La pantalla de ingreso muestra un aviso de «Almacenamiento temporal» mientras se esté en ese caso.

Para que no tengas que volver a crear todo después de cada «sueño», en el plan gratuito podés agregar estas dos variables en Render → *Environment*: `SEMILLA_DEMO=1` y `DEMO_CLAVE=` una contraseña de 12 caracteres o más. Si la base está vacía, al arrancar se crean solos un Owner de prueba (`owner@demo.test`, con esa contraseña) y la escuela de demostración. **Solo para pruebas: quitalas antes de usar datos reales.**

### Que los datos no se borren (uso real)

1. Pasá el servicio a un plan pago de Render (en `render.yaml` cambiá el `plan` por el que elijas; los nombres vigentes están en la [documentación de Blueprints](https://render.com/docs/blueprint-spec)).
2. En el servicio: **Disk** → agregá un disco con ruta de montaje `/var/data`. (Los discos solo existen en planes pagos y hacen que cada despliegue se interrumpa unos segundos.)
3. En *Environment* agregá `DB_PATH=/var/data/escuela.db`.
4. Configurá un servidor de correo (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`) y borrá `CORREO_EN_CONSOLA`.
5. Descargá copias de seguridad con regularidad (Owner → *Configuración global* → *Copia de seguridad*). Contienen datos personales: guardalas en un lugar seguro.

SQLite alcanza para empezar con pocas escuelas. Antes de crecer mucho conviene migrar a PostgreSQL.

## Variables de entorno

| Variable | ¿Obligatoria? | Para qué sirve |
|---|---|---|
| `CLAVE_INSTALACION` | Sí, para crear el Owner desde la web | Evita que un desconocido cree la cuenta Owner. 12 caracteres o más. |
| `DB_PATH` | Con disco permanente | Ruta del archivo de la base (por defecto `escuela.db` junto al programa). |
| `COOKIE_SECURE` | No (por defecto `1`) | Pasar a `0` solo en tu computadora, donde no hay HTTPS. |
| `CORREO_EN_CONSOLA` | Solo pruebas | `1` escribe los códigos en el registro del servidor en lugar de enviarlos. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Uso real | Servidor de correo para códigos de verificación y recuperación de contraseña. |
| `VERIFICAR_CORREO` | No (por defecto `1`) | `0` desactiva la verificación del correo al registrarse. **Solo para pruebas.** |
| `ANTHROPIC_API_KEY` | No | Activa el asistente de estudio y la lectura de fotos/PDF de planillas. Sin ella esas funciones avisan que no están disponibles. |
| `MODELO_ASISTENTE`, `MODELO_LECTURA` | No | Modelo de IA a usar (por defecto `claude-sonnet-5-5`). |
| `SEMILLA_DEMO`, `DEMO_CLAVE` | Solo pruebas | Crea un Owner y la escuela de demostración al arrancar con la base vacía (ver arriba). |

Los secretos van **solo** en las variables de entorno del servidor: nunca en el código ni en GitHub.

## Probarla en tu computadora (Windows)

1. Instalá Python 3.11 o más nuevo desde python.org (probado con 3.11, 3.12 y 3.13) y marcá **Add python.exe to PATH**.
2. Descomprimí el ZIP (clic derecho → *Extraer todo*). No abras `index.html` con doble clic: la plataforma necesita el servidor.
3. Doble clic en `iniciar.bat`. La primera vez pide en la ventana negra el correo y la contraseña (12 caracteres o más) de tu cuenta **Owner**.
4. Se abre `http://localhost:8000`. **No cierres la ventana negra**: ahí aparecen los códigos de verificación por correo.

Los datos quedan en `plataforma\escuela.db`. En Mac o Linux: `cd plataforma`, `pip install -r requirements.txt`, `python app.py` y después `COOKIE_SECURE=0 CORREO_EN_CONSOLA=1 uvicorn app:app --port 8000`.

## Cuentas de prueba: la escuela de demostración

Owner → **Escuela de demostración** → elegís una contraseña → **Crear la escuela de demostración**. Se crea una escuela con 3 cursos, 22 alumnos, 4 profesores, 2 preceptores, 2 directores, notas, planillas, materiales y una evaluación, y una cuenta lista por rol (todas con la contraseña que elegiste; la pantalla muestra cada correo con un botón **Copiar**):

| Rol | Cuenta |
|---|---|
| Director | `director@demo.test` (y `vicedirector@demo.test`) |
| Preceptor | `preceptora@demo.test` (con cursos fijados) y `preceptor2@demo.test` |
| Profesor | `profesora@demo.test` (Matemática) y `profesor2@`, `profesora3@`, `profesor4@demo.test` |
| Alumno | `alumna.previa@demo.test` (Matemática previa), `alumno.pendiente@demo.test`, `alumno.recuperando@demo.test`, `alumna.aprobada@demo.test` |

Todos los datos son ficticios: los correos terminan en `.test` (no existen) y los DNI empiezan con 999. Para probar el registro de alumnos nuevos hay dos sin activar (Milagros Ortiz, con código, y Ezequiel Bravo, que no necesita código porque la escuela cargó su correo); la pantalla de la escuela de demostración muestra sus datos. Los archivos de `plataforma/datos_de_prueba/` y su `LEEME.txt` explican cómo probar los importadores y las planillas.

## Pruebas automáticas

Desde la carpeta `plataforma`:

- Servidor: `pip install pytest` y `python -m pytest -q` (cerca de 100 pruebas: aislamiento entre escuelas, seguridad, reglas de aprobación, importadores, planillas, evaluaciones).
- Recorrido completo en un navegador real, como lo haría una persona (usa solo datos ficticios y una base temporal):
  `pip install playwright`, `python -m playwright install chromium` y `python prueba_navegador.py` (agregá `--ver` para mirarlo en pantalla).

## Seguridad: qué hace

- Contraseñas con *scrypt*; sesiones con un código al azar guardado con hash, en una *cookie* `HttpOnly` y `SameSite=Strict` de 8 horas.
- 5 intentos fallidos bloquean la cuenta 15 minutos; el mensaje de error es el mismo exista o no el correo.
- Registro con DNI **y** código de un solo uso (vence a los 30 días) **y** verificación del correo. El DNI solo nunca alcanza.
- Cada consulta del servidor filtra por escuela: una escuela no ve a las personas, cursos ni notas de otra, y un rol no puede usar las funciones de otro (probado por la interfaz y por la API).
- Registro de cambios con quién, cuándo y qué; cabeceras de seguridad y política de contenido (CSP).
- No hay claves en el código: todo va en variables de entorno. Los datos de prueba son ficticios.

## Qué falta o depende de algo tuyo

Dicho sin maquillaje, para que nadie dé por hecho algo que no está:

| Tema | Estado |
|---|---|
| Google Classroom | **No implementado.** Requiere un proyecto de Google Cloud con credenciales OAuth y la verificación de Google. La pantalla Integraciones dice «No conectado»; no se simula nada. |
| Asistente de estudio y lectura de fotos/PDF de planillas | Implementados pero **solo probados con respuestas simuladas**: hace falta tu `ANTHROPIC_API_KEY` para verlos funcionar de verdad. Las preguntas y las imágenes van a un servicio externo: la escuela tiene que autorizarlo (hay menores; revisar la Ley 25.326). |
| Detección automática del curso al subir una planilla | **Excel y CSV: por reglas, no por IA.** Primero busca el curso escrito en los títulos de arriba («1°1», «2º B»); si no está, lo deduce de los DNI de los alumnos que figuran (al menos 2 y el 80 % de los del archivo). Si no hay certeza, la pantalla lo avisa y el curso se elige a mano. **Foto o PDF:** hay que elegir el curso antes de subirla (la IA necesita saber qué alumnos y materias esperar); si el documento dice que es de otro, lo avisa y cambia. |
| Correo (códigos, recuperación, avisos) | Funciona con un servidor SMTP que configures. El plan gratuito de Render lo bloquea. **Los avisos por correo de planillas atrasadas no están:** hoy los avisos son internos (campana). |
| Verificación en dos pasos | No implementada (la pantalla Seguridad lo dice). |
| Permisos finos para administradores adicionales | No: todos los directores de una escuela pueden lo mismo. |
| Otras modalidades de recuperación (trabajo práctico, combinadas) | No: se contemplan las instancias de examen de diciembre, febrero/marzo y previa. |
| Que el profesor corrija datos académicos con autorización | No: el profesor solo completa notas que faltan y elige el criterio de su materia. |
| El Owner «entrando como» una escuela | No: el Owner ve el detalle completo de cada escuela, pero no actúa en su nombre. |
| Notas conceptuales, códigos QR, importar personas desde PDF o foto | No. (Las **planillas de notas** sí se pueden subir como foto o PDF, con la clave de IA.) |
| Suscripciones y cobros | No: la pantalla dice «Próximamente». |
| Copias de seguridad automáticas | No: se descargan a mano desde el panel del Owner. |

## Decisiones de diseño

- **Períodos configurables por escuela.** Los regímenes cambian por provincia y por año (por ejemplo, la provincia de Buenos Aires usa cuatrimestres con intensificación en diciembre y febrero/marzo; CABA tiene cuatrimestres divididos en bimestres de seguimiento). Cada escuela elige entre 2 cuatrimestres, 4 bimestres o 3 trimestres, el criterio de recuperación y las instancias (diciembre y febrero/marzo, o solo febrero/marzo).
- **El estado de cada materia se calcula desde las notas** (aprobada, pendiente, previa, sin datos), así una corrección lo actualiza sola. Una nota que falta **no** cuenta como desaprobada.
- **Fechas en hora de Argentina** (UTC-3, sin horario de verano).
- Supuestos a validar con cada escuela: escala 1 a 10, nota mínima de aprobación y criterio de recuperación.

## Cómo actualizar el repositorio sin que queden archivos viejos

GitHub **no borra** los archivos que ya estaban: si subís una versión nueva encima, los viejos siguen ahí. Lo más seguro es empezar con un repositorio vacío:

1. Creá un repositorio nuevo, privado y sin ningún archivo.
2. Entrá en **uploading an existing file**, descomprimí el ZIP en tu computadora, abrí la carpeta descomprimida, seleccioná **todo su contenido** (`Ctrl + A`) y arrastralo. GitHub acepta hasta 100 archivos por vez y 25 MiB por archivo; si hace falta, subí primero `render.yaml`, `README.md` e `iniciar.bat` y después la carpeta `plataforma`.
3. Escribí un mensaje (por ejemplo «Versión 2.0») y tocá **Commit changes**.
4. En Render, creá el servicio otra vez con **New → Blueprint** apuntando al repositorio nuevo, y borrá el servicio viejo.

Para comprobar qué versión quedó publicada, mirá el pie de la pantalla de ingreso: tiene que decir «Versión 2.0 · 12/12/2026».
