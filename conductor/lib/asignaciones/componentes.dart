// Piezas de la lista y del detalle de un servicio.

import 'package:material_ui/material_ui.dart';

import '../api.dart';
import '../cola/evento.dart';
import '../comunes.dart';
import '../formato.dart';
import '../fotos/foto.dart';
import '../tema.dart';
import 'enlaces.dart';
import 'estados.dart';
import 'servicio.dart';

/// La placa, o el VIN, o un aviso si no hay ninguno.
String identificacionDe(Vehiculo vehiculo) =>
    vehiculo.placa ??
    vehiculo.vin ??
    (vehiculo.numeroBodega == null ? null : 'Bodega ${vehiculo.numeroBodega}') ??
    'Sin placa, VIN ni número de bodega';

/// Lo que identifica al vehículo. Si es la placa, se dibuja como la placa colombiana (amarilla, con
/// borde interior oscuro), igual en claro y oscuro: el conductor la compara con la del carro. Un VIN
/// o un número de bodega va en una caja neutra: solo una placa es amarilla. El texto es siempre el
/// de [identificacionDe]. Si no cabe (letra muy grande, un VIN), se achica entera, sin partirse.
class PlacaVehiculo extends StatelessWidget {
  const PlacaVehiculo(this.vehiculo, {super.key, this.compacta = false, this.repetida = false});

  final Vehiculo vehiculo;

  /// Para las tarjetas de "Después".
  final bool compacta;

  /// Repite una placa que ya está en la pantalla (la del botón fijo de la lista).
  final bool repetida;

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    final texto = identificacionDe(vehiculo);
    // RichText y no Text: al buscar la placa en pantalla se encuentra la de la tarjeta y no esta.
    Widget letras(TextStyle estilo) => repetida
        ? RichText(
            text: TextSpan(text: texto, style: DefaultTextStyle.of(context).style.merge(estilo)),
            textScaler: MediaQuery.textScalerOf(context),
          )
        : Text(texto, style: estilo);
    if (vehiculo.placa != null) {
      return _ajustada(
        Container(
          key: const Key('placa-amarilla'),
          padding: EdgeInsets.all(compacta ? 2 : 3),
          decoration: BoxDecoration(
            color: colorPlacaFondo,
            borderRadius: BorderRadius.all(Radius.circular(compacta ? 6 : 8)),
          ),
          child: Container(
            // El espacio que la separación de letras deja después de la última se descuenta.
            padding: compacta
                ? const EdgeInsets.fromLTRB(9, 3, 7.5, 3)
                : const EdgeInsets.fromLTRB(16, 5, 13.5, 5),
            decoration: BoxDecoration(
              border: Border.all(color: colorPlacaTexto, width: compacta ? 1.5 : 2),
              borderRadius: BorderRadius.all(Radius.circular(compacta ? 4 : 6)),
            ),
            child: DefaultTextStyle.merge(
              style: const TextStyle(color: colorPlacaTexto),
              child: Builder(
                builder: (context) {
                  final estilo = compacta ? estiloPlacaCompacta : estiloPlaca;
                  return letras(repetida ? estilo.copyWith(color: colorPlacaTexto) : estilo);
                },
              ),
            ),
          ),
        ),
      );
    }
    final sinDatos = vehiculo.vin == null && vehiculo.numeroBodega == null;
    final caja = Container(
      key: const Key('identificacion-neutra'),
      padding: EdgeInsets.symmetric(horizontal: compacta ? 9 : 12, vertical: compacta ? 4 : 9),
      decoration: BoxDecoration(
        color: colores.superficie,
        border: Border.all(color: colores.pista, width: 1.5),
        borderRadius: BorderRadius.all(Radius.circular(compacta ? 6 : 8)),
      ),
      child: letras(
        TextStyle(
          color: colores.texto,
          fontSize: compacta ? 18 : 24,
          fontWeight: FontWeight.w700,
          height: 1.2,
          fontFeatures: const [FontFeature.tabularFigures()],
        ),
      ),
    );
    // "Sin placa, VIN ni número de bodega" es una frase: esa sí se parte en líneas.
    return sinDatos ? caja : _ajustada(caja);
  }

  Widget _ajustada(Widget caja) =>
      FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: caja);
}

/// "Traslado", "Evento (regreso)", "Desvare".
String tipoDe(Servicio servicio) =>
    servicio.esRegreso ? '${nombreTipo(servicio.tipo)} (regreso)' : nombreTipo(servicio.tipo);

