// La lista de servicios del conductor, en el orden de su ronda. Se muestra siempre desde la base
// local y se refresca al abrir, al volver a primer plano y al deslizar hacia abajo.

import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../actualizacion.dart';
import '../comunes.dart';
import '../formato.dart';
import '../ingreso/sesion.dart';
import '../preferencia_tema.dart';
import '../tema.dart';
import '../version.dart';
import '../vibracion.dart';
import 'componentes.dart';
import 'confirmacion.dart';
import 'enlaces.dart';
import 'estados.dart';
import 'lista_asignaciones.dart';
import 'servicio.dart';
import 'servicio_activo.dart';
import 'trayecto.dart';

/// Ruta del detalle; el argumento es el id del servicio. Es restaurable: si el sistema mata la app
/// con el detalle abierto, vuelve a él (los datos salen de la base local).
const String rutaServicio = '/servicio';

class PantallaAsignaciones extends StatefulWidget {
  const PantallaAsignaciones({
    super.key,
    required this.lista,
    required this.sesion,
    required this.abrirEnlace,
    this.reloj = DateTime.now,
    this.tema,
    this.version,
  });

  final ListaAsignaciones lista;
  final Sesion sesion;
  final AbrirEnlace abrirEnlace;
  final DateTime Function() reloj;

  /// El tema elegido; con él, el menú ofrece cambiarlo.
  final PreferenciaTema? tema;

  /// Con él se avisa si hay una versión nueva de la app.
  final RevisorDeVersion? version;

  @override
  State<PantallaAsignaciones> createState() => _PantallaAsignacionesState();
}

class _PantallaAsignacionesState extends State<PantallaAsignaciones> {
  late final AppLifecycleListener _ciclo;

  @override
  void initState() {
    super.initState();
    // Al volver a primer plano se envía lo pendiente y se refresca la lista (en ese orden).
    _ciclo = AppLifecycleListener(
      onResume: () {
        widget.lista.sincronizador.enPrimerPlano = true;
        widget.lista.fotos.enPrimerPlano = true;
        widget.lista.actualizar();
      },
      onPause: () {
        widget.lista.sincronizador.enPrimerPlano = false;
        widget.lista.fotos.enPrimerPlano = false;
      },
    );
    _iniciar();
  }

  /// Al abrir la app (o al ingresar): la lista guardada, y después enviar lo pendiente y refrescar.
  Future<void> _iniciar() async {
    await widget.lista.cargarLocal();
    await widget.lista.actualizar();
  }

