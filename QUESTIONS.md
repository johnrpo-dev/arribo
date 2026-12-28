# Preguntas para el dueño

Aquí se anota toda regla de negocio que no esté en `CLAUDE.md` ni en `docs/arquitectura.md`.
Quien la encuentre no la inventa: la anota, sigue con lo que no dependa de ella y lo informa.

Formato: fecha, tarea, pregunta, qué se asumió mientras tanto (si se asumió algo) y qué cambia según la respuesta.

## Abiertas

### Plantilla de la orden de facturación (22/12/2026)

- **2026-12-22. Decisión del dueño.** Todas las órdenes salen de una sola plantilla con el logo de la empresa.
- **2026-12-22. ¿Quién hace la factura electrónica?** El dueño habla de «la factura» de Arribo. Asumido: la
  orden es un soporte y la factura válida ante la DIAN se sigue haciendo en el programa de facturación
  (fuera de alcance aquí), así que la orden lo dice al pie. Ese programa tiene su propio formato: el logo
  se pone también allá. Falta saber qué programa usan.

### Revisión general del panel (22/12/2026)

- **2026-12-22. ¿Se rechazan los PIN fáciles?** RESPONDIDA el 22/12/2026: sí. Al crear o cambiar el
  PIN no se aceptan dígitos iguales (000000) ni seguidos (123456, 654321). Quien ya tuviera uno así
  sigue entrando hasta que se lo cambien.
- **2026-12-22. ¿La oficina puede marcar En camino, Recogido o Entregado por el conductor?** (Se quedó
  sin celular, por ejemplo.) La operación existe (`cambiar_estado`), pero no tiene botón. Falta decidir
  si se permite y si exige motivo o fotos.
- **2026-12-22. Resolver una novedad y cancelar.** Asumido: lo hacen logística y el administrador
  desde la solicitud. Seguir con el servicio o pasarlo a otro conductor no pide motivo; cancelar sí.
  Al cancelar una ida, su regreso sigue abierto y se avisa.

### Cédula o NIT del cliente (22/12/2026)

- **2026-12-22. Decisión del dueño.** Los clientes se guardan por cédula o NIT, no por teléfono. Si
  un cliente nuevo no la da en la llamada, la solicitud queda en borrador y no se asigna hasta
  escribirla. Un NIT es un solo cliente, con varios teléfonos, aunque tenga varias sedes.
- **2026-12-22. El teléfono.** Asumido: sigue siendo obligatorio en un cliente nuevo (para devolver
  la llamada) y ayuda a encontrar al que no da la cédula, pero no elige solo: muestra los clientes
  con ese número y quien atiende confirma. Dos clientes pueden tener el mismo teléfono.
- **2026-12-22. Qué se acepta.** Asumido: de 5 a 10 dígitos, con o sin puntos. El dígito de
  verificación es opcional y, si se escribe, se comprueba. No se aceptan pasaportes ni documentos con
  letras; si hay clientes extranjeros sin cédula, falta definir cómo se guardan.
- **2026-12-22. Clientes de antes.** Los guardados sin cédula o NIT se conservan; se les pide la
  próxima vez que llamen o paguen. Lo que ya está abierto o en curso no se interrumpe.

### Versiones de la app (22/12/2026)

- **2026-12-22. ¿Una versión vieja de la app debe dejar de funcionar?** Asumido: no. La app avisa que
  hay una nueva y ofrece descargarla, pero sigue funcionando, para no dejar a un conductor sin
  trabajar en carretera. Si el dueño quiere obligar a actualizar, falta definir desde qué versión y
  qué pasa con los cambios sin enviar.
- **2026-12-22. Registro ante Google (lo hace el dueño).** Google anunció que en 2027 extenderá a
  todo el mundo la verificación de quien reparte apps fuera de la tienda. Falta confirmar la fecha
  para Colombia y crear la cuenta antes de repartir la app (`docs/despliegue.md`, sección 4).

### Servicios iniciados sin finalizar (26/11/2026)

- **2026-11-26. Decisión del dueño.** Un conductor puede tener varios servicios asignados, pero los
  que ha iniciado y no ha finalizado no pueden pasar de la capacidad de la grúa: con un puesto, si
  uno está En camino o Recogido, no marca En camino otro hasta entregar el primero; con dos, puede
  tener dos iniciados. Mensaje: "Tiene un servicio iniciado y no se ha finalizado. Debe terminarlo
  para tomar el siguiente.", con los servicios que faltan (placa, VIN o "bodega X", y su estado).
  Regla en `nucleo/capacidad.py` (`verificar_inicio`) y `nucleo/estados.py` (`en_curso`).
- **2026-12-22. Decisión del dueño: orden de entrega.** Con grúa de un puesto no cambia nada: con un
  servicio iniciado no se toma otro. Con dos vehículos montados en una grúa de dos puestos se puede
  entregar cualquiera primero; "Ahora" y "Después" solo ordenan la lista de la app, no bloquean.
- **2026-11-26. Cómo se cuenta.** Asumido: por conductor (todos sus otros servicios, en cualquier
  grúa), con la capacidad de la grúa guardada en el servicio que se inicia. Cuenta como iniciado
  En camino, Recogido y una Novedad abierta desde uno de ellos; una Novedad desde Asignado no. Solo
  se revisa al marcar En camino; la regla de Recogido (vehículos montados) sigue igual.
- **2026-11-26. Desde la app, sin rechazar.** Asumido: la app bloquea antes (también sin señal) y el
  panel no deja marcarlo; si un En camino llega igual de la app (celular desactualizado), se aplica,
  queda marcado `inicio_excedido` y abre la alerta "Servicio iniciado sin finalizar el anterior". El
  panel no tiene hoy un botón para marcar En camino en nombre del conductor: la operación
  `cambiar_estado` lanza `InicioExcedido` con el mensaje para cuando exista.
- **2026-11-26. Novedad desde En camino.** Mientras logística no la resuelva, ese servicio sigue
  ocupando el puesto y el conductor no puede iniciar otro (con grúa de un puesto). Si se prefiere
  que una novedad libere el puesto, cambia solo `en_curso` y los casos de `docs/casos-reglas.json`.