/// El icono que acompaña el nombre de cada estado: la etiqueta no depende solo del color.
IconData iconoDeEstado(String estado) => switch (estado) {
  'pendiente_asignar' => Icons.schedule,
  'asignado' => Icons.assignment_ind_outlined,
  'en_camino' => Icons.local_shipping_outlined,
  'recogido' => Icons.directions_car_filled_outlined,
  'entregado' => Icons.check_circle_outline,
  'novedad' => Icons.report_problem_outlined,
  'cancelado' => Icons.cancel_outlined,
  _ => Icons.help_outline,
};

/// La forma común de las etiquetas: pastilla con icono y texto del mismo color. El borde también,
/// salvo que se dé otro.
class _Pastilla extends StatelessWidget {
  const _Pastilla({
    super.key,
    required this.icono,
    required this.texto,
    required this.color,
    required this.fondo,
    this.borde,
  });

  final IconData icono;
  final String texto;
  final Color color;
  final Color fondo;
  final Color? borde;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: ShapeDecoration(
        color: fondo,
        shape: StadiumBorder(side: BorderSide(color: borde ?? color, width: 1.5)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          ExcludeSemantics(child: Icon(icono, size: 18, color: color)),
          const SizedBox(width: 6),
          Flexible(
            child: Text(
              texto,
              style: Theme.of(context).textTheme.labelMedium?.copyWith(color: color),
            ),
          ),
        ],
      ),
    );
  }
}

/// El estado de un servicio, en una pastilla llena de su color.
class EtiquetaEstado extends StatelessWidget {
  const EtiquetaEstado(this.estado, {super.key, this.sobreBanda = false});

  final String estado;

  /// Va sobre la banda de una novedad o un cancelado, que ya es de ese color: se invierte.
  final bool sobreBanda;

  @override
  Widget build(BuildContext context) {
    final colores = sobreBanda ? context.colores.deEstado(estado) : context.colores.bandaDe(estado);
    final nombre = nombreEstado(estado);
    // TalkBack la lee una sola vez, como "Estado: En camino".
    return Semantics(
      label: 'Estado: $nombre',
      excludeSemantics: true,
      child: _Pastilla(
        icono: iconoDeEstado(estado),
        texto: nombre,
        color: colores.texto,
        fondo: colores.fondo,
        borde: sobreBanda ? null : colores.fondo,
      ),
    );
  }
}

/// Marca de un servicio con toques que aún no han llegado al servidor.
class EtiquetaPendiente extends StatelessWidget {
  const EtiquetaPendiente({super.key});

  @override
  Widget build(BuildContext context) {
    return _Pastilla(
      icono: Icons.cloud_upload_outlined,
      texto: 'Pendiente por enviar',
      color: context.colores.aviso,
      fondo: context.colores.avisoFondo,
    );
  }
}

/// Marca de un regreso que espera a que su ida esté entregada (ver `trayecto.dart`).
class EtiquetaEsperaIda extends StatelessWidget {
  const EtiquetaEsperaIda({super.key});

  @override
  Widget build(BuildContext context) {
    return _Pastilla(
      key: const Key('espera-ida'),
      icono: Icons.lock_outline,
      texto: 'Espera la ida',
      color: context.colores.regreso,
      fondo: context.colores.regresoFondo,
    );
  }
}

/// Marca de un servicio con fotos de evidencia que aún no están en el servidor.
class EtiquetaFotosPendientes extends StatelessWidget {
  const EtiquetaFotosPendientes(this.cantidad, {super.key});

  final int cantidad;

  @override
  Widget build(BuildContext context) {
    return _Pastilla(
      icono: Icons.photo_camera_outlined,
      texto: cantidad == 1 ? '1 foto por subir' : '$cantidad fotos por subir',
      color: context.colores.aviso,
      fondo: context.colores.avisoFondo,
    );
  }
}

/// Los tres pasos que marca el conductor, en orden.
const pasosDeAvance = [Estado.enCamino, Estado.recogido, Estado.entregado];

/// Cuántos de los tres pasos están cumplidos. En una novedad, los que había antes de ella (0 si
/// no se sabe).
int pasosCumplidos(String estado, {String? estadoPrevio}) {
  final base = estado == Estado.novedad ? estadoPrevio : estado;
  return pasosDeAvance.indexOf(base ?? '') + 1;
}