  /// Con cambios o fotos sin enviar no se cierra sesión: se explica por qué y se intenta enviarlos.
  Future<void> _explicarPendientes(int pendientes, int fotos) {
    widget.lista.actualizar();
    final cambios = pendientes == 1 ? '1 cambio' : '$pendientes cambios';
    final cuantasFotos = fotos == 1 ? '1 foto' : '$fotos fotos';
    final cuantos = fotos == 0
        ? (pendientes == 1
              ? 'Hay 1 cambio pendiente por enviar.'
              : 'Hay $pendientes cambios pendientes por enviar.')
        : pendientes == 0
        ? (fotos == 1
              ? 'Hay 1 foto pendiente por subir.'
              : 'Hay $fotos fotos pendientes por subir.')
        : 'Hay $cambios y $cuantasFotos pendientes por enviar.';
    return showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Todavía no puede cerrar sesión'),
        content: Text(
          '$cuantos Se envían con su sesión: si la cierra antes, no llegarían a su nombre. '
          'Busque señal y espere a que se envíen.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Entendido')),
        ],
      ),
    );
  }

  @override
  void dispose() {
    _ciclo.dispose();
    super.dispose();
  }

  Future<void> _salir() async {
    final pendientes = widget.lista.sincronizador.pendientes;
    final fotos = widget.lista.fotos.pendientes;
    if (pendientes + fotos > 0) return _explicarPendientes(pendientes, fotos);
    final confirmado = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('¿Cerrar sesión?'),
        content: const Text('Para volver a entrar necesitará su celular y su PIN.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancelar'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Cerrar sesión'),
          ),
        ],
      ),
    );
    if (confirmado != true || !mounted) return;
    final mensajero = ScaffoldMessenger.of(context);
    final resultado = await widget.sesion.salir();
    if (resultado == ResultadoSalida.hayPendientes) {
      // La sesión volvió a revisar la base y encontró algo sin enviar (por ejemplo, un toque hecho
      // mientras el diálogo estaba abierto).
      mensajero.showSnackBar(
        const SnackBar(
          content: Text(
            'No se puede cerrar sesión: hay cambios o fotos sin enviar, y se envían con su '
            'sesión. Espere a tener señal.',
          ),
        ),
      );
    }
  }

  /// Automático, claro u oscuro: al tocar la opción se cierra el diálogo y el tema se aplica y se
  /// guarda.
  Future<void> _elegirTema(PreferenciaTema tema) {
    // Un segundo toque mientras el diálogo se cierra no debe cerrar también la lista.
    var cerrado = false;
    return showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Tema'),
        contentPadding: const EdgeInsets.symmetric(vertical: 12),
        // Con letra grande y el celular acostado, las opciones se desplazan en vez de no caber.
        content: SingleChildScrollView(
          child: RadioGroup<ThemeMode>(
            groupValue: tema.value,
            onChanged: (modo) {
              if (modo == null || cerrado) return;
              cerrado = true;
              vibrarSeleccion();
              Navigator.of(context).pop();
              unawaited(tema.elegir(modo));
            },
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (final opcion in opcionesDeTema)
                  RadioListTile<ThemeMode>(
                    key: Key('tema-${opcion.modo.name}'),
                    value: opcion.modo,
                    minTileHeight: 56,
                    title: Text(opcion.nombre),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final nombre = widget.sesion.conductor?.nombre;
    final tema = widget.tema;
    return Scaffold(
      bottomNavigationBar: _BarraDelPaso(lista: widget.lista),
      appBar: AppBar(
        toolbarHeight: 72,
        title: nombre == null ? const Text('Mis servicios') : _TituloConConductor(nombre),
        actions: [
          IconButton(
            tooltip: 'Actualizar',
            icon: const Icon(Icons.refresh),
            onPressed: widget.lista.actualizar,
          ),
          PopupMenuButton<String>(
            tooltip: 'Más opciones',
            onSelected: (opcion) {
              if (opcion == 'salir') _salir();
              if (opcion == 'tema' && tema != null) _elegirTema(tema);
            },
            itemBuilder: (context) => [
              if (tema != null) const PopupMenuItem(value: 'tema', child: Text('Tema')),
              const PopupMenuItem(value: 'salir', child: Text('Cerrar sesión')),
              const PopupMenuItem(enabled: false, child: Text('Versión $versionApp')),
            ],
          ),
        ],
      ),
      body: ListenableBuilder(
        listenable: widget.lista,
        builder: (context, _) {
          final lista = widget.lista;
          final ahora = widget.reloj();
          final actualizada = textoUltimaActualizacion(lista.ultimaActualizacion, ahora: ahora);
          // Sin señal, el aviso queda fijo arriba, fuera de lo que se desplaza.
          return ConFranjaSinSenal(
            visible: lista.sinConexion,
            texto: 'Sin conexión. Se muestra lo guardado en el celular. $actualizada',
            child: lista.cargada
                ? _contenido(context, lista, ahora)
                : const Cargando('Cargando sus servicios…'),
          );
        },
      ),
    );
  }

  /// La lista ya leída de la base: el estado, el servicio activo y los demás.
  Widget _contenido(BuildContext context, ListaAsignaciones lista, DateTime ahora) {
    // El servicio que está atendiendo va arriba ("Ahora"), con el botón del paso que sigue;
    // los demás quedan debajo ("Después"), en el orden de la ronda.
    final activo = servicioActivo(lista.servicios);
    final despues = [
      for (final servicio in lista.servicios)
        if (servicio.id != activo?.id) servicio,
    ];
    Widget tarjeta(Servicio servicio, {bool activa = false}) => TarjetaServicio(
      key: ValueKey('tarjeta-${servicio.id}'),
      servicio: servicio,
      pendiente: lista.pendientesDe(servicio.id) > 0,
      fotosPendientes: lista.fotos.pendientesDe(servicio.id),
      ahora: ahora,
      abrirEnlace: widget.abrirEnlace,
      activa: activa,
      alTocar: () =>
          Navigator.of(context).restorablePushNamed(rutaServicio, arguments: servicio.id),
    );
    return RefreshIndicator(
      onRefresh: lista.actualizar,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          _EstadoDeLaLista(lista: lista, ahora: ahora),
          const SizedBox(height: 12),
          if (widget.version case final version?)
            AvisoDeVersion(revisor: version, abrirEnlace: widget.abrirEnlace),
          if (lista.servicios.isEmpty) _ListaVacia(lista: lista),
          if (activo != null) ...[
            const _TituloDeSeccion('Ahora'),
            // Al avanzar de paso o cambiar el servicio activo, la tarjeta cambia con un fundido.
            _CambioDeTarjeta(
              child: KeyedSubtree(
                key: ValueKey('activa-${activo.id}-${activo.estado}'),
                child: tarjeta(activo, activa: true),
              ),
            ),
            const SizedBox(height: 12),
            if (despues.isNotEmpty) const _TituloDeSeccion('Después'),
          ],
          for (final servicio in despues) ...[tarjeta(servicio), const SizedBox(height: 12)],
        ],
      ),
    );
  }
}

