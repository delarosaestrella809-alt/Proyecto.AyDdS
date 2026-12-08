# PetShop

E-commerce de artículos para mascotas con venta de medicamentos y servicio
veterinario.

**Materia:** Análisis y Diseño de Software
**Equipo:** Estrella De la Rosa Galicia y Aldo Ugalde Mendoza

Arquitectura cliente-servidor en tres capas con el patrón **MVT de Django**,
una aplicación de Django por cada módulo del sistema.

---

## 1. Requisitos previos

| Programa | Versión usada | Para qué |
|---|---|---|
| Python | 3.15 (funciona desde 3.10) | Ejecutar Django |
| MariaDB Server | 11.8, puerto 3306 | Base de datos `petshop_db` |
| HeidiSQL | cualquiera | Crear y revisar la base de datos |
| Navegador | Chrome, Firefox, Edge o móvil | Usar el sistema |

---

## 2. Instalación en Windows

### 2.1 Crear la base de datos en HeidiSQL

Abre HeidiSQL, conéctate con el usuario `root` y ejecuta:

```sql
CREATE DATABASE petshop_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

### 2.2 Configurar el archivo `.env`

Copia `.env.example` como `.env` y escribe la contraseña de tu MariaDB:

```powershell
Copy-Item .env.example .env
```

Contenido del archivo `.env`:

```
DB_NAME=petshop_db
DB_USER=root
DB_PASSWORD=tu_password_de_mariadb
DB_HOST=localhost
DB_PORT=3306
SECRET_KEY=una-llave-larga-y-aleatoria
DEBUG=True
```

> El archivo `.env` **no se sube al repositorio** (está en `.gitignore`)
> porque contiene credenciales.

### 2.3 Entorno virtual e instalación de dependencias

```powershell
python -m venv venv
```

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

> **Por qué se llama directamente al Python de `venv` en vez de "activar"
> el entorno.** Lo habitual es ejecutar `.\venv\Scripts\Activate.ps1`,
> pero Windows trae deshabilitada la ejecución de scripts
> (`Restricted`) y ese comando falla con un error de permisos. Llamando a
> `.\venv\Scripts\python.exe` se usa exactamente el mismo entorno sin
> depender de esa configuración, así que funciona en cualquier equipo.
>
> Si de todos modos se prefiere activarlo, antes hay que permitir los
> scripts en esa ventana:
>
> ```powershell
> Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
> ```

### 2.4 Crear las tablas y los datos iniciales

```powershell
.\venv\Scripts\python.exe manage.py migrate
```

```powershell
.\venv\Scripts\python.exe manage.py cargar_datos_iniciales
```

El comando deja cargadas las 5 categorías, 36 artículos, los 4 servicios
veterinarios y un usuario de prueba por cada rol, y además pone la imagen
de cada artículo: usa las **fotografías de la carpeta
`ImagenesProyecto/`** si está en su sitio, y si no las dibuja con figuras
y colores, para que el catálogo nunca se quede sin imágenes.

Se puede ejecutar varias veces sin duplicar nada. Con `--sin-imagenes` se
salta ese paso, y con `--reiniciar` borra antes los artículos, las
categorías y los servicios; si ya hay pedidos o citas que los usan, avisa
y no borra nada, porque eso dejaría esos registros incompletos.

Las imágenes también se pueden volver a generar por su cuenta:

```powershell
.\venv\Scripts\python.exe manage.py generar_imagenes --rehacer
```

### Poner fotografías reales

Si se tienen fotos de los productos, se dejan todas en una carpeta y se
importan de una sola vez:

```powershell
.\venv\Scripts\python.exe manage.py importar_imagenes fotos --forzar
```

Para saber qué nombre debe llevar cada archivo:

```powershell
.\venv\Scripts\python.exe manage.py importar_imagenes --listar
```

El comando reconoce el archivo por el nombre del artículo
(`pelota-de-hule-resistente.jpg`), por su número (`12.jpg`), por
parecido (`pelota de hule.jpg`) o por categoría (`juguetes.jpg`, que se
asigna a todos los artículos de esa categoría). Las fotos se recortan al
mismo tamaño sobre fondo blanco para que el catálogo se vea parejo, y
los archivos que no encajan con ningún artículo se reportan al final.

### 2.5 Arrancar el servidor

```powershell
.\venv\Scripts\python.exe manage.py runserver
```

El sistema queda en <http://127.0.0.1:8000/>.

---

## 3. Usuarios de prueba

Los crea `.\venv\Scripts\python.exe manage.py cargar_datos_iniciales`. **Todos usan la misma
contraseña: `Mascota2026`.**

| Rol | Correo | Pantalla a la que entra |
|---|---|---|
| Cliente | `cliente@petshop.com` | Catálogo |
| Administrador | `admin@petshop.com` | Inventario |
| Empleado | `empleado@petshop.com` | Panel de pedidos |
| Repartidor | `repartidor@petshop.com` | Mis entregas |
| Soporte | `soporte@petshop.com` | Bandeja de tickets |
| Veterinario | `veterinario@petshop.com` | Agenda veterinaria |

Para entrar al admin de Django hace falta un superusuario:

```powershell
.\venv\Scripts\python.exe manage.py createsuperuser
```

---

## 4. Módulos del sistema

| App | Responsabilidad | Requisitos | Estado |
|---|---|---|---|
| `usuarios` | Registro, sesiones, perfil, direcciones, cuentas y roles | RF-01 a RF-04 | Completo |
| `catalogo` | Artículos, categorías, stock, búsqueda y filtros | RF-05 a RF-08 | Completo |
| `pedidos` | Carrito, pago, pedidos, entregas y seguimiento | RF-09 a RF-13 | Completo |
| `soporte` | Tickets de ayuda y devoluciones | RF-14 | Completo |
| `reportes` | Reportes de inventario, ventas y entregas | RF-15 | Completo |
| `veterinaria` | Mascotas, servicios, citas y diagnósticos | RF-16 | Completo |

---

## 5. Relación entre requisitos, vistas y pruebas

| Requisito | App | Vistas | Pruebas |
|---|---|---|---|
| RF-01 Registro de clientes | `usuarios` | `registro` | `RegistroClienteTests` |
| RF-02 Inicio y cierre de sesión | `usuarios` | `InicioSesionView`, `CierreSesionView`, `inicio` | `InicioSesionTests` |
| RF-03 Perfil y direcciones | `usuarios` | `perfil`, `direccion_nueva`, `direccion_editar`, `direccion_eliminar` | `PerfilDireccionesTests` |
| RF-04 Cuentas y roles | `usuarios` | `lista_usuarios`, `usuario_nuevo`, `usuario_cambiar_estado` | `CuentasYRolesTests` |
| RF-05 Alta, modificación y baja de artículos | `catalogo` | `producto_nuevo`, `producto_editar`, `producto_cambiar_estado` | `AltaArticuloTests` |
| RF-06 Categorización y catálogo inicial | `catalogo` | comando `cargar_datos_iniciales` | `DatosInicialesTests` |
| RF-07 Stock y alertas de stock mínimo | `catalogo` | `inventario` | `InventarioTests` |
| RF-08 Búsqueda, filtros y paginación | `catalogo` | `lista`, `detalle` | `CatalogoTests` |
| RF-09 Carrito | `pedidos` | `carrito`, `agregar_al_carrito`, `actualizar_item`, `eliminar_item` | `CarritoTests` |
| RF-10 Pago y orden de compra | `pedidos` | `confirmar_compra`, `crear_pedido`, `confirmacion` | `ConfirmarCompraTests` |
| RF-11 Gestión de pedidos | `pedidos` | `panel`, `detalle_pedido`, `asignar_repartidor`, `cambiar_estado` | `AccesoAPedidosTests`, `TransicionesEstadoTests` |
| RF-12 Entregas | `pedidos` | `mis_entregas`, `confirmar_entrega` | `AccesoAPedidosTests` |
| RF-13 Seguimiento | `pedidos` | `mis_pedidos`, `detalle_mi_pedido`, `cancelar_pedido` | `AccesoAPedidosTests`, `TransicionesEstadoTests` |
| RNF-03 Acceso por rol | `usuarios`, `pedidos` | `rol_requerido`, `RolRequeridoMixin`, página 403, `ver_receta` | `AccesoPorRolTests`, `RecetaTests` |
| RF-14 Tickets y devoluciones | `soporte` | `ayuda`, `mi_ticket`, `bandeja`, `atender_ticket`, `aprobar_devolucion` | `TicketClienteTests`, `TicketSoporteTests`, `DevolucionTests` |
| RF-15 Reportes y CSV | `reportes` | `panel`, `descargar_csv` | `ReportesTests` |
| RF-16 Servicio veterinario | `veterinaria` | `inicio`, `agendar`, `crear_cita`, `agenda`, `registrar_diagnostico`, `servicios` | `AgendarCitaTests`, `AgendaVeterinarioTests`, `MascotaTests`, `ServiciosTests`, `HorarioTests` |

Para ejecutar todas las pruebas:

```powershell
.\venv\Scripts\python.exe manage.py test
```

Resultado actual: **156 pruebas, todas en verde.**

### Revisión de la matriz de acceso

La tabla de 12 funciones por 6 roles del diseño está escrita como dato en
`petshop/tests_matriz_acceso.py`, y la prueba recorre todas sus celdas:

```powershell
.\venv\Scripts\python.exe manage.py test petshop.tests_matriz_acceso
```

Comprueba **150 combinaciones de función y rol**: las 72 de la tabla
(sobre 18 pantallas) y otras 78 de las 13 acciones que solo responden a
POST, como asignar repartidor o autorizar una devolución. De cada una
verifica que el rol con permiso entre, que el rol sin permiso reciba la
página «Acceso denegado» y que un visitante sin sesión vaya a parar al
inicio de sesión. Si alguien cambia un permiso por error, la prueba dice
qué función, qué rol y qué pantalla fallaron.

### Revisión del diseño responsivo

El RNF-02 pide que el sistema se vea bien desde 360 px. La revisión está
en `petshop/tests_responsivo.py`:

```powershell
.\venv\Scripts\python.exe manage.py test petshop.tests_responsivo
```

Abre las 22 pantallas con el rol que les toca y revisa el HTML que de
verdad se sirve, buscando lo que rompe el acomodo en un celular: tablas
fuera de un contenedor con desplazamiento, anchos fijos en pixeles
mayores que la pantalla, imágenes sin límite de ancho, palabras
larguísimas en el texto visible y la falta de la etiqueta `viewport`.
También comprueba que en el panel interno el menú lateral siga siendo
alcanzable con el botón que abre el panel deslizable.

No sustituye a mirar las pantallas en un celular, pero atrapa los
descuidos que se cuelan al agregar una pantalla nueva.

### Revisión rápida del sistema

Las pruebas corren contra una base de datos temporal, así que no dicen
nada del estado real de la instalación. Para eso está este comando, que
revisa la base de datos verdadera:

```powershell
.\venv\Scripts\python.exe manage.py revisar_sistema
```

Comprueba el entorno, la conexión con MariaDB, las migraciones
pendientes, los datos cargados, que las pantallas de los seis roles
respondan y que el control de acceso niegue lo que debe negar. Termina
con un resumen y, si algo falla, dice qué comando lo corrige. Con
`--breve` muestra solo el resultado final.

---

## 6. Pantallas construidas

### Tienda

| Pantalla | Dirección | Rol |
|---|---|---|
| P-01 Registro | `/cuenta/registro/` | Visitante |
| P-01 Inicio de sesión | `/cuenta/entrar/` | Visitante |
| P-02 Mi cuenta (perfil y direcciones) | `/mi-cuenta/` | Todos (direcciones solo Cliente) |
| P-03 Catálogo con filtros y paginación | `/` | Todos |
| P-04 Detalle de producto | `/producto/<id>/` | Todos |
| Sobre PetShop (bienvenida, servicios, misión y visión, contacto) | `/sobre/` | Todos, sin iniciar sesión |
| P-05 Carrito | `/carrito/` | Cliente |
| P-06 Confirmar compra | `/confirmar-compra/` | Cliente |
| P-06 Confirmación con folio | `/pedido/<id>/confirmacion/` | Cliente |
| P-07 Mis pedidos | `/mis-pedidos/` | Cliente |
| P-07 Detalle y seguimiento | `/mis-pedidos/<id>/` | Cliente |
| P-09 Ayuda y mis tickets | `/ayuda/` | Cliente |
| P-09 Conversación del ticket | `/ayuda/<id>/` | Cliente |
| P-08 Servicio veterinario | `/veterinaria/` | Cliente |
| P-08 Agendar cita | `/veterinaria/agendar/` | Cliente |

### Panel interno

| Pantalla | Dirección | Rol |
|---|---|---|
| P-10 Inventario y alertas de stock | `/panel/inventario/` | Administrador y Empleado |
| Alta y edición de artículos | `/panel/inventario/nuevo/`, `/panel/inventario/<id>/editar/` | Administrador |
| Baja y reactivación de artículos | `/panel/inventario/<id>/estado/` | Administrador |
| P-11 Panel de pedidos | `/panel/pedidos/` | Empleado |
| P-11 Detalle del pedido | `/panel/pedidos/<id>/` | Empleado |
| P-12 Mis entregas | `/panel/entregas/` | Repartidor |
| P-13 Bandeja de tickets | `/panel/tickets/` | Soporte |
| P-13 Atender un ticket | `/panel/tickets/<id>/` | Soporte |
| P-14 Usuarios y roles | `/panel/usuarios/` | Administrador |
| P-15 Reportes y exportación CSV | `/panel/reportes/` | Administrador |
| P-16 Agenda veterinaria | `/panel/agenda/` | Veterinario |
| P-16 Servicios veterinarios | `/panel/servicios/` | Administrador |
| Alta de cuentas de personal | `/panel/usuarios/nuevo/` | Administrador |
| Activar y desactivar cuentas | `/panel/usuarios/<id>/estado/` | Administrador |
| Acceso denegado (403) | — | Todos |

---

## 7. Decisiones tomadas

Puntos que el documento de diseño no especifica y que se resolvieron con la
opción más simple:

1. **Identidad del usuario.** El modelo `usuarios.Usuario` hereda de
   `AbstractUser`, quita los campos `username` y `email` y usa `correo`
   como `USERNAME_FIELD`. El nombre se guarda en `first_name` y
   `last_name`, tal como pide el modelo de datos ("nombre (first/last
   name)").
2. **Borrado de direcciones.** Eliminar una dirección es un borrado lógico
   (`activa = False`): deja de aparecer al elegir el envío, pero los
   pedidos ya realizados conservan el domicilio al que se enviaron.
3. **Perfil para todos los roles.** La pantalla "Mi cuenta" está abierta a
   cualquier usuario con sesión, porque todos necesitan corregir su
   teléfono o su nombre. La sección de direcciones solo se muestra al
   Cliente, que es quien compra (matriz de acceso por rol).
4. **Pantalla principal por rol.** Tras iniciar sesión, todos pasan por
   `/cuenta/inicio/`, que reenvía a la pantalla del rol:
   Cliente → catálogo, Administrador → inventario, Empleado → panel de
   pedidos, Repartidor → mis entregas, Soporte → bandeja de tickets,
   Veterinario → agenda.
5. **Cierre de sesión por POST.** Django 5 exige POST para cerrar sesión,
   así que el botón "Cerrar sesión" es un formulario con token CSRF.
6. **Una sola plantilla base.** `templates/base.html` decide sola si dibuja
   la barra de la tienda o el panel interno con menú lateral, según el rol
   del usuario conectado.
7. **Contraseñas.** Mínimo 8 caracteres, con los cuatro validadores de
   Django activos; se guardan siempre con hash (PBKDF2).
8. **Sesión.** Caduca tras 2 horas de inactividad.
9. **Nombres de tablas.** Todos los modelos declaran `db_table` en
   minúsculas y en singular (`usuario`, `direccion`, `categoria`,
   `producto`, `servicio_veterinario`) para que las tablas se vean así en
   MariaDB.
10. **Teléfono y código postal.** Se validan con expresiones regulares:
    teléfono de 10 a 15 dígitos y código postal de 5 dígitos.
11. **El Administrador no puede desactivarse a sí mismo**, para que no se
    quede fuera del sistema por accidente.
12. **Baja de artículos reversible.** Dar de baja pone `activo = False`, y
    desde la misma pantalla se puede volver a dar de alta. El artículo
    nunca se borra, porque puede estar en pedidos anteriores.
13. **Nombre de artículo único.** No se permiten dos artículos con el mismo
    nombre, para no confundir al cliente ni al inventario.
14. **Imágenes dibujadas, no descargadas.** El comando `generar_imagenes`
    dibuja la imagen de cada artículo con Pillow, a partir de figuras
    sencillas y de los colores de su categoría. No se descarga nada de
    internet: así el proyecto no depende de archivos ajenos ni usa
    fotografías con derechos de autor de terceros, y cualquiera puede
    regenerarlas con un comando. El campo sigue siendo opcional: si un
    artículo se queda sin imagen, la tarjeta muestra un icono en su
    lugar. Para sustituirlas por fotografías reales está el comando
    `importar_imagenes`, que las toma de una carpeta y las reescala al
    tamaño del catálogo.
15. **Formato del precio.** El formato regional de Django para español
    escribe `$1.150,00`; en México se escribe `$1,150.00`. Por eso existe el
    filtro `pesos` (`catalogo/templatetags/formato_moneda.py`), que usan
    todas las pantallas que muestran dinero.
16. **Filtros del inventario.** Además del buscador y la categoría que pide
    el diseño, la tabla tiene un filtro por estado (a la venta, dados de
    baja, en alerta) para localizar rápido lo que hay que resurtir.
17. **Servicios veterinarios adelantados.** El modelo
    `ServicioVeterinario` ya existe porque `cargar_datos_iniciales` tiene
    que registrar los 4 servicios; las mascotas y las citas se construyen
    con el resto del módulo de veterinaria.
18. **Carrito guardado en la base de datos.** El carrito es del cliente, no
    de la sesión del navegador: si cierra sesión y vuelve, sus artículos
    siguen ahí. Un mismo artículo nunca se repite en dos renglones, se
    suma a la cantidad.
19. **El carrito no deja pasar del stock.** Al agregar o cambiar cantidades
    se compara contra las existencias, y al confirmar la compra se vuelven
    a revisar dentro de la transacción, con `select_for_update`, para que
    dos compras al mismo tiempo no dejen el stock en negativo.
20. **Folio.** `PED-AAAAMMDD-0001`, con un consecutivo por día que se
    calcula dentro de la transacción que crea el pedido.
21. **Pago simulado.** No hay pasarela real. Con tarjeta o transferencia el
    pago queda como "Pagado"; contra entrega queda "Pendiente" y pasa a
    "Pagado" cuando el repartidor confirma la entrega.
22. **Transiciones de estado.** Viven en el diccionario
    `Pedido.TRANSICIONES` y las aplica `Pedido.cambiar_estado(nuevo,
    usuario)`, que valida el cambio, lo guarda en `HistorialEstado` con su
    fecha y hora, y repone el stock cuando el pedido se cancela. Una
    transición no permitida lanza `ValidationError` y no cambia nada.
23. **"En camino" se alcanza asignando repartidor.** No aparece como botón
    suelto de cambio de estado, porque el diseño dice que ese paso lo
    dispara la asignación del repartidor (RF-11).
24. **Las recetas no son archivos públicos.** No se enlaza el archivo de
    `media/` directamente: se sirven por la vista `ver_receta`, que deja
    pasar al dueño del pedido y al personal autorizado (Empleado,
    Administrador y Soporte) y responde 403 a cualquier otro (RNF-03).
25. **Dirección y pago preseleccionados.** Al confirmar la compra vienen
    marcadas la primera dirección y el pago con tarjeta, para que la
    compra se cierre en menos pasos (RNF-01).
26. **Cancelación.** El cliente puede cancelar mientras el pedido está en
    preparación; a partir de "En camino" ya no, porque el pedido salió.
27. **Tickets como conversación.** El ticket guarda la descripción inicial
    y los mensajes van en `RespuestaTicket`, con el autor de cada uno. Así
    tanto el cliente como Soporte pueden escribir y se ve quién dijo qué.
28. **El ticket se mueve solo a "En atención".** Cuando Soporte manda su
    primera respuesta, el ticket deja de estar "Abierto", para que el
    resto del equipo sepa que alguien ya lo tomó.
29. **Devolución ligada al pedido.** Un ticket de tipo devolución obliga a
    elegir el pedido. Al autorizarla, el cambio del pedido pasa por el
    mismo `cambiar_estado()` de siempre, así que respeta las transiciones
    y queda registrado en el historial con quién lo autorizó.
30. **Qué cuenta como ingreso.** Los reportes suman todos los pedidos del
    periodo menos los cancelados y los devueltos, y muestran aparte cuánto
    se perdió por esos dos motivos.
31. **El inventario no depende del rango de fechas.** Es una foto de las
    existencias de hoy; los otros tres reportes sí filtran por periodo.
32. **Rango de fechas sin `CONVERT_TZ`.** Las fechas se convierten a
    instantes en Python en vez de usar el filtro `__date`, porque ese
    filtro exige que MySQL tenga cargadas sus tablas de zonas horarias y
    así el reporte funciona en cualquier instalación.
33. **Comando de revisión.** `revisar_sistema` comprueba la instalación
    real (base de datos, datos cargados, pantallas y accesos), que es
    algo que las pruebas no ven porque trabajan sobre una base
    temporal. Solo hace lecturas: no crea ni modifica nada.
34. **CSV con marca BOM.** Los archivos llevan la marca BOM al principio
    para que Excel en Windows muestre bien los acentos y las eñes. El
    `charset` de la respuesta se declara como `utf-8`, no como
    `utf-8-sig`: si se declarara así, Django le pondría la marca a cada
    renglón y Excel mostraría un carácter raro en cada fila.
35. **Dos conectores de MariaDB.** `petshop/__init__.py` intenta cargar
    `mysqlclient`, que es el que recomienda Django, y si el sistema no lo
    deja (el Control inteligente de aplicaciones de Windows bloquea su
    archivo compilado `_mysql.pyd`) usa `PyMySQL`, que está escrito solo
    en Python y no lleva binarios. El proyecto funciona igual con
    cualquiera de los dos.
36. **Página «Sobre PetShop».** Es una página institucional, no una
    función del negocio, así que no pertenece a ninguno de los seis
    módulos: su vista vive en `petshop/vistas.py` y su ruta en
    `petshop/urls.py`. Es pública y se llega a ella desde el pie de
    página.
37. **Fotografías de los productos.** Las 36 fotos las consiguió el
    equipo y viven en `ImagenesProyecto/`. Se meten al catálogo con
    `importar_imagenes`, que las reconoce aunque el nombre del archivo
    venga abreviado o pegado (`CroquetasGatoAdultoSalmon3Kg.webp`),
    acepta webp y avif, y las deja todas de 800x640 sobre fondo blanco
    para que el catálogo se vea parejo. La carpeta de origen no se
    versiona: lo que cuenta es lo que queda en `media/`.
38. **La dirección de la tienda es ficticia.** PetShop no existe, así que
    la dirección de la Ciudad de México que aparece en «Sobre PetShop»
    es inventada, igual que el número de WhatsApp.
39. **Las fotografías viajan con el proyecto.** `ImagenesProyecto/` sí se
    versiona, para que quien reciba el proyecto obtenga el catálogo con
    las fotos reales y no con los dibujos. Si esa carpeta falta, la carga
    inicial dibuja las imágenes y el sistema funciona igual.
40. **Reiniciar los datos no borra lo vendido.** `cargar_datos_iniciales
    --reiniciar` se niega a borrar artículos o servicios que ya aparecen
    en un pedido o en una cita, porque dejaría esos registros
    incompletos. En vez de fallar con un error técnico, explica qué pasó
    y qué hacer.
41. **El sistema asigna al veterinario.** El cliente elige mascota,
    servicio, día y horario, tal como pide el requisito; quién lo atiende
    lo decide el sistema, tomando al primer veterinario libre en ese
    bloque. Por eso un horario se ofrece mientras quede al menos un
    veterinario disponible.
42. **Un horario cancelado vuelve a quedar libre.** El modelo de datos
    pide `único (veterinario, fecha_hora)`, pero al pie de la letra eso
    también impediría volver a tomar el bloque de una cita cancelada. La
    restricción se aplica sobre el campo `horario_ocupado`, que es una
    copia de `fecha_hora` mientras la cita sigue agendada y queda en nulo
    al cancelarla; MariaDB admite varios nulos en un índice único, así
    que la regla se cumple sin bloquear el horario liberado.
43. **Doble comprobación al agendar.** La cuadrícula ya marca los bloques
    ocupados, pero al confirmar se vuelve a revisar dentro de una
    transacción, porque entre que el cliente vio los horarios y confirmó
    pudo entrar otra cita. Si aun así dos confirmaciones coinciden, la
    restricción de la base de datos lo impide y el cliente recibe un
    aviso para elegir otro horario.
44. **Mascotas y servicios no se borran.** Igual que los artículos: dar de
    baja pone `activa`/`activo` en falso, porque sus citas anteriores
    tienen que conservar el diagnóstico. Al dar de baja una mascota se
    cancelan sus citas pendientes.

---

## 8. Estructura de carpetas

```
Proyecto.AyDdS/
├── petshop/              Configuración del proyecto (settings, urls, errores)
├── usuarios/             Módulo de usuarios (RF-01 a RF-04)
├── catalogo/             Módulo de catálogo (RF-05 a RF-08)
│   ├── management/       Comando cargar_datos_iniciales
│   └── templatetags/     Filtro de formato de pesos
├── pedidos/              Módulo de pedidos (RF-09 a RF-13)
├── soporte/              Módulo de soporte (RF-14)
├── reportes/             Módulo de reportes (RF-15)
├── veterinaria/          Módulo de veterinaria (RF-16)
├── templates/            Plantillas compartidas (base, 403, 404, parciales)
├── static/               CSS y JavaScript propios
├── media/                Imágenes de productos y recetas (no se versiona;
│                         las de los productos se regeneran con un comando)
├── .env                  Credenciales locales (no se versiona)
├── .env.example          Plantilla de credenciales
├── requirements.txt      Dependencias
└── manage.py
```