/// El avance del servicio en tres tramos: En camino, Recogido, Entregado. Es fina y sin color,
/// porque el estado ya lo dice la etiqueta: esto muestra qué sigue. En una novedad se pinta en rojo hasta donde iba; un servicio cancelado no la muestra.
class BarraDeAvance extends StatelessWidget {
  const BarraDeAvance(this.estado, {super.key, this.estadoPrevio});

  final String estado;

  /// Solo en una novedad: el estado que tenía antes.
  final String? estadoPrevio;

  @override
  Widget build(BuildContext context) {
    if (estado == Estado.cancelado) return const SizedBox.shrink();
    final conNovedad = estado == Estado.novedad;
    final cumplidos = pasosCumplidos(estado, estadoPrevio: estadoPrevio);
    final colores = context.colores;
    final lleno = conNovedad ? colores.peligro : colores.texto;
    final estilo = Theme.of(context).textTheme.bodySmall;
    // Con letra muy grande cada nombre se achica para caber en su tercio, en una sola línea:
    // nunca se parte una palabra. TalkBack igual lee la etiqueta completa de la barra.
    final escala = MediaQuery.textScalerOf(context).clamp(maxScaleFactor: 1.6);
    final etiqueta = StringBuffer('Avance: paso $cumplidos de ${pasosDeAvance.length}');
    if (cumplidos > 0) etiqueta.write(', ${nombreEstado(pasosDeAvance[cumplidos - 1])}');
    if (conNovedad) etiqueta.write(', con novedad');

    return Semantics(
      // Nodo propio: dentro de una tarjeta no se funde con los demás textos.
      container: true,
      label: etiqueta.toString(),
      excludeSemantics: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (var i = 0; i < pasosDeAvance.length; i++) ...[
            if (i > 0) const SizedBox(width: 6),
            Expanded(
              child: Column(
                children: [
                  Container(
                    key: Key('avance-$i'),
                    height: 4,
                    decoration: BoxDecoration(
                      color: i < cumplidos ? lleno : colores.pista,
                      borderRadius: const BorderRadius.all(Radius.circular(2)),
                    ),
                  ),
                  const SizedBox(height: 6),
                  // RichText y no Text: el nombre del paso no se confunde con la etiqueta del
                  // estado cuando se busca el texto en pantalla, y TalkBack lee la barra entera.
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    child: RichText(
                      textAlign: TextAlign.center,
                      textScaler: escala,
                      maxLines: 1,
                      softWrap: false,
                      text: TextSpan(
                        text: nombreEstado(pasosDeAvance[i]),
                        style: i == cumplidos - 1
                            ? estilo?.copyWith(color: colores.texto, fontWeight: FontWeight.w500)
                            : estilo?.copyWith(color: colores.textoSecundario),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// "Hay 4 fotos pendientes por subir. Se suben solas cuando haya señal."
String textoFotosPendientes(int cantidad, {ErrorApi? problema}) {
  final cuantas = cantidad == 1
      ? 'Hay 1 foto pendiente por subir.'
      : 'Hay $cantidad fotos pendientes por subir.';
  if (problema != null && problema is! ErrorDeRed) {
    return '$cuantas El servidor no las recibió; la app lo intenta de nuevo sola.';
  }
  return cantidad == 1
      ? '$cuantas Se sube sola cuando haya señal.'
      : '$cuantas Se suben solas cuando haya señal.';
}

/// Las fotos de otro conductor que siguen en este celular: no se suben con la sesión actual.
String textoFotosAjenas(int cantidad) {
  final cuantas = cantidad == 1 ? '1 foto' : '$cantidad fotos';
  return 'En este celular hay $cuantas sin subir de otro conductor. No se suben con su sesión: '
      'saldrán cuando él vuelva a ingresar aquí. Avise a logística.';
}

/// Lo que se le dice al conductor de una foto que el servidor rechazó.
String textoDeFotoConProblema(FotoLocal foto) {
  final vehiculo = foto.vehiculo ?? 'Servicio N.º ${foto.servicioId}';
  final de = foto.tipo == TipoFoto.recogida ? 'la recogida' : 'la entrega';
  final motivo = foto.error;
  return '$vehiculo: una foto de $de no se pudo subir.${motivo == null ? '' : ' $motivo'} '
      'La foto sigue guardada en este celular. Avise a logística.';
}

/// El aviso de una foto que el servidor rechazó. Queda a la vista hasta que el conductor toca
/// "Entendido"; la foto sigue guardada en el celular.
class AvisoDeFoto extends StatelessWidget {
  const AvisoDeFoto({super.key, required this.foto, required this.alEntender});

  final FotoLocal foto;
  final VoidCallback alEntender;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Recuadro(textoDeFotoConProblema(foto), tipo: TipoRecuadro.error),
        Align(
          alignment: Alignment.centerRight,
          child: TextButton(onPressed: alEntender, child: const Text('Entendido')),
        ),
      ],
    );
  }
}

/// "Hay 2 cambios pendientes por enviar. Se envían solos cuando haya señal."
String textoPendientes(int cantidad, {ErrorApi? problema}) {
  final cuantos = cantidad == 1
      ? 'Hay 1 cambio pendiente por enviar.'
      : 'Hay $cantidad cambios pendientes por enviar.';
  if (problema != null && problema is! ErrorDeRed) {
    return '$cuantos El servidor no los recibió; la app lo intenta de nuevo sola.';
  }
  return cantidad == 1
      ? '$cuantos Se envía solo cuando haya señal.'
      : '$cuantos Se envían solos cuando haya señal.';
}

/// Los cambios de otro conductor que siguen en este celular: no se envían con la sesión actual.
String textoPendientesAjenos(PendientesDeConductor ajenos) {
  final quien = ajenos.nombre ?? 'otro conductor';
  final cuantos = ajenos.cantidad == 1 ? '1 cambio' : '${ajenos.cantidad} cambios';
  return 'En este celular hay $cuantos sin enviar de $quien. No se envían con su sesión: '
      'saldrán cuando $quien vuelva a ingresar aquí. Avise a logística.';
}

/// Lo que se le dice al conductor de un toque que el servidor no aplicó.
String textoDeAviso(EventoLocal evento) {
  final vehiculo = evento.vehiculo ?? 'Servicio N.º ${evento.servicioId}';
  final paso = nombreEstado(evento.destino);
  final que = evento.estadoEnvio == EstadoEnvio.rechazado
      ? 'El servidor no pudo guardar su marca de «$paso».'
      : 'Su marca de «$paso» quedó guardada, pero el servicio no cambió.';
  final detalle = evento.resultadoDetalle;
  return '$vehiculo: $que${detalle == null ? '' : ' $detalle'} '
      'Logística ya recibió el aviso y lo revisará.';
}

/// El aviso de un toque que el servidor no aplicó (conflicto o rechazado). Queda a la vista hasta
/// que el conductor toca "Entendido"; el evento sigue guardado.
class AvisoDeEvento extends StatelessWidget {
  const AvisoDeEvento({super.key, required this.evento, required this.alEntender});

  final EventoLocal evento;
  final VoidCallback alEntender;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Recuadro(textoDeAviso(evento), tipo: TipoRecuadro.error),
        Align(
          alignment: Alignment.centerRight,
          child: TextButton(onPressed: alEntender, child: const Text('Entendido')),
        ),
      ],
    );
  }
}

/// Lo que siempre va arriba de un servicio, en la tarjeta activa y en el detalle: el estado, el
/// avance, la placa en grande, qué vehículo es y la hora. Una novedad o un cancelado llevan además
/// una banda roja a todo el ancho: son los únicos que piden atención.
class CabeceraServicio extends StatelessWidget {
  const CabeceraServicio({
    super.key,
    required this.servicio,
    required this.ahora,
    this.pendiente = false,
    this.fotosPendientes = 0,
    this.claveDeBanda,
    this.avisos = const [],
  });

  final Servicio servicio;
  final DateTime ahora;

  /// El servicio tiene toques que aún no han llegado al servidor.
  final bool pendiente;

  /// Fotos de este servicio que aún no están en el servidor.
  final int fotosPendientes;
  final Key? claveDeBanda;

  /// Lo que hay que decir del estado, debajo de la hora.
  final List<Widget> avisos;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final colores = context.colores;
    final conBanda = servicio.estado == Estado.novedad || servicio.estado == Estado.cancelado;
    final banda = conBanda ? colores.bandaDe(servicio.estado) : null;
    final colorTexto = banda?.texto ?? colores.textoSecundario;
    final descripcion = servicio.vehiculo.descripcion;
    final orden = servicio.ordenRonda;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          key: claveDeBanda,
          color: banda?.fondo,
          padding: EdgeInsets.fromLTRB(16, conBanda ? 10 : 14, 16, conBanda ? 10 : 0),
          child: Wrap(
            spacing: 10,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (orden != null)
                Text(
                  '$orden.',
                  style: textos.titleMedium?.copyWith(color: colorTexto),
                  semanticsLabel: 'Puesto $orden en la ronda',
                ),
              EtiquetaEstado(servicio.estado, sobreBanda: conBanda),
              if (pendiente) const EtiquetaPendiente(),
              if (fotosPendientes > 0) EtiquetaFotosPendientes(fotosPendientes),
              if (servicio.esperaIda) const EtiquetaEsperaIda(),
              Text(tipoDe(servicio), style: textos.bodyLarge?.copyWith(color: colorTexto)),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (servicio.estado != Estado.cancelado) ...[
                BarraDeAvance(servicio.estado, estadoPrevio: servicio.estadoPrevio),
                const SizedBox(height: 12),
              ],
              PlacaVehiculo(servicio.vehiculo),
              const SizedBox(height: 8),
              if (descripcion != null) Text(descripcion, style: textos.titleMedium),
              LineaHora(servicio, ahora: ahora),
              for (final aviso in avisos) ...[const SizedBox(height: 12), aviso],
            ],
          ),
        ),
      ],
    );
  }
}