/// La barra de la lista: la inicial y el nombre de quien inició sesión, en grande, para que nadie
/// marque servicios con la sesión de otro conductor. Un nombre largo se recorta.
class _TituloConConductor extends StatelessWidget {
  const _TituloConConductor(this.nombre);

  final String nombre;

  @override
  Widget build(BuildContext context) {
    final limpio = nombre.trim();
    return Row(
      children: [
        if (limpio.isNotEmpty) ...[
          // La inicial repite el nombre: TalkBack no la lee.
          ExcludeSemantics(
            child: Container(
              width: 44,
              height: 44,
              alignment: Alignment.center,
              decoration: const BoxDecoration(color: colorInicial, shape: BoxShape.circle),
              child: Text(
                limpio.characters.first.toUpperCase(),
                style: const TextStyle(color: colorSobreMarca),
              ),
            ),
          ),
          const SizedBox(width: 12),
        ],
        Expanded(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                limpio,
                semanticsLabel: 'Sesión de $limpio',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              const Text(
                'Mis servicios',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w400,
                  color: colorSobreMarcaSuave,
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

/// Sin servicios en la lista: qué pasa y un botón para pedirla otra vez (deslizar hacia abajo
/// también sirve). Distingue si el celular nunca ha recibido la lista o si la recibió vacía.
class _ListaVacia extends StatelessWidget {
  const _ListaVacia({required this.lista});

  final ListaAsignaciones lista;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final nuncaActualizada = lista.ultimaActualizacion == null;
    final actualizando = lista.actualizando;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 40),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Center(
            child: Container(
              width: 128,
              height: 128,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: context.colores.superficie,
                border: Border.all(color: context.colores.borde, width: 1.5),
              ),
              child: Icon(
                Icons.local_shipping_outlined,
                size: 64,
                color: context.colores.textoSecundario,
              ),
            ),
          ),
          const SizedBox(height: 24),
          Semantics(
            header: true,
            child: Text(
              nuncaActualizada
                  ? 'Aún no hay servicios en el celular'
                  : 'No tiene servicios asignados.',
              style: textos.titleLarge,
              textAlign: TextAlign.center,
            ),
          ),
          const SizedBox(height: 8),
          Text(
            nuncaActualizada
                ? 'Cuando haya señal aparecerán aquí sus servicios.'
                : 'Cuando le asignen uno, aparecerá aquí.',
            style: textos.bodyLarge?.copyWith(color: context.colores.textoSecundario),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 28),
          OutlinedButton.icon(
            key: const Key('vacia-actualizar'),
            style: estiloBotonPrincipal(context),
            onPressed: actualizando ? null : lista.actualizar,
            icon: const Icon(Icons.refresh),
            label: Text(actualizando ? 'Actualizando…' : 'Actualizar'),
          ),
        ],
      ),
    );
  }
}