- **2026-11-26. Textos de la app.** Asumido: título "Servicio sin finalizar" (o "Servicios sin
  finalizar"), el mensaje del dueño y debajo "Falta terminar:" con cada servicio y su estado. Con
  grúa de dos puestos: "La grúa tiene 2 puestos y ya tiene 2 servicios iniciados sin finalizar.
  Termine uno para tomar el siguiente."

### Servicio activo en la app (26/11/2026)

- **2026-11-26. ¿Cuál es el servicio "Ahora" del conductor?** Asumido: en el orden de la lista
  (el de la ronda), el primero En camino o Recogido; si no hay, el primer Asignado que no espere su
  ida. Nunca uno con novedad. Si hay dos en curso (por ejemplo, uno Recogido y otro En camino), el
  activo es el que va primero en la ronda, no necesariamente el que lleva montado. Si se prefiere
  otro criterio, cambia solo `conductor/lib/asignaciones/servicio_activo.dart` y su prueba.

### ¿Lleva IVA? (24/11/2026)

- **2026-11-24. ¿Dónde se pregunta?** Asumido: en los dos lugares donde se fija el total a
  facturar: al armar la relación (vale para todas sus líneas y queda guardado en ella) y al facturar
  una línea suelta. No hay respuesta por defecto: si no se elige, no se arma ni se factura. Si cada
  cliente siempre lleva o siempre no lleva, se podría guardar en el cliente y traerlo marcado.
- **2026-11-24. Cambiar la respuesta de una relación ya armada.** Asumido: no se cambia; se descarta
  la relación (con motivo) y se vuelve a armar. Las relaciones armadas antes de este cambio siguen
  con el IVA que tenían.
- **2026-11-24. La línea suelta no guarda la respuesta.** La línea facturada guarda el número de
  factura, no si llevó IVA ni el total. Si hace falta saberlo después (por ejemplo, para conciliar
  el pago), hay que guardarlo en la línea.

### Número de bodega (24/11/2026)

- **2026-11-24. ¿El número de bodega es único?** Asumido: no. Dos concesionarios (o dos bodegas)
  pueden usar el mismo número, así que no sirve para reconocer un vehículo ya guardado: eso lo
  siguen haciendo la placa y el VIN. Si en la práctica es único por cliente, se puede agregar.
- **2026-11-24. ¿Cómo se escribe?** Asumido: de 1 a 20 letras, dígitos o guiones; se guarda en
  mayúsculas y sin espacios ("b 77-31" queda "B77-31"). Cambia si traen otros símbolos.
- **2026-11-24. ¿Un desvare puede ir solo con número de bodega?** Asumido: no; el desvare sigue
  exigiendo la placa (regla ya escrita en `CLAUDE.md`).
- **2026-11-24. ¿Quién lo escribe?** Asumido: la oficina, al registrar la solicitud. El conductor
  lo ve en la app, pero al recoger solo puede digitar la placa o el VIN.
- **2026-11-24. Un vehículo ya guardado que vuelve con otro número de bodega.** Asumido: si el
  vehículo (reconocido por placa o VIN) no tenía número de bodega, se le guarda; si ya tenía otro,
  no se cambia (igual que marca, línea y color). Si cambia de bodega en cada visita, habría que
  guardarlo en el servicio y no en el vehículo.
- **2026-11-24. Columna nueva en el Excel/CSV de la relación.** "Número de bodega" va después de
  "VIN": si alguien tiene una plantilla de Excel que lee las columnas por posición, se corren una.

### Orden de facturación (1a-19b, borrador hecho; `docs/propuesta-orden-facturacion.md`)

- **2026-11-21, 1a-19b. ¿Quién factura?** El dueño lo confirma después ("por ahora hagamos un
  borrador"). Mientras tanto la orden sirve para los dos casos: se ve en Arribo (rol de facturación)
  y se imprime o guarda en PDF para alguien de afuera.
- **2026-11-21, 1a-19b. ¿Qué programa de facturación usan?** Sin información todavía. Sin él no se
  hace la parte B (archivo en el formato de importación del programa).
- **2026-11-21, 1a-19b. ¿Qué datos de la empresa van en el encabezado?** Asumido: nombre o razón
  social, NIT, dirección y teléfono, editables en Configuración → Facturación (vacíos hasta que el
  dueño los escriba; la orden dice "Datos de la empresa sin configurar"). Logo, después si se pide.
- **2026-11-21, 1a-19b. Cómo se redondea el IVA.** Asumido: 19 % sobre el subtotal de lo que se
  factura junto, redondeado al peso (la mitad hacia arriba). Si el programa de facturación lo
  calcula renglón por renglón, el total puede diferir en algún peso y Arribo no dejaría registrar
  la factura: en ese caso se cambia `nucleo/facturacion.liquidar` y su prueba.
- **2026-11-21, 1a-19b. Número de factura repetido y anulado.** Asumido: no se registra un número
  que ya tenga una línea facturada o pagada (sin importar mayúsculas); el de una factura anulada
  queda libre, para poder registrarla en la línea correcta si se puso en la equivocada.
- **2026-11-21, 1a-19b. Datos de facturación del cliente sin historial.** Se editan desde la
  relación de cobro y se guardan en el cliente, sin historial de cambios (el cliente aún no tiene
  historial ni pantalla propia en el panel). Una pantalla de Clientes (datos, teléfonos y tarifas)
  sería otra tarea.

- **2026-11-18, 1a-21. ¿Dónde quedan los respaldos y cuántos?** Asumido: uno diario de la base, en
  el mismo VPS (`/opt/arribo/respaldos`), y se guardan 14. Si el VPS se pierde, se pierden con él:
  la copia fuera del servidor y la restauración probada son de la fase 3. Mientras tanto, el dueño
  puede bajarlos de vez en cuando con `scp`. Cambia si quiere copia externa desde ya.

- **2026-11-18, 1a-20. ¿Quién figura como autor de lo que hace la demo?** Asumido: las
  asignaciones, la cancelación y los cobros de la demo quedan sin usuario del panel (como los
  cierres del sistema), y sus documentos los registra el usuario del primer conductor de demo. Así
  `demo_borrar` no toca ningún usuario real. Alternativa: un usuario de oficina propio de la demo.
- **2026-11-18, 1a-20. ¿Qué PIN tienen los conductores de demo?** Asumido: uno al azar que no se
  muestra (un PIN conocido sería una credencial escrita en el código). Para probar la app con un
  conductor de demo, se le pone un PIN desde Flota y personal.

- **2026-11-18, 1a-19. ¿Qué son los "servicios del día" en el panel del dueño?** Asumido: los de
  solicitudes abiertas cuya fecha cae en el día (o el periodo elegido), en hora de Colombia: la
  hora programada (en un regreso, la fecha de regreso) o, si es inmediato, el día en que se
  registró. Se muestran en su estado actual. Alternativa: contar lo que pasó ese día (por ejemplo,
  entregados ese día aunque se registraran antes).
- **2026-11-18, 1a-19. Las no concretadas y lo pendiente de cobro, ¿de qué periodo?** Asumido: las
  no concretadas, por el día en que se registró la llamada. Lo pendiente de cobro es lo de hoy, sin
  importar el periodo (por facturar más facturado sin pagar; las sin valor se cuentan aparte).

- **2026-11-18, 1a-18. ¿Las alertas por umbral se cierran solas?** Asumido: sí. Sin asignar,
  Recogido sin Entregado y documento por vencer se cierran cuando la condición deja de cumplirse
  (se asigna, se entrega, se registra el documento nuevo); el tablero no ofrece "Marcar resuelta"
  porque volverían a abrirse en la siguiente revisión. Las de sincronización (conflicto, capacidad,
  evento rechazado, placa o VIN) siguen resolviéndose a mano.
- **2026-11-18, 1a-18. ¿Desde cuándo cuenta "sin asignar" de un inmediato?** Asumido: desde que se
  registró la solicitud, igual que la espera que ya mostraba el tablero. Un borrador no alerta.
- **2026-11-18, 1a-18. ¿Un documento vencido también alerta?** Asumido: sí, en la misma alerta
  "Documento por vencer o vencido" (el vencido bloquea asignaciones, es lo más urgente). Lo que
  falta no alerta: Flota y personal ya lo muestran como "Falta".
- **2026-11-18, 1a-18. Buscar por fecha, ¿qué fecha?** Asumido: la fecha en que se registró la
  solicitud, la programada o la de regreso, en hora de Colombia. Buscar por factura pide el número
  exacto.

- **2026-11-18, 1a-17. ¿Qué fecha cuenta para meter un servicio en una relación de cobro?**
  Asumido: la fecha (en hora de Colombia) en que se marcó Entregado, con la hora del celular si la
  mandó; un cancelado marcado cobrable usa la fecha en que nació su línea. Alternativa: la fecha de
  la solicitud o la programada. Si cambia, se cambia en `cobros/relaciones.py` y su prueba.
- **2026-11-18, 1a-17. ¿Quién arma y factura relaciones de cobro?** Asumido: facturación y
  administrador, y solo si su rol ve los valores (una relación es una cuenta con valores y total).
  Quien no los ve no entra (403). Las líneas sueltas siguen como en la 1a-16b.
- **2026-11-18, 1a-17. ¿Qué columnas lleva el archivo para el pagador?** Asumido: relación, pagador
  y su documento, factura, servicio, solicitud, número de caso (la referencia externa del servicio),
  fecha del servicio, tipo, placa, VIN, vehículo, origen, destino y valor, con una fila de total.
  CSV con punto y coma que abre Excel en español. Si una aseguradora pide otro formato, se agrega
  como otro exportador sin tocar lo demás.

- **2026-11-15, 1a-08h. Si la ida se cancela, ¿qué pasa con su regreso?** Decidido por el dueño: el
  regreso no avanza hasta que su ida esté entregada. Asumido mientras tanto: si la ida se cancela, el
  regreso no se cancela solo (nada en el sistema se cancela solo); queda bloqueado ("Espera la ida")
  hasta que logística lo cancele con su motivo. Alternativa: cancelarlo junto con la ida. Pregunta
  al dueño.

- **2026-11-15, 1a-08b. ¿Qué grúas se ofrecen al darle o cambiarle la grúa a un conductor?**
  Asumido: todas las grúas activas, también las fuera de servicio (marcadas así en la lista); las
  inactivas no se ofrecen. Una grúa que ya tiene otro conductor no se puede elegir: la pantalla dice
  quién la tiene y pide cambiársela primero. Si una grúa fuera de servicio no debe poder asignarse, se
  quita de la lista y se agrega la prueba.
- **2026-11-15, 1a-08b. ¿Se guarda historial de quién creó, desactivó o cambió de rol o de PIN a una
  persona?** La regla "historial de cambios por registro" no tiene todavía un patrón en la flota (solo
  la configuración y el cobro guardan historial). Asumido: no se creó un sistema nuevo; las
  asignaciones conductor–grúa sí quedan como historial (se cierran, no se borran). Si hace falta, se
  agrega un historial de personal como el de configuración (quién, cuándo, valor anterior).
- **2026-11-15, 1a-08b. ¿Quién puede cambiar la cuenta con acceso total (la del dueño)?** Asumido:
  desde la pantalla nadie le cambia el rol ni la desactiva, y solo su dueño le cambia la contraseña.
  Así un usuario con el rol administrador no puede tomar esa cuenta restableciéndole la contraseña.
  Esa cuenta se sigue administrando en `/admin/`.
- **2026-11-15, 1a-08c. ¿Al cambiar el celular de un conductor se cierran sus sesiones de la app?**
  Asumido: no. El celular solo sirve para entrar; con el cambio, desde su próximo ingreso entra con el
  nuevo y el mismo PIN. Su nombre de usuario interno (`conductor-<celular viejo>`) no cambia.
- **2026-11-15, 1a-08c. ¿Qué cuenta como "terminada" y "programada" en la lista de solicitudes?**
  Asumido: Terminadas = completadas, canceladas y no concretadas; Programadas = activas (borrador,
  abierta o en curso) con hora programada, de la más próxima a la más lejana. En el resumen de
  documentos de Flota y personal, el orden de gravedad es vencido, falta, por vencer, al día.

- **2026-11-12, 1a-02. ¿Se puede asignar un conductor a una grúa inactiva o fuera de servicio, o un
  conductor inactivo a una grúa?** Asumido: el modelo no lo bloquea; solo se impiden los traslapes.
  Si la respuesta es "no", se agrega la validación en la asignación y una prueba (y la tarea 1a-08 no
  ofrecería esos conductores como disponibles).
  **Aplicado en 1a-08 lo más conservador, del lado de los servicios** (`nucleo/disponibilidad.py`):
  un conductor inactivo, o cuya grúa vigente esté inactiva o fuera de servicio, no recibe
  servicios nuevos (ni al asignar ni al reasignar) y la lista lo muestra bloqueado con el motivo; lo
  que ya lleva en curso no se interrumpe. La asignación conductor–grúa en Flota sigue sin
  bloquearse. Si la respuesta es "sí se puede", se quitan esos motivos de `motivos_de_bloqueo`.
- **2026-11-12, 1a-02. ¿El motivo es obligatorio en una asignación temporal?** Asumido: es opcional
  en todas. Si es obligatorio, se agrega una restricción en la base (temporal ⇒ motivo no vacío) y su prueba.
- **2026-11-12, 1a-03. ¿Un convenio de tarifa se comparte entre varios clientes?** `docs/arquitectura.md`
  dice "Tarifa: cliente o convenio". Asumido: cada tarifa es de un cliente y el convenio es solo su
  descripción; una tarifa común a varios clientes se repite en cada uno. Si un convenio agrupa clientes,
  se crea un modelo Convenio y `tarifa_propuesta` lo consulta cuando el cliente no tiene tarifa propia.
- **2026-11-12, 1a-03. ¿El documento o NIT del cliente debe ser único?** **Respondida el
  2026-12-22: sí** (ver "Cédula o NIT del cliente"). Lo que se había asumido: no (es opcional y
  puede repetirse, por ejemplo sedes de un mismo concesionario registradas como clientes distintos).
  Si debe ser único, se normaliza (solo dígitos, sin dígito de verificación o con él) y se agrega la
  restricción en la base.
- **2026-11-12, 1a-04. ¿Qué datos son obligatorios para que una solicitud deje de ser borrador? En
  particular, ¿un desvare tiene destino?** Asumido: en el modelo, origen y destino pueden quedar
  vacíos (así se guarda un borrador incompleto); la base solo exige lo de los eventos (respuesta de
  regreso) y lo de no concretada. Los obligatorios del formulario los fijan las tareas 1a-06 y 1a-07;
  si un desvare no tiene destino, el formulario no lo pedirá en ese tipo.
  **Aplicado en 1a-06** (`nucleo/registro.py`, `faltantes_para_abrir`): para quedar abierta, una
  solicitud necesita solicitante, tipo, origen y al menos un vehículo; destino en traslado y evento,
  no en desvare. Sin solicitante ni tipo no se guarda ni como borrador (la base los exige). Sigue
  abierta hasta que el dueño la confirme; si cambia, se cambia esa función con su prueba.
- **2026-11-12, 1a-06. ¿Qué cuenta como "un vehículo" para salir de borrador?** Asumido: cualquier
  dato del vehículo (placa, VIN, marca, línea o color); la placa o el VIN no se exigen al registrar,
  sino al recoger (y en 1a-07 según la configuración). Así, un desvare sin placa puede quedar
  abierto y se bloquea al marcar Recogido. Si el desvare debe exigir placa ya al registrar, se agrega
  a `faltantes_para_abrir` con su prueba. (Desde la 1a-13b, con "placa/VIN al recoger", el
  conductor la digita al recoger en vez de quedar bloqueado.)
- **2026-11-12, 1a-06. ¿Un contacto nuevo queda ligado al cliente solicitante?** Asumido: no; el
  contacto se guarda sin cliente y se reutiliza si ya existe uno con el mismo nombre y teléfono.
  Si debe quedar ligado (por ejemplo, para sugerir los contactos del cliente), se asigna al crear.
- **2026-11-12, 1a-16a. ¿Cuánto se cobra un servicio cancelado que se marca cobrable (la grúa se
  desplazó y el vehículo no estaba)?** Asumido: nace igual que al entregar, con la tarifa vigente del
  pagador para ese tipo de servicio (o sin valor si no hay) y se ajusta a mano antes de facturar. Si
  hay un valor propio de "desplazamiento en falso", se agrega a la tarifa y `marcar_cobrable` lo
  propone en vez de la tarifa del servicio.
- **2026-11-12, 1a-16a. ¿Se puede marcar cobrable un servicio cancelado antes de asignarlo?**
  (ninguna grúa salió). Asumido: sí, el sistema no lo impide; quien lo marca decide. Si la respuesta
  es "no", `marcar_cobrable` exige que el servicio haya tenido conductor y se agrega su prueba.
- **2026-11-12, 1a-16a. ¿Quién deja una línea como "no cobrable" y desde qué estado** (por ejemplo,
  una garantía o una cortesía)? El modelo y la base admiten el estado, pero ninguna operación lo
  produce todavía. Asumido: nada hasta la 1a-16b. Según la respuesta, se agrega la operación (desde
  sin valor o por facturar, con motivo en el historial) y sus pruebas.
- **2026-11-12, 1a-16a. Si el pagador de la solicitud cambia después de entregado el servicio, ¿la
  línea cambia de pagador?** Asumido: no; la línea guarda el pagador que tenía la solicitud al
  quedar Entregado. Cambiarlo sería una operación nueva (antes de facturar, con historial).
- **2026-11-13, 1a-07. ¿La referencia externa de la aseguradora es una por vehículo o una por
  solicitud?** El modelo la tiene en el servicio (un número de caso por vehículo). Asumido: si el
  pagador (que por defecto es quien llama) es una aseguradora, cada vehículo necesita su referencia
  para salir de borrador; el servicio de regreso copia la de su ida. Si es una por solicitud, se
  pide una sola vez en el formulario y se copia a todos los servicios (cambia `faltantes_de`).
- **2026-11-13, 1a-07. ¿Cuándo se puede cerrar una solicitud como no concretada?** Asumido (lo más
  conservador): desde borrador o abierta, con motivo, solo si ningún servicio se asignó nunca (ni
  ahora ni antes: un servicio que se asignó y volvió a la cola o se canceló ya movió una grúa; esos
  se cancelan con motivo). Sus servicios no se cancelan, porque "no concretada" es distinto de
  "Cancelado": quedan pendientes de asignar pero no se pueden asignar, y las listas y alertas
  futuras deben ignorarlos. El detalle es opcional, también con el motivo "Otro". No se guarda
  quién la cerró (la solicitud aún no tiene historial). No se puede deshacer.
- **2026-11-13, 1a-07. ¿El regreso de un evento tiene una fecha por vehículo?** Asumido: no; la
  fecha de regreso es de la solicitud y vale para todos sus vehículos. El servicio no tiene origen
  ni destino propios: el de regreso va del destino al origen de la solicitud, y lo marca su enlace
  al de ida (`regreso_de`). Los regresos se crean una sola vez, cuando la solicitud queda abierta.
  Si cada vehículo vuelve en una fecha distinta, se agrega la fecha al servicio.
- **2026-11-13, 1a-07. ¿Quitar un vehículo de un borrador lo cancela?** Asumido: sí, porque nada
  se borra; el servicio queda Cancelado con el motivo "Se quitó el vehículo al completar el
  borrador" y se sigue viendo en el detalle. Si se prefiere que un servicio de borrador se pueda
  descartar sin dejar rastro, habría que permitir borrar solo en ese caso.
- **2026-11-13, 1a-07. ¿Qué cuenta como duplicado?** Asumido: el mismo vehículo (por placa o VIN)
  con un servicio no terminal en otra solicitud en borrador o abierta; las no concretadas no
  cuentan. Es solo una advertencia: el operador la confirma pulsando de nuevo Guardar.
- **2026-11-13, 1a-08. ¿Cómo se fija el orden de ronda?** Asumido (lo más simple consistente):
  cada servicio asignado o reasignado entra al final de la ronda de su conductor; el operador lo
  sube o lo baja un puesto. El puesto es único por conductor entre sus servicios no terminales
  (restricción en la base); al terminar o volver a la cola un servicio, su puesto queda libre y la
  ronda puede tener huecos hasta el siguiente movimiento (el orden relativo no cambia). No se
  ordena solo por hora programada ni por cercanía. Si el orden debe salir de la hora programada, o
  el operador debe digitar el puesto, cambia `nucleo/ronda.py`.
- **2026-11-13, 1a-08. ¿Reasignar exige motivo?** Asumido: no; la operación lo admite opcional y
  la pantalla lo pide como "Motivo del cambio (opcional)"; queda en el evento. Si es obligatorio,
  se exige en `operaciones.reasignar` con su prueba.
- **2026-11-13, 1a-08. ¿Se puede reasignar al mismo conductor?** Asumido: no (no tendría efecto
  y, desde En camino, lo devolvería a Asignado); `operaciones.reasignar` lo rechaza y la lista no
  ofrece al conductor actual.
- **2026-11-13, 1a-09. ¿Quién fija el PIN del conductor?** Asumido: el administrador, en el admin
  (Flota → Conductores → "Nuevo PIN de la app"); el conductor no lo cambia desde la app. Si debe
  elegirlo o cambiarlo él, se agrega a la API "cambiar PIN" (pidiendo el actual) con su prueba.
- **2026-11-13, 1a-09. ¿El token de la app vence?** Asumido: no; sirve hasta cerrar sesión, que lo
  revoquen en el admin o que el conductor vuelva a ingresar en el mismo celular. Si debe vencer (por
  ejemplo, tras 30 días sin uso), la regla usa el `ultimo_uso` que ya se guarda.
- **2026-11-13, 1a-09. ¿Cambiar el PIN cierra las sesiones abiertas del conductor?** Asumido: no;
  para cerrarlas se revocan sus tokens en el admin. Si sí, guardar un PIN nuevo en el admin revoca
  los tokens del conductor (y se agrega la prueba).
- **2026-11-13, 1a-09. ¿Desactivar a un conductor que tiene servicios en curso le corta la app?**
  Aplicado lo que pidió la tarea: sí, todo responde 401, también el envío de eventos de la 1a-10; lo
  que haga queda en la cola del celular hasta que lo reactiven, y logística resuelve esos servicios
  desde el panel. Choca con "lo que ya lleva en curso no se interrumpe" (1a-08, 1a-15). Si debe poder
  terminar lo que lleva, un conductor inactivo conservaría acceso solo a sus servicios en curso.
- **2026-11-13, 1a-09. ¿El conductor ve el nombre del cliente?** Asumido: no; la lista trae tipo,
  vehículo, direcciones, contactos de origen y destino y referencia externa, como pidió la tarea. Si
  debe verlo, se agrega un campo con el nombre del solicitante (nunca el pagador ni valores).
- **2026-11-13, 1a-10. ¿Qué es una foto de "soporte", quién la sube y a qué acompaña?** El modelo
  tiene los tipos recogida, entrega y soporte, pero solo están escritas las fotos de Recogido y
  Entregado. Asumido: desde la app solo se suben `recogida` (acompaña a un Recogido) y `entrega`
  (a un Entregado); `soporte` responde 400. Si el conductor debe subir soportes (por ejemplo, en
  una novedad o un cargo adicional), se agrega a `nucleo/evidencia.py` a qué evento acompaña.
- **2026-11-13, 1a-10. ¿Quién resuelve una alerta y cuándo se da por resuelta?** Asumido: una
  persona la marca como resuelta a mano (por ahora en el admin; queda quién y cuándo) y no se
  cierra sola al corregir el estado del servicio. Mientras siga abierta no se abre otra igual para
  el mismo registro. Si deben cerrarse solas (por ejemplo, al marcar a mano el estado que el
  conductor reportó) o solo ciertos roles pueden resolverlas, lo define la 1a-18.
- **2026-11-13, 1a-10. ¿El conductor puede cerrar sesión con eventos o fotos sin enviar?** El
  servidor toma como conductor del evento al del token. Si Ana toca botones sin señal, cierra sesión
  y Beto ingresa en ese celular, los toques de Ana llegarían como de Beto (conflictos con alerta).
  Asumido en el contrato: la app no deja cerrar sesión con pendientes (lo construye la 1a-12). Si
  debe poder cerrarla, la app guarda el token junto a cada evento pendiente y los envía con él.
  **Aplicado en 1a-12:** con cambios propios sin enviar, "Cerrar sesión" no cierra y explica por
  qué; lo pendiente de otro conductor no se lo impide (ver la pregunta de la 1a-11, abajo).
- **2026-11-13, 1a-10. ¿Hasta cuándo puede un conductor subir fotos de un servicio que ya no es
  suyo?** Asumido: siempre que lo tenga o lo haya tenido (hay un evento suyo en el historial),
  también entregado, cancelado o reasignado, sin plazo; para uno que nunca fue suyo, no. Si debe
  haber un plazo o debe abrir alerta la foto de un servicio reasignado, se agrega a
  `solicitudes/evidencias.py` con su prueba.
- **2026-11-13, 1a-11. ¿En qué ciudad se buscan las direcciones en Google Maps y Waze?** La API
  manda la dirección como texto ("Calle 10 # 43-20, El Poblado"), sin ciudad. Asumido: la app la
  busca tal cual; si logística escribió un enlace o coordenadas en la ubicación, se usan esos. Una
  dirección sin ciudad puede llevar a otra ciudad con la misma nomenclatura. Si se quiere, la ciudad
  por defecto sería configuración de la empresa (nunca una constante del código): un campo nuevo en
  `configuracion` de la API que la app agregue a la búsqueda.
- **2026-11-13, 1a-11. ¿Qué pasa con los toques sin enviar si otro conductor ingresa en el celular
  después de un 401?** Un 401 (token revocado o conductor inhabilitado) lleva al ingreso y conserva
  lo pendiente; la app no impide que ingrese otro conductor. Asumido para la 1a-12: cada evento
  guarda el `conductor_id` de quien lo tocó y solo se envía con el token de ese conductor; si ingresa
  otro, los del anterior esperan a que él vuelva a ingresar. Si se prefiere bloquear el ingreso de
  otro conductor mientras haya pendientes de alguien, se agrega en la pantalla de ingreso.
  **Aplicado en 1a-12 (lo más seguro):** los eventos del primero se conservan aparte y nunca salen
  con el token del segundo. La pantalla de ingreso dice cuántos cambios sin enviar hay y de quién
  ("se envían cuando Ana ingrese de nuevo en este celular"); al segundo conductor la lista le
  muestra un aviso fijo con lo mismo y "Avise a logística". El segundo sí puede cerrar su sesión
  (si no, el primero nunca podría volver a ingresar para enviarlos).
- **2026-11-13, 1a-12. ¿Qué se hace con los cambios sin enviar de un conductor que no vuelve a
  ingresar en ese celular?** (cambió de celular, salió de la empresa, o lo inhabilitaron). Como lo
  que el conductor hizo no se descarta, la app no tiene botón para borrarlos: quedan guardados en
  el celular y el aviso sigue a la vista de quien lo use. Logística no los ve hasta que salgan.
  Asumido: nada más por ahora. Si hace falta rescatarlos, las opciones son que el servidor acepte
  que otro token los entregue a nombre del conductor original (cambia el contrato) o una pantalla
  para que logística los lea del celular y los registre a mano en el panel.
- **2026-11-13, 1a-12. ¿El conductor puede deshacer un estado que marcó por error?** La app pide
  confirmar cada toque ("¿Marcar En camino?") y no tiene deshacer: un evento guardado se envía.
  Asumido: no; si se equivoca, llama a logística y ellos corrigen el estado desde el panel. Si
  debe poder deshacer mientras el evento no se haya enviado, se agrega a la cola con su prueba
  (un evento ya enviado no se puede retirar: los eventos son de solo agregar).
- **2026-11-13, 1a-12. ¿Qué debe hacer el conductor cuando la app le avisa que un cambio no se
  aplicó?** (conflicto: el servicio estaba cancelado, reasignado o con novedad). Asumido: nada
  obligatorio; la app muestra qué pasó con el texto del servidor y "Logística ya recibió el aviso
  y lo revisará", y el aviso queda a la vista hasta que toca "Entendido". Si debe llamar a
  logística, o no puede seguir trabajando hasta que lo resuelvan, se cambia el texto o se bloquea.

- **2026-11-13, 1a-15. ¿Un documento obligatorio que falta bloquea igual que uno vencido?** La
  regla escrita solo dice "documento vencido". Asumido: no; solo bloquea el vencido. Una grúa o un
  conductor sin SOAT, tecnomecánica o licencia registrados sale en Flota y documentos con la
  etiqueta "Falta" y sigue recibiendo servicios. Si debe bloquear, se cambia `bloquea` en
  `nucleo/documentos.py` (incluir `FALTA`) y sus pruebas; ojo: al instalar, toda la flota quedaría
  bloqueada hasta registrar sus documentos.
- **2026-11-13, 1a-15. ¿Qué pasa cuando llega la fecha de un documento que "aún no aplica"?**
  Asumido: ese día ya se exige, así que si no se registró el documento real cuenta como vencido
  (bloquea) y se avisa desde los días de anticipación de su tipo antes de esa fecha, igual que un
  vencimiento. Si debe contar como "falta" (no bloquear), se cambia `estado_documento` en
  `nucleo/documentos.py` con su prueba.
- **2026-11-13, 1a-15. ¿Se avisa de documentos por vencer de grúas o conductores inactivos?**
  Asumido: no; `documentos_por_vencer` (la usará la alerta de la 1a-18) solo trae grúas y
  conductores activos. La pantalla sí los muestra, marcados como inactivos.
- **2026-11-13, 1a-15. ¿Qué archivos se adjuntan a un documento?** Asumido: foto JPEG o PNG, o PDF
  (el SOAT electrónico llega en PDF), de hasta 10 MB; se reconoce por el contenido, no por el
  nombre. Es un límite técnico del servidor, no una opción del cliente. Se pueden ver desde el
  historial (solo administrador). Si hace falta otro formato o más tamaño, cambia
  `TIPOS_DE_ARCHIVO` o `TAMANO_MAXIMO_ARCHIVO` en `nucleo/documentos.py`.
- **2026-11-14, 1a-13. ¿El servidor debe exigir también el mínimo de fotos y el nombre de quien
  entrega o recibe?** Hoy solo los exige la app: el servidor guarda el Recogido o el Entregado con
  lo que llegue (las fotos llegan después, por su propia cola). Asumido: nada más. Si se quiere
  vigilar, la 1a-18 podría abrir una alerta "Recogido o Entregado sin evidencia completa" cuando
  pase cierto tiempo sin las fotos.
- **2026-11-14, 1a-13. ¿Qué hace el conductor con una foto que el servidor rechazó?** (pesa más de
  lo que el servidor recibe, o ya había otra con ese identificador). Asumido: la app la deja a la
  vista con el motivo y "Avise a logística", conserva el archivo en el celular y no la reintenta;
  no hay botón para reintentar ni forma de sacarla del celular. Si hace falta, se agrega un
  "Reintentar" en el aviso (sirve cuando el rechazo fue por la configuración del servidor).
- **2026-11-14, 1a-13. ¿Qué se hace con las fotos de un paso que el conductor empezó y nunca
  marcó?** (por ejemplo, tomó dos fotos y logística canceló o reasignó el servicio). Asumido:
  quedan guardadas en el celular, sin subir, y no se borran solas (ocupan unos cientos de KB cada
  una). Si deben borrarse cuando el servicio sale de su lista, o subirse igual como evidencia, se
  agrega a `fotos/almacen_fotos.dart` con su prueba.
- **2026-11-14, 1a-13. ¿El conductor puede quitar una foto y hay un máximo por paso?** Asumido:
  puede quitar una foto (salió movida) mientras no haya marcado el paso; después no. No hay
  máximo: puede tomar más del mínimo. Si debe haber un tope, sería configuración de la empresa.
- **2026-11-14, 1a-13. ¿El nombre de quien entrega o recibe se propone con el contacto del
  servicio?** Resuelta por el dueño el 2026-12-27: el nombre es opcional al recoger y al entregar.
  No se propone ninguno (quien está en el sitio puede no ser el contacto registrado). Si se quiere ahorrar el tecleo, la pantalla puede proponer el nombre del
  contacto de origen o de destino y dejarlo corregir.

- **2026-11-14, 1a-13b. ¿Qué pasa con "placa/VIN al asignar" y un vehículo que llega al Recogido
  sin identificar?** (no debería pasar: no se pudo asignar sin ella, pero puede pasar si alguien la
  borró después o si la configuración cambió con servicios ya asignados). Asumido: la app no la
  pide; bloquea el Recogido y dice que llame a logística, como antes de la 1a-13b. Una
  configuración que esta versión de la app no conozca se trata como "al recoger" (pide digitarla).
  El servidor acepta lo digitado con cualquier configuración. Si con "al asignar" también debe
  poder digitarla, se cambia `seDigitaAlRecoger` en `conductor/lib/asignaciones/requisitos.dart`.
- **2026-11-14, 1a-13b. ¿Qué es una placa válida?** Asumido: de 1 a 10 letras o dígitos después de
  normalizar (lo que cabe en el vehículo), sin revisar el formato colombiano (AAA123, AAA12A):
  hay placas de otros países, diplomáticas y de remolques. La app no deja marcar con una más
  larga; si llega al servidor, el Recogido se aplica, no se guarda y abre la alerta. Si debe
  exigirse el formato colombiano, se cambia `validar_placa` en `nucleo/identificacion.py`, su
  copia en la app y los casos de `docs/casos-reglas.json`.
- **2026-11-14, 1a-13b. ¿Qué hace logística con "Placa o VIN digitado por revisar"?** La alerta
  sale cuando lo digitado no quedó en el vehículo: el vehículo ya tenía otro dato (no se
  sobreescribe), el dato es de otro vehículo (placa y VIN son únicos) o no tiene el formato. El
  Recogido se aplica igual y lo digitado queda en el evento. Asumido: logística revisa y corrige la
  placa o el VIN del vehículo en `/admin/` (Solicitudes → Vehículos) y cierra la alerta; el panel
  todavía no tiene pantalla de alertas. Si dos solicitudes resultan ser el mismo vehículo, unirlas
  queda para después.
- **2026-11-14, 1a-13b. ¿Dónde y cómo se piden la placa y el VIN en la pantalla del Recogido?**
  Asumido: arriba, bajo el vehículo, en "Identificación del vehículo", con un texto que dice qué
  falta. Un traslado o un evento sin placa ni VIN muestra los dos campos (basta uno); un desvare
  sin placa muestra solo la placa. Se escriben en mayúsculas, sin autocorrección; la app los
  normaliza al marcar y dice qué está mal (VIN de 17 sin I, O ni Q; placa de 1 a 10). Decisión de
  pantalla que el dueño puede cambiar.
- **2026-11-15, 1a-14. ¿Quién recibe aviso push y cuándo?** Asumido: al asignar, el conductor
  asignado ("Nuevo servicio asignado"); al reasignar, el nuevo y también el anterior ("Servicio
  reasignado: ya no está a su cargo"), para que no salga a buscar un vehículo que ya no le toca. Al
  cancelar un servicio o devolverlo a la cola (resolver una novedad con "reasignar") no hay aviso:
  el conductor lo ve desaparecer cuando la app refresca la lista. Si se quiere aviso también en esos
  casos, `solicitudes` envía la misma señal desde la cancelación y desde `resolver_novedad`, con un
  tipo de aviso nuevo y su prueba.
- **2026-11-15, 1a-14. ¿Cómo debe sonar y verse la notificación?** Asumido: el canal por defecto
  de Firebase, que suena y aparece en la barra con el sonido del celular, pero no se despliega encima
  de la pantalla. No hay canal propio ni sonido distinto. Si debe ser emergente o tener un sonido
  propio (por ejemplo, para oírlo en la cabina), la app crea su propio canal de importancia alta.
  Es una decisión de pantalla. Resuelta por el dueño el 2026-12-27: tono propio de Arribo, en el
  canal «Servicios» de la app (`ArriboApplication.kt`), que además se despliega encima de la pantalla.
- **2026-11-15, 1a-14. ¿Qué ícono lleva la notificación en la barra de estado?** Asumido: ninguno
  propio. Android pide un ícono de una sola tinta; sin él usa el de la app, que puede verse como un
  cuadro gris. Hace falta el dibujo (silueta blanca sobre transparente) para ponerlo en
  `AndroidManifest.xml`. Es una decisión de diseño.
- **2026-11-15, 1a-14. ¿Qué se le muestra al conductor que niega el permiso de notificaciones?**
  Desde Android 13 la app lo pide al iniciar sesión. Si lo niega, los avisos no se ven, aunque con
  la app abierta la lista se refresca igual. Asumido: la app no muestra nada ni lo vuelve a pedir
  (Android deja pedirlo solo dos veces). Si se quiere, la lista puede mostrar un aviso con un botón
  a los Ajustes del celular. Es una decisión de pantalla.
- **2026-11-15, 1a-14. ¿"Visto por el conductor" basta con que la app haya bajado el servicio?**
  Asumido: sí. Queda visto la primera vez que la lista o el detalle lo traen al celular, también con
  304. La app refresca sola al abrirse, al volver a primer plano, al llegar un aviso y después de
  enviar eventos, así que puede quedar "visto" sin que el conductor haya mirado la pantalla. Si se
  necesita "lo abrió", la app tendría que mandar un acuse al abrir el detalle, con otra ruta en el
  contrato y su cola sin señal.

## Resueltas

- **2026-11-21, 1a-19b. ¿Cómo va el IVA?** Decidido por el dueño: se suma al facturar, el 19 %,
  sobre todo. Los valores de cobro y las tarifas son sin IVA. El porcentaje es configuración
  (Configuración → Facturación) y queda fijo en cada relación al armarla.
- **2026-11-21, 1a-19b. ¿Qué datos de facturación necesita el facturador?** Decidido por el dueño:
  los guarda el cliente y la orden los trae. Se agregaron razón social, dirección, ciudad y correo
  de facturación al NIT que ya había.

- **2026-11-15, 1a-08b → resuelta en 1a-08c. ¿Se puede corregir el nombre o el celular de un
  conductor desde el panel?** Sí: en su página, "Corregir nombre o celular". El celular se normaliza y
  no puede ser de otro conductor (mensaje claro si choca). Pedido del dueño tras la primera prueba.

- **2026-11-14, 1a-13 → resuelta en 1a-13b. ¿El conductor digita la placa o el VIN cuando el
  vehículo llegó sin ellos?** Decisión: sí, con "placa/VIN al recoger" (la configuración de
  fábrica). En 1a-13 la app bloqueaba el Recogido y pedía llamar a logística, y sin señal el
  vehículo no se podía recoger. Ahora el evento Recogido lleva `placa` y `vin` opcionales
  (contrato 1.1): el servidor guarda en el vehículo lo que le falte, nunca sobreescribe uno
  distinto, nunca rechaza el Recogido por lo digitado y abre la alerta "Placa o VIN digitado por
  revisar" cuando algo no encaja. Decisión del orquestador.

- **2026-11-12, 1a-04 → resuelta en 1a-04. ¿El conductor puede cancelar un servicio desde la app?**
  Decisión: no. La app solo tiene los botones En camino, Recogido, Entregado y Novedad, y el servidor
  solo acepta esos cuatro destinos desde la app (`DESTINOS_DESDE_LA_APP` en
  `nucleo/sincronizacion.py`). Cualquier otro, por ejemplo un Cancelado, se guarda como conflicto
  y el servicio no cambia: cancelar es de logística, con motivo. Decisión del orquestador.

- **2026-11-12, 1a-02 → resuelta en 1a-03. ¿Cómo se escriben las placas de grúa?** Decisión: se
  guardan en mayúsculas y solo con letras y dígitos (se quitan espacios, guiones y cualquier otro
  símbolo), así que "abc-123", "ABC 123" y "ABC123" son la misma placa. La base lo exige
  (`grua_placa_normalizada`) y la migración normalizó las grúas ya guardadas. La misma función
  (`nucleo/identificacion.py`, `normalizar_placa`) servirá para la placa de vehículo de la 1a-04.
  Decisión técnica del orquestador; el dueño puede cambiarla.
- **2026-11-12, 1a-02 → resuelta en 1a-03. ¿El celular del conductor se normaliza?** Decisión: sí.
  Se guarda solo con dígitos y sin el indicativo 57 cuando viene antepuesto a un número de 10 dígitos;
  debe quedar entre 7 y 15 dígitos. "+57 300 123 4567", "300-123-4567" y "3001234567" son el mismo
  celular, así que la unicidad no se burla con el formato. La base exige solo dígitos
  (`conductor_celular_solo_digitos`). La misma regla aplica a los teléfonos de clientes y contactos,
  y la usará el ingreso por celular de la 1a-09. Decisión técnica del orquestador; el dueño puede cambiarla.
- **2026-12-26, Nueva solicitud. Si no se escribe quién entrega, ¿el conductor llama a quien pidió el
  servicio?** Resuelta por el dueño el mismo día: sí. Al guardar queda como quien entrega, con el
  teléfono de esa llamada o, si no se escribió, el primero guardado. Quien recibe no se supone.

- **2026-12-27. ¿Qué se hace si el vehículo pedido no está alistado y el concesionario entrega otro?**
  Resuelta por el dueño el mismo día: la oficina cambia el vehículo en el mismo servicio, antes de
  Recogido y con motivo; elige si el que no salió queda pendiente o ya no va.
- **2026-12-27. ¿El conductor también puede cambiarlo desde la app?** Asumido: no; reporta la novedad y
  lo cambia la oficina. Si en la beta esperan mucho, se agrega.
- **2026-12-27. ¿El vencimiento de la licencia es obligatorio para crear un conductor?** Asumido: no; si
  falta, el conductor se crea y la licencia sale como «Falta», que avisa pero no bloquea.