/// "Hora: Hoy, 2:30 p. m.", con un reloj.
class LineaHora extends StatelessWidget {
  const LineaHora(this.servicio, {super.key, required this.ahora});

  final Servicio servicio;
  final DateTime ahora;

  @override
  Widget build(BuildContext context) => LineaConIcono(
    icono: Icons.schedule,
    child: Text(
      'Hora: ${textoProgramada(servicio.programadaPara, ahora: ahora)}',
      style: Theme.of(context).textTheme.bodyLarge,
    ),
  );
}

/// Un texto con un icono pequeño antes, a la altura de la primera línea.
class LineaConIcono extends StatelessWidget {
  const LineaConIcono({super.key, required this.icono, required this.child, this.color});

  final IconData icono;
  final Color? color;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final escala = MediaQuery.textScalerOf(context);
    // Crece con la letra (hasta 32 dp) y queda centrado en la primera línea (alto 1,4).
    final lado = escala.scale(20).clamp(20.0, 32.0);
    final arriba = (escala.scale(tamanoCuerpo) * 1.4 - lado) / 2;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: EdgeInsets.only(top: arriba < 0 ? 0 : arriba),
          child: Icon(icono, size: lado, color: color ?? context.colores.textoSecundario),
        ),
        const SizedBox(width: 8),
        Expanded(child: child),
      ],
    );
  }
}