/// El cambio de la tarjeta activa: la anterior se desvanece mientras aparece la nueva y el alto
/// pasa de uno al otro sin saltos ([duracionDeTransicion]). La que sale no recibe toques ni la lee
/// TalkBack: solo vale la nueva.
class _CambioDeTarjeta extends StatelessWidget {
  const _CambioDeTarjeta({required this.child});

  /// Con una clave propia por servicio y estado: al cambiar la clave, cambia la tarjeta.
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return TamanoAnimado(
      child: AnimatedSwitcher(
        duration: duracionDeTransicion(context),
        transitionBuilder: (child, animacion) => FadeTransition(opacity: animacion, child: child),
        // La que sale no ocupa alto: el alto lo da la nueva y lo anima TamanoAnimado.
        layoutBuilder: (actual, anteriores) => Stack(
          alignment: Alignment.topCenter,
          clipBehavior: Clip.none,
          children: [
            for (final anterior in anteriores)
              _Transicion(key: anterior.key, saliendo: true, child: anterior),
            if (actual != null) _Transicion(key: actual.key, saliendo: false, child: actual),
          ],
        ),
        child: child,
      ),
    );
  }
}

/// Una tarjeta dentro de [_CambioDeTarjeta]. La misma forma para la que entra y la que sale, para
/// no perder su estado al pasar de una a otra.
class _Transicion extends StatelessWidget {
  const _Transicion({super.key, required this.saliendo, required this.child});

  final bool saliendo;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.topCenter,
      heightFactor: saliendo ? 0 : 1,
      // A todo el ancho, como las demás tarjetas de la lista.
      child: SizedBox(
        width: double.infinity,
        child: IgnorePointer(
          ignoring: saliendo,
          child: ExcludeSemantics(excluding: saliendo, child: child),
        ),
      ),
    );
  }
}

/// "Ahora" y "Después" sobre las tarjetas.
class _TituloDeSeccion extends StatelessWidget {
  const _TituloDeSeccion(this.texto);

  final String texto;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Semantics(
        header: true,
        child: Text(texto, style: Theme.of(context).textTheme.titleLarge),
      ),
    );
  }
}

/// Arriba de la lista. Lo informativo (un error, con la hora de la última actualización; cambios y
/// fotos pendientes por enviar) va junto en un solo recuadro, una fila por cosa. Sin conexión lo
/// dice la franja fija de arriba de la pantalla, no este recuadro. Lo que pide algo al conductor
/// (cambios o fotos de otro conductor, cambios que el servidor no aplicó, fotos que rechazó) sigue
/// aparte, cada uno en su recuadro. Si no hay nada que contar, una línea discreta con la hora de la
/// última actualización.
class _EstadoDeLaLista extends StatelessWidget {
  const _EstadoDeLaLista({required this.lista, required this.ahora});