/// Un lugar del servicio (recoger o entregar): dirección, contacto y los botones de un toque.
class SeccionLugar extends StatelessWidget {
  const SeccionLugar({
    super.key,
    required this.titulo,
    required this.lugar,
    required this.abrirEnlace,
    this.textoSinDatos = 'Sin datos.',
    this.mostrarUbicacion = false,
    this.vigente = false,
    this.enTrayecto = false,
  });

  final String titulo;
  final Lugar lugar;
  final AbrirEnlace abrirEnlace;
  final String textoSinDatos;

  /// Va dentro de un [Trayecto], que ya dibuja el punto: el título no lleva icono.
  final bool enTrayecto;

  /// En el detalle se muestran también las indicaciones que escribió logística. Un enlace a secas
  /// no: ya lo abre el botón de Maps.
  final bool mostrarUbicacion;

  /// Es a donde va ahora: el título lleva el color de acento y un marcador lleno.
  final bool vigente;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final colores = context.colores;
    final secundario = textos.bodyLarge?.copyWith(color: colores.textoSecundario);
    final ubicacion = lugar.ubicacion;
    final nombre = lugar.contactoNombre;
    final telefono = lugar.contactoTelefono;
    final colorTitulo = vigente ? colores.acento : colores.textoSecundario;
    final textoTitulo = Text(
      titulo,
      style: textos.labelLarge?.copyWith(color: colorTitulo, height: 1.4),
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (enTrayecto)
          textoTitulo
        else
          LineaConIcono(
            icono: vigente ? Icons.place : Icons.place_outlined,
            color: colorTitulo,
            child: textoTitulo,
          ),
        const SizedBox(height: 2),
        if (lugar.vacio)
          Text(textoSinDatos, style: secundario)
        else ...[
          Text(
            lugar.direccion ?? 'Sin dirección',
            // La dirección a donde va ahora es lo que más pesa después de la placa.
            style: vigente
                ? textos.titleLarge?.copyWith(fontSize: 22)
                : textos.titleMedium?.copyWith(height: 1.25),
          ),
          if (mostrarUbicacion && ubicacion != null && !esSoloEnlace(ubicacion)) ...[
            const SizedBox(height: 4),
            SelectableText(ubicacion, style: secundario),
          ],
          if (nombre != null) ...[
            const SizedBox(height: 4),
            Text(nombre, style: textos.bodyLarge?.copyWith(height: 1.3)),
          ],
          if (telefono != null) _Telefono(telefono, estilo: textos.bodyLarge),
          _FilaDeEnlaces(titulo: titulo, lugar: lugar, abrirEnlace: abrirEnlace),
        ],
      ],
    );
  }
}