  final ListaAsignaciones lista;
  final DateTime ahora;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final actualizada = textoUltimaActualizacion(lista.ultimaActualizacion, ahora: ahora);
    final problema = lista.problema;
    final cola = lista.sincronizador;
    final fotos = lista.fotos;
    final conProblemaDeConexion = lista.sinConexion || problema != null;
    final filas = [
      if (cola.pendientes > 0)
        _FilaDeEstado(
          textoPendientes(cola.pendientes, problema: cola.problema),
          key: const Key('pendientes'),
          icono: Icons.cloud_upload_outlined,
        ),
      if (fotos.pendientes > 0)
        _FilaDeEstado(
          textoFotosPendientes(fotos.pendientes, problema: fotos.problema),
          key: const Key('fotos-pendientes'),
          icono: Icons.photo_camera_outlined,
        ),
      // Sin conexión no va aquí: lo dice la franja fija de arriba ([FranjaSinSenal]).
      if (!lista.sinConexion && problema != null)
        _FilaDeEstado(
          '${problema.mensaje} $actualizada',
          icono: Icons.error_outline,
          tipo: TipoRecuadro.error,
        ),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // El recuadro crece, se encoge, aparece y desaparece sin saltos.
        TamanoAnimado(
          child: filas.isEmpty
              ? const SizedBox(width: double.infinity)
              : Padding(padding: const EdgeInsets.only(bottom: 8), child: _PanelDeEstado(filas)),
        ),
        for (final ajenos in cola.pendientesAjenos) ...[
          Recuadro(
            textoPendientesAjenos(ajenos),
            tipo: TipoRecuadro.aviso,
            icono: Icons.report_problem_outlined,
          ),
          const SizedBox(height: 8),
        ],
        if (fotos.ajenas > 0) ...[
          Recuadro(
            textoFotosAjenas(fotos.ajenas),
            tipo: TipoRecuadro.aviso,
            icono: Icons.report_problem_outlined,
          ),
          const SizedBox(height: 8),
        ],
        for (final evento in cola.avisos) ...[
          AvisoDeEvento(evento: evento, alEntender: () => cola.marcarVisto(evento.id)),
          const SizedBox(height: 8),
        ],
        for (final foto in fotos.conProblema) ...[
          AvisoDeFoto(
            key: Key('foto-con-problema-${foto.id}'),
            foto: foto,
            alEntender: () => fotos.marcarVista(foto.id),
          ),
          const SizedBox(height: 8),
        ],
        if (!conProblemaDeConexion)
          Row(
            children: [
              if (lista.actualizando)
                const SizedBox.square(
                  dimension: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              else
                Icon(Icons.check_circle_outline, size: 18, color: context.colores.textoSecundario),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  lista.actualizando ? 'Actualizando…' : actualizada,
                  style: textos.bodySmall?.copyWith(color: context.colores.textoSecundario),
                ),
              ),
            ],
          ),
      ],
    );
  }
}

/// Una fila del recuadro de estado: icono y texto. Se anuncia a TalkBack al aparecer.
class _FilaDeEstado extends StatelessWidget {
  const _FilaDeEstado(this.texto, {super.key, required this.icono, this.tipo = TipoRecuadro.aviso});

  final String texto;
  final IconData icono;
  final TipoRecuadro tipo;

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    return Semantics(
      liveRegion: true,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icono, color: tipo == TipoRecuadro.error ? colores.peligro : colores.aviso),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                texto,
                style: Theme.of(context).textTheme.bodyLarge?.copyWith(color: colores.texto),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Las filas de estado en un solo recuadro, separadas por líneas; rojo si alguna es un error.
class _PanelDeEstado extends StatelessWidget {
  const _PanelDeEstado(this.filas);

  final List<_FilaDeEstado> filas;

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    final conError = filas.any((fila) => fila.tipo == TipoRecuadro.error);
    final color = conError ? colores.peligro : colores.aviso;
    return Container(
      key: const Key('estado-de-la-lista'),
      decoration: BoxDecoration(
        color: conError ? colores.peligroFondo : colores.avisoFondo,
        border: Border.all(color: color),
        borderRadius: const BorderRadius.all(Radius.circular(8)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (i, fila) in filas.indexed) ...[
            if (i > 0) Divider(height: 1, thickness: 1, color: color),
            fila,
          ],
        ],
      ),
    );
  }
}