/// El número en su propia línea y siempre entero: nunca se parte entre dos líneas.
class _Telefono extends StatelessWidget {
  const _Telefono(this.telefono, {this.estilo});

  final String telefono;
  final TextStyle? estilo;

  @override
  Widget build(BuildContext context) => FittedBox(
    fit: BoxFit.scaleDown,
    child: Text(
      telefonoLegible(telefono),
      maxLines: 1,
      softWrap: false,
      style: estilo?.copyWith(
        fontWeight: FontWeight.w500,
        height: 1.3,
        fontFeatures: const [FontFeature.tabularFigures()],
      ),
    ),
  );
}

/// El lugar al que no va ahora, en resumen: dónde es y con quién, sin botones (están en el detalle).
class LugarCompacto extends StatelessWidget {
  const LugarCompacto({
    super.key,
    required this.titulo,
    required this.lugar,
    this.textoSinDatos = 'Sin datos.',
  });

  final String titulo;
  final Lugar lugar;
  final String textoSinDatos;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final colores = context.colores;
    final secundario = textos.bodyMedium?.copyWith(color: colores.textoSecundario, height: 1.3);
    final nombre = lugar.contactoNombre;
    final telefono = lugar.contactoTelefono;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(titulo, style: secundario),
        if (lugar.vacio)
          Text(textoSinDatos, style: secundario)
        else ...[
          Text(
            lugar.direccion ?? 'Sin dirección',
            style: textos.bodyMedium?.copyWith(fontWeight: FontWeight.w500, height: 1.3),
          ),
          if (nombre != null || telefono != null)
            // Juntos si caben; si no, el número pasa entero a la línea siguiente.
            Wrap(
              spacing: 10,
              children: [
                if (nombre != null) Text(nombre, style: secundario),
                if (telefono != null) _Telefono(telefono, estilo: secundario),
              ],
            ),
        ],
      ],
    );
  }
}

/// En qué va una parada del [Trayecto].
enum _Parada { cumplida, vigente, pendiente }

/// Recoger y entregar como un solo recorrido: siempre en ese orden, unidos por una línea. La parada
/// a donde va ahora ([aEntregar] dice cuál) manda, con sus botones de un toque; la otra va en
/// resumen. La de recoger, ya cumplida, lleva un visto.
class Trayecto extends StatelessWidget {
  const Trayecto({
    super.key,
    required this.servicio,
    required this.aEntregar,
    required this.abrirEnlace,
  });

  final Servicio servicio;
  final bool aEntregar;
  final AbrirEnlace abrirEnlace;

  static const _sinDestino = 'Sin destino registrado.';

  Widget _lugar(String titulo, Lugar lugar, {required bool vigente, String? sinDatos}) => vigente
      ? SeccionLugar(
          key: const Key('lugar-vigente'),
          titulo: titulo,
          lugar: lugar,
          abrirEnlace: abrirEnlace,
          textoSinDatos: sinDatos ?? 'Sin datos.',
          vigente: true,
          enTrayecto: true,
        )
      : LugarCompacto(
          key: const Key('otro-lugar'),
          titulo: titulo,
          lugar: lugar,
          textoSinDatos: sinDatos ?? 'Sin datos.',
        );

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _FilaDeParada(
          parada: aEntregar ? _Parada.cumplida : _Parada.vigente,
          esPrimera: true,
          child: _lugar('Recoger en', servicio.origen, vigente: !aEntregar),
        ),
        _FilaDeParada(
          parada: aEntregar ? _Parada.vigente : _Parada.pendiente,
          esPrimera: false,
          child: _lugar('Entregar en', servicio.destino, vigente: aEntregar, sinDatos: _sinDestino),
        ),
      ],
    );
  }
}

/// Una parada con su punto a la altura del título y el tramo de línea que la une con la otra.
class _FilaDeParada extends StatelessWidget {
  const _FilaDeParada({required this.parada, required this.esPrimera, required this.child});

  final _Parada parada;
  final bool esPrimera;
  final Widget child;