/// El paso que se le ofrece al conductor para [servicio], o null. Un regreso que espera a su ida no
/// lo ofrece: la etiqueta "Espera la ida" dice por qué.
String? pasoOfrecido(Servicio servicio) {
  final siguiente = siguientePaso(servicio.estado);
  if (siguiente == null) return null;
  final espera =
      servicio.esperaIda &&
      regresoBloqueado(esRegreso: servicio.esRegreso, idaEntregada: false, destino: siguiente);
  return espera ? null : siguiente;
}

/// Un servicio de la lista. La del servicio activo ([activa]) va completa: etiqueta del
/// estado, barra de avance, placa en grande y el [Trayecto]. El botón del paso que sigue va fijo
/// abajo de la pantalla ([_BarraDelPaso]). Las demás van compactas: placa, estado,
/// hora y dónde recoger.
class TarjetaServicio extends StatelessWidget {
  const TarjetaServicio({
    super.key,
    required this.servicio,
    required this.ahora,
    required this.abrirEnlace,
    required this.alTocar,
    this.pendiente = false,
    this.fotosPendientes = 0,
    this.activa = false,
  });

  final Servicio servicio;

  /// El servicio tiene toques que aún no han llegado al servidor.
  final bool pendiente;

  /// Fotos de este servicio que aún no están en el servidor.
  final int fotosPendientes;
  final DateTime ahora;
  final AbrirEnlace abrirEnlace;
  final VoidCallback alTocar;

  /// Es el servicio que el conductor está atendiendo ([servicioActivo]).
  final bool activa;

  @override
  Widget build(BuildContext context) {
    return activa ? _activa(context) : _compacta(context);
  }