  static const double _riel = 20;

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    final escala = MediaQuery.textScalerOf(context);
    // La mitad de la primera línea: la del título de la parada vigente es más alta.
    final centro = parada == _Parada.vigente ? escala.scale(18) * 0.7 : escala.scale(16) * 0.65;
    final punto = switch (parada) {
      _Parada.cumplida => Icon(Icons.check_circle, size: _riel, color: colores.textoSecundario),
      _Parada.vigente => _circulo(relleno: colores.acento, borde: colores.acento),
      _Parada.pendiente => _circulo(relleno: colores.superficie, borde: colores.pista),
    };
    return Stack(
      children: [
        Positioned(
          left: _riel / 2 - 1,
          width: 2,
          // Desde el borde del punto: el visto es calado y la línea se vería por dentro.
          top: esPrimera ? centro + 7 : 0,
          bottom: esPrimera ? 0 : null,
          height: esPrimera ? null : centro,
          child: ColoredBox(color: colores.pista),
        ),
        Positioned(
          left: 0,
          top: centro - _riel / 2,
          width: _riel,
          height: _riel,
          child: ExcludeSemantics(child: Center(child: punto)),
        ),
        Padding(
          padding: EdgeInsets.only(left: _riel + 10, bottom: esPrimera ? 16 : 0),
          child: SizedBox(width: double.infinity, child: child),
        ),
      ],
    );
  }

  Widget _circulo({required Color relleno, required Color borde}) => Container(
    width: 14,
    height: 14,
    decoration: BoxDecoration(
      color: relleno,
      shape: BoxShape.circle,
      border: Border.all(color: borde, width: 2),
    ),
  );
}

/// Llamar, Maps y Waze: del mismo ancho y en una sola fila. Con letra tan grande que un nombre no
/// cabe en su tercio, pasan a las filas que hagan falta.
class _FilaDeEnlaces extends StatelessWidget {
  const _FilaDeEnlaces({required this.titulo, required this.lugar, required this.abrirEnlace});

  final String titulo;
  final Lugar lugar;
  final AbrirEnlace abrirEnlace;

  static const double _separacion = 8;

  @override
  Widget build(BuildContext context) {
    final llamar = enlaceLlamar(lugar.contactoTelefono);
    final maps = enlaceGoogleMaps(lugar);
    final waze = enlaceWaze(lugar);
    final botones = [
      if (llamar != null)
        _BotonEnlace(
          icono: Icons.call,
          texto: 'Llamar',
          descripcion: 'Llamar a ${lugar.contactoNombre ?? 'el contacto'}',
          enlace: llamar,
          abrirEnlace: abrirEnlace,
          siFalla: 'No se pudo abrir el marcador del teléfono.',
        ),
      if (maps != null)
        _BotonEnlace(
          icono: Icons.map_outlined,
          texto: 'Maps',
          descripcion: 'Abrir $titulo en Google Maps',
          enlace: maps,
          abrirEnlace: abrirEnlace,
          siFalla: 'No se pudo abrir Google Maps ni el navegador.',
        ),
      if (waze != null)
        _BotonEnlace(
          icono: Icons.navigation_outlined,
          texto: 'Waze',
          descripcion: 'Abrir $titulo en Waze',
          enlace: waze,
          abrirEnlace: abrirEnlace,
          siFalla: 'No se pudo abrir Waze ni el navegador.',
        ),
    ];
    if (botones.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: LayoutBuilder(
        builder: (context, medidas) {
          final tercio = (medidas.maxWidth - _separacion * 2) / 3;
          final caben = botones.every((boton) => boton.anchoMinimo(context) <= tercio);
          if (!caben) return Wrap(spacing: _separacion, runSpacing: _separacion, children: botones);
          return Row(
            children: [
              for (final (i, boton) in botones.indexed) ...[
                if (i > 0) const SizedBox(width: _separacion),
                Expanded(child: boton),
              ],
            ],
          );
        },
      ),
    );
  }
}

class _BotonEnlace extends StatelessWidget {
  const _BotonEnlace({
    required this.icono,
    required this.texto,
    required this.descripcion,
    required this.enlace,
    required this.abrirEnlace,
    required this.siFalla,
  });

  final IconData icono;
  final String texto;
  final String descripcion;
  final Uri enlace;
  final AbrirEnlace abrirEnlace;
  final String siFalla;

  static const _margen = EdgeInsets.symmetric(horizontal: 8, vertical: 6);

  static TextStyle? _estilo(BuildContext context) =>
      Theme.of(context).textTheme.labelLarge?.copyWith(fontSize: 17, height: 1.2);