  Widget _activa(BuildContext context) {
    // La activa no se abre al tocarla en cualquier parte (un roce con guantes al desplazar):
    // solo con "Ver detalle". Y TalkBack lee cada parte por separado.
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          CabeceraServicio(
            servicio: servicio,
            ahora: ahora,
            pendiente: pendiente,
            fotosPendientes: fotosPendientes,
            claveDeBanda: const Key('franja-activa'),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Divider(height: 21),
                Trayecto(
                  servicio: servicio,
                  aEntregar: vaAEntregar(servicio),
                  abrirEnlace: abrirEnlace,
                ),
                const SizedBox(height: 12),
                TextButton(onPressed: alTocar, child: const _VerDetalle()),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// Una compacta se abre al tocarla en cualquier parte (es lo único que hace) y TalkBack la lee
  /// como un solo botón corto; "Ver detalle" se ve, pero no se anuncia aparte.
  Widget _compacta(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final colores = context.colores;
    final vehiculo = servicio.vehiculo;
    final orden = servicio.ordenRonda;
    return Semantics(
      key: Key('tarjeta-compacta-${servicio.id}'),
      container: true,
      button: true,
      label: '${identificacionDe(vehiculo)}, ${nombreEstado(servicio.estado)}. Ver detalle',
      onTap: alTocar,
      excludeSemantics: true,
      child: Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: alTocar,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    if (orden != null) ...[
                      Text(
                        '$orden.',
                        style: textos.titleMedium?.copyWith(color: colores.textoSecundario),
                      ),
                      const SizedBox(width: 10),
                    ],
                    Flexible(child: PlacaVehiculo(vehiculo, compacta: true)),
                  ],
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 10,
                  runSpacing: 8,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    EtiquetaEstado(servicio.estado),
                    if (pendiente) const EtiquetaPendiente(),
                    if (fotosPendientes > 0) EtiquetaFotosPendientes(fotosPendientes),
                    if (servicio.esperaIda) const EtiquetaEsperaIda(),
                    Text(tipoDe(servicio), style: textos.bodyLarge),
                  ],
                ),
                const SizedBox(height: 10),
                LineaHora(servicio, ahora: ahora),
                const SizedBox(height: 2),
                LineaConIcono(
                  icono: Icons.place_outlined,
                  child: Text(
                    'Recoger en: ${servicio.origen.direccion ?? 'Sin dirección'}',
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                    style: textos.bodyLarge?.copyWith(color: colores.textoSecundario),
                  ),
                ),
                const SizedBox(height: 8),
                Align(
                  alignment: Alignment.centerRight,
                  child: DefaultTextStyle.merge(
                    style: textos.labelLarge?.copyWith(fontSize: 17, color: colores.acento),
                    child: _VerDetalle(color: colores.acento),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// "Ver detalle" con una flecha: discreto, para que no compita con el botón del paso.
class _VerDetalle extends StatelessWidget {
  const _VerDetalle({this.color});

  final Color? color;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      const Flexible(child: Text('Ver detalle')),
      const SizedBox(width: 2),
      Icon(Icons.chevron_right, size: 24, color: color),
    ],
  );
}

/// Fijo abajo de la lista, al alcance del pulgar: el botón del paso que sigue en el servicio activo,
/// con su placa al lado, porque la tarjeta puede no estar a la vista. Sin servicio activo no está.
class _BarraDelPaso extends StatelessWidget {
  const _BarraDelPaso({required this.lista});

  final ListaAsignaciones lista;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: lista,
    builder: (context, _) {
      final activo = lista.cargada ? servicioActivo(lista.servicios) : null;
      final destino = activo == null ? null : pasoOfrecido(activo);
      if (activo == null || destino == null) return const SizedBox.shrink();
      final boton = _BotonDelPaso(
        key: ValueKey('paso-${activo.id}-$destino'),
        servicio: activo,
        destino: destino,
        lista: lista,
      );
      final placa = PlacaVehiculo(activo.vehiculo, compacta: true, repetida: true);
      // Un VIN, o la letra muy grande, no dejan sitio para el botón al lado: va debajo.
      final alLado =
          activo.vehiculo.placa != null && MediaQuery.textScalerOf(context).scale(20) <= 24;
      return Material(
        key: const Key('barra-del-paso'),
        color: context.colores.superficie,
        shape: Border(top: BorderSide(color: context.colores.bordeSuave)),
        child: SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
            child: alLado
                ? Row(
                    children: [
                      placa,
                      const SizedBox(width: 12),
                      Expanded(child: boton),
                    ],
                  )
                : Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Align(alignment: Alignment.centerLeft, child: placa),
                      const SizedBox(height: 8),
                      boton,
                    ],
                  ),
          ),
        ),
      );
    },
  );
}

/// "Marcar En camino" (o Recogido, o Entregado) del servicio activo: el mismo recorrido que el
/// botón del detalle ([marcarPaso]), con la misma protección contra dos toques.
class _BotonDelPaso extends StatefulWidget {
  const _BotonDelPaso({
    super.key,
    required this.servicio,
    required this.destino,
    required this.lista,
  });

  final Servicio servicio;
  final String destino;
  final ListaAsignaciones lista;

  @override
  State<_BotonDelPaso> createState() => _BotonDelPasoState();
}

class _BotonDelPasoState extends State<_BotonDelPaso> with MarcadorDePaso {
  @override
  Widget build(BuildContext context) {
    return FilledButton(
      key: Key('tarjeta-marcar-${widget.destino}'),
      style: estiloBotonPrincipal(context)
          .copyWith(padding: const WidgetStatePropertyAll(EdgeInsets.all(12))),
      onPressed: ocupado
          ? null
          : () => marcarUnaVez(
              servicio: widget.servicio,
              destino: widget.destino,
              lista: widget.lista,
            ),
      child: Text('Marcar ${nombreEstado(widget.destino)}', textAlign: TextAlign.center),
    );
  }
}