  /// Lo que ocupa con el nombre entero en una línea, al tamaño de letra del celular.
  double anchoMinimo(BuildContext context) {
    final medida = TextPainter(
      text: TextSpan(text: texto, style: _estilo(context)),
      textScaler: MediaQuery.textScalerOf(context),
      textDirection: TextDirection.ltr,
      maxLines: 1,
    )..layout();
    final ancho = medida.width;
    medida.dispose();
    return ancho + _margen.horizontal;
  }

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    return OutlinedButton(
      // Suave y sin borde: el azul lleno es solo del botón que marca el paso.
      style: OutlinedButton.styleFrom(
        backgroundColor: colores.acentoFondo,
        foregroundColor: colores.sobreAcentoFondo,
        side: BorderSide.none,
        minimumSize: const Size(72, 60),
        padding: _margen,
        textStyle: _estilo(context),
      ),
      onPressed: () async {
        final mensajero = ScaffoldMessenger.maybeOf(context);
        final abierto = await abrirEnlace(enlace);
        if (!abierto) mensajero?.showSnackBar(SnackBar(content: Text(siFalla)));
      },
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icono, size: 24),
          const SizedBox(height: 2),
          Text(texto, semanticsLabel: descripcion, maxLines: 1, softWrap: false),
        ],
      ),
    );
  }
}

/// Una línea "Etiqueta: valor" del detalle.
class FilaDato extends StatelessWidget {
  const FilaDato(this.etiqueta, this.valor, {super.key});

  final String etiqueta;
  final String valor;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Text.rich(
        TextSpan(
          children: [
            TextSpan(
              text: '$etiqueta: ',
              style: textos.bodyLarge?.copyWith(color: context.colores.textoSecundario),
            ),
            TextSpan(text: valor, style: textos.bodyLarge),
          ],
        ),
      ),
    );
  }
}

/// Lo que dice la franja sin señal en el detalle y en la pantalla del paso.
const String textoSinSenalAlMarcar = 'Sin conexión. Lo que marque se envía cuando vuelva la señal.';

/// El aviso de que no hay señal, arriba de la pantalla y fuera de lo que se desplaza: sigue a la
/// vista aunque el conductor baje por la lista. Aparece y desaparece cambiando de alto, sin saltos.
/// Se anuncia a TalkBack al aparecer, con el texto completo.
///
/// Con letra muy grande no pasa de la cuarta parte del alto de la pantalla, para que quede espacio
/// para el contenido: si el texto no cabe, se desplaza dentro de la franja.
class FranjaSinSenal extends StatefulWidget {
  const FranjaSinSenal({super.key, required this.visible, required this.texto});

  /// Solo sin conexión (`lista.sinConexion`).
  final bool visible;
  final String texto;

  @override
  State<FranjaSinSenal> createState() => _FranjaSinSenalState();
}

class _FranjaSinSenalState extends State<FranjaSinSenal> {
  /// Propio de la franja: la barra y el texto se desplazan juntos, sin tocar el de la pantalla.
  final _desplazamiento = ScrollController();

  @override
  void dispose() {
    _desplazamiento.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    return TamanoAnimado(
      child: !widget.visible
          ? const SizedBox(width: double.infinity)
          : Semantics(
              liveRegion: true,
              container: true,
              label: widget.texto,
              excludeSemantics: true,
              child: Container(
                key: const Key('franja-sin-senal'),
                width: double.infinity,
                constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.25),
                decoration: BoxDecoration(
                  color: colores.avisoFondo,
                  border: Border(bottom: BorderSide(color: colores.aviso)),
                ),
                // Solo se desplaza si el texto no cabe, y solo entonces se ve la barra que avisa
                // que sigue; a escala normal se ve igual.
                child: Scrollbar(
                  controller: _desplazamiento,
                  thumbVisibility: true,
                  child: SingleChildScrollView(
                    controller: _desplazamiento,
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(Icons.cloud_off_outlined, size: 22, color: colores.aviso),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            widget.texto,
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(color: colores.texto),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
    );
  }
}

/// Una pantalla con la [FranjaSinSenal] fija arriba y [child] debajo, en el resto del alto.
class ConFranjaSinSenal extends StatelessWidget {
  const ConFranjaSinSenal({
    super.key,
    required this.visible,
    required this.texto,
    required this.child,
  });

  final bool visible;
  final String texto;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        FranjaSinSenal(visible: visible, texto: texto),
        Expanded(child: child),
      ],
    );
  }
}
