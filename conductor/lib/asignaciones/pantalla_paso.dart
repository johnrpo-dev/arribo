// La pantalla de un Recogido o de un Entregado: las fotos de evidencia y el nombre de quien entrega
// o recibe el vehículo. Solo con el mínimo de fotos y el nombre se guarda el evento. En un Recogido
// de un vehículo sin placa ni VIN (o un desvare sin placa), con la configuración "placa/VIN al
// recoger", el conductor además los digita (1a-13b) y viajan en el evento.
//
// Todo lo que el conductor hace aquí queda en la base local a medida que avanza (el paso, cada
// foto, el nombre, la placa y el VIN como van escritos), y la ruta es restaurable: si Android mata
// la app al abrir la cámara, al volver la pantalla se arma otra vez desde la base y recibe la foto
// que quedó sin entregar. Las fotos se muestran como miniaturas decodificadas en pequeño
// (`cacheWidth`), nunca la imagen completa.

import 'dart:async';
import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../cola/cola_eventos.dart';
import '../comunes.dart';
import '../formato.dart';
import '../fotos/camara.dart';
import '../fotos/foto.dart';
import '../tema.dart';
import '../vibracion.dart';
import 'componentes.dart';
import 'estados.dart';
import 'lista_asignaciones.dart';
import 'requisitos.dart';
import 'servicio.dart';

/// Cuánto se espera a que el celular diga si quedó una foto sin entregar.
const Duration esperaDeFotoPerdida = Duration(seconds: 5);

/// Ruta de la pantalla; el argumento es `{'id': <servicio>, 'destino': 'recogido' | 'entregado'}`.
const String rutaPaso = '/paso';

/// Los argumentos de [rutaPaso] (un mapa, para que la ruta se pueda restaurar).
Map<String, Object> argumentosDePaso({required int servicioId, required String destino}) => {
  'id': servicioId,
  'destino': destino,
};

class PantallaPaso extends StatefulWidget {
  const PantallaPaso({
    super.key,
    required this.servicioId,
    required this.destino,
    required this.lista,
    required this.camara,
    this.reloj = DateTime.now,
  });

  final int servicioId;

  /// `recogido` o `entregado`.
  final String destino;
  final ListaAsignaciones lista;
  final Camara camara;
  final DateTime Function() reloj;

  @override
  State<PantallaPaso> createState() => _PantallaPasoState();
}

class _PantallaPasoState extends State<PantallaPaso> {
  final _nombre = TextEditingController();
  final _placa = TextEditingController();
  final _vin = TextEditingController();

  /// El paso como está en la base; null mientras se lee (o sin conductor).
  PasoEnCurso? _paso;
  bool _cargando = true;

  /// Con la cámara o la galería abierta, o guardando: no se aceptan más toques.
  bool _ocupado = false;

  /// Lo que faltaba la última vez que intentó marcar.
  List<String> _faltantes = const [];

  /// Dónde está en pantalla lo que falta, para traerlo a la vista al tocar "Marcar …".
  final _avisoDeFaltantes = GlobalKey();

  /// Un problema con la cámara o con la foto que se acaba de tomar.
  String? _aviso;

  /// La última escritura del nombre, la placa o el VIN en la base: se espera antes de abrir la
  /// cámara o de marcar.
  Future<void> _guardado = Future.value();

  VoidCallback? _esperaDeLaLista;

  @override
  void initState() {
    super.initState();
    _cargar();
  }

  @override
  void dispose() {
    final espera = _esperaDeLaLista;
    if (espera != null) widget.lista.removeListener(espera);
    _nombre.dispose();
    _placa.dispose();
    _vin.dispose();
    super.dispose();
  }

  /// La lista sale de la base local; al restaurar la app puede no estar leída todavía.
  Future<void> _listaCargada() {
    if (widget.lista.cargada) return Future.value();
    final lista = Completer<void>();
    void oir() {
      if (!widget.lista.cargada) return;
      widget.lista.removeListener(oir);
      _esperaDeLaLista = null;
      lista.complete();
    }

    _esperaDeLaLista = oir;
    widget.lista.addListener(oir);
    return lista.future;
  }

  Future<void> _cargar() async {
    await _listaCargada();
    if (!mounted) return;
    final conductor = widget.lista.sesion.conductor;
    final servicio = widget.lista.servicio(widget.servicioId);
    final almacen = widget.lista.fotos.almacen;
    PasoEnCurso? paso;
    if (conductor != null && servicio != null && puedeMarcar(servicio.estado, widget.destino)) {
      // Lo guardado (fotos y nombre) se ve de inmediato.
      paso = await almacen.abrirPaso(
        conductorId: conductor.id,
        servicioId: widget.servicioId,
        destino: widget.destino,
        hora: widget.reloj(),
      );
    }
    if (!mounted) return;
    setState(() {
      _paso = paso;
      _nombre.text = paso?.nombreQuien ?? '';
      _placa.text = paso?.placaDigitada ?? '';
      _vin.text = paso?.vinDigitado ?? '';
      _cargando = false;
      // Hasta saber si quedó una foto sin entregar no se abre la cámara ni se marca el paso.
      _ocupado = paso != null;
    });
    if (paso == null) return;
    try {
      await _recibirFotosPerdidas();
    } finally {
      await _releer();
      if (mounted) setState(() => _ocupado = false);
    }
  }

  /// Si Android mató la app con la cámara o la galería abierta, las fotos llegan ahora y se agregan
  /// al paso desde el que se abrió. Si el celular no responde a tiempo, no se toca nada: se
  /// recibirán la próxima vez que se abra esta pantalla.
  Future<void> _recibirFotosPerdidas() async {
    final rutas = await widget.camara
        .recuperarFotosPerdidas()
        .then<List<String>?>((rutas) => rutas)
        .timeout(esperaDeFotoPerdida, onTimeout: () => null);
    if (rutas == null) return;
    await widget.lista.fotos.almacen.entregarFotosPerdidas(rutas, hora: widget.reloj());
  }

  Future<void> _releer() async {
    final paso = _paso;
    if (paso == null) return;
    final leido = await widget.lista.fotos.almacen.leerPaso(
      conductorId: paso.conductorId,
      servicioId: paso.servicioId,
      destino: paso.destino,
    );
    if (mounted && leido != null) setState(() => _paso = leido);
  }

  void _alEscribirNombre(String texto) {
    final paso = _paso;
    if (paso == null) return;
    _guardado = widget.lista.fotos.almacen.guardarNombre(paso, texto);
    if (_faltantes.isNotEmpty) setState(() => _faltantes = const []);
  }

  void _alEscribirPlaca(String texto) {
    final paso = _paso;
    if (paso == null) return;
    _guardado = widget.lista.fotos.almacen.guardarIdentificacion(paso, placa: texto);
    if (_faltantes.isNotEmpty) setState(() => _faltantes = const []);
  }

  void _alEscribirVin(String texto) {
    final paso = _paso;
    if (paso == null) return;
    _guardado = widget.lista.fotos.almacen.guardarIdentificacion(paso, vin: texto);
    if (_faltantes.isNotEmpty) setState(() => _faltantes = const []);
  }

  /// Muestra lo que falta y lo trae a la vista: con el teclado, letra grande o muchas fotos, el
  /// mensaje quedaría más abajo de lo que se ve.
  void _mostrarFaltantes(List<String> faltantes) {
    setState(() => _faltantes = faltantes);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final aviso = _avisoDeFaltantes.currentContext;
      if (!mounted || aviso == null || !aviso.mounted) return;
      Scrollable.ensureVisible(aviso, alignment: 1, duration: duracionDeTransicion(aviso));
    });
  }

  /// Los datos que la pantalla pide digitar en este paso, o null si ninguno.
  ({bool placa, bool vin})? _porDigitar(Servicio? servicio) =>
      servicio == null || widget.destino != Estado.recogido
      ? null
      : widget.lista.identificacionPorDigitar(servicio);

  Future<void> _tomarFoto() => _agregarFotos(() async => [?await widget.camara.tomarFoto()]);

  Future<void> _elegirFotos() => _agregarFotos(widget.camara.elegirFotos);

  /// Abre la cámara o la galería con [pedir] y agrega al paso lo que entregue. Una foto que no
  /// sirve no impide agregar las demás.
  Future<void> _agregarFotos(Future<List<String>> Function() pedir) async {
    final paso = _paso;
    if (_ocupado || paso == null) return;
    final almacen = widget.lista.fotos.almacen;
    setState(() {
      _ocupado = true;
      _aviso = null;
      _faltantes = const [];
    });
    try {
      // Antes de abrirla todo queda en la base: desde aquí Android puede matar la app.
      await _guardado;
      await almacen.camaraAbierta(paso, hora: widget.reloj());
      final List<String> rutas;
      try {
        rutas = await pedir();
      } catch (_) {
        await almacen.camaraCerrada(paso);
        rethrow;
      }
      final malas = <FotoNoValida>[];
      for (final ruta in rutas) {
        try {
          await almacen.agregarFoto(paso, ruta, hora: widget.reloj());
        } on FotoNoValida catch (error) {
          malas.add(error);
        }
      }
      if (malas.length == rutas.length) await almacen.camaraCerrada(paso);
      if (malas.isNotEmpty) {
        vibrarBloqueo();
        _aviso = malas.length == 1
            ? malas.single.mensaje
            : '${malas.length} fotos no se agregaron. ${malas.first.mensaje}';
      } else if (rutas.isNotEmpty) {
        vibrarAtencion();
      }
    } on ErrorDeCamara catch (error) {
      vibrarBloqueo();
      _aviso = error.mensaje;
    } finally {
      await _releer();
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<void> _quitarFoto(FotoLocal foto, int numero) async {
    if (_ocupado) return;
    final quitar = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('¿Quitar la foto $numero?'),
        content: const Text('La foto sale de este paso. Puede agregar otra.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancelar'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Quitar foto'),
          ),
        ],
      ),
    );
    if (quitar != true) return;
    await widget.lista.fotos.almacen.quitarFoto(foto);
    await _releer();
  }

  Future<void> _marcar(int minimoFotos) async {
    final paso = _paso;
    if (_ocupado || paso == null) return;
    final nombre = _nombre.text.trim();
    final servicio = widget.lista.servicio(widget.servicioId);
    final porDigitar = _porDigitar(servicio);
    final placa = porDigitar?.placa ?? false ? _placa.text : '';
    final vin = porDigitar?.vin ?? false ? _vin.text : '';
    final faltantes = [
      if (servicio != null && porDigitar != null)
        ...faltantesDeIdentificacion(servicio, placaDigitada: placa, vinDigitado: vin),
      ...faltantesDelPaso(
        destino: paso.destino,
        fotos: paso.fotos.length,
        minimoFotos: minimoFotos,
        nombreQuien: nombre,
      ),
    ];
    if (faltantes.isNotEmpty) {
      vibrarBloqueo();
      _mostrarFaltantes(faltantes);
      return;
    }
    setState(() => _ocupado = true);
    try {
      await _guardado;
      // Primero queda guardado en la cola, con sus fotos; después se cierra la pantalla.
      await widget.lista.confirmarPaso(
        paso,
        nombreQuien: nombre,
        placaDigitada: placa,
        vinDigitado: vin,
      );
      vibrarPasoGuardado();
      if (mounted) Navigator.of(context).pop();
    } on ToqueNoValido catch (error) {
      vibrarBloqueo();
      if (mounted) _mostrarFaltantes([error.mensaje]);
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final paso = nombreEstado(widget.destino);
    return ListenableBuilder(
      listenable: widget.lista,
      builder: (context, _) {
        final servicio = widget.lista.cargada ? widget.lista.servicio(widget.servicioId) : null;
        final enCurso = _paso;
        final minimoFotos = widget.lista.configuracion?.minimoPara(widget.destino) ?? 0;
        // Mientras falten fotos manda "Elegir de la galería" (lleno); con todas, "Marcar …". Los otros quedan con
        // borde, pero siempre responde: "Marcar …" dice qué falta.
        final faltanFotos = (enCurso?.fotos.length ?? 0) < minimoFotos;
        final alMarcar = _ocupado ? null : () => _marcar(minimoFotos);
        final textoDeMarcar = Text('Marcar $paso', textAlign: TextAlign.center);
        final listo = !_cargando && servicio != null && enCurso != null;
        return Scaffold(
          appBar: AppBar(title: Text('Marcar $paso')),
          // Sin señal, el aviso queda fijo arriba, fuera de lo que se desplaza.
          body: ConFranjaSinSenal(
            visible: widget.lista.sinConexion,
            texto: textoSinSenalAlMarcar,
            child: _cargando
                ? const Cargando('Preparando el paso…')
                : !listo
                ? _SinPaso(paso: paso, enLaLista: servicio != null)
                : _Contenido(
                    servicio: servicio,
                    paso: enCurso,
                    minimoFotos: minimoFotos,
                    porDigitar: _porDigitar(servicio),
                    placa: _placa,
                    vin: _vin,
                    nombre: _nombre,
                    ocupado: _ocupado,
                    aviso: _aviso,
                    faltantes: _faltantes,
                    claveDeFaltantes: _avisoDeFaltantes,
                    alEscribirPlaca: _alEscribirPlaca,
                    alEscribirVin: _alEscribirVin,
                    alEscribirNombre: _alEscribirNombre,
                    alElegirFotos: _elegirFotos,
                    alTomarFoto: _tomarFoto,
                    alQuitarFoto: _quitarFoto,
                  ),
          ),
          bottomNavigationBar: !listo
              ? null
              : Material(
                  color: context.colores.superficie,
                  shape: Border(top: BorderSide(color: context.colores.bordeSuave)),
                  child: SafeArea(
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
                      child: faltanFotos
                          ? OutlinedButton(
                              key: const Key('confirmar'),
                              style: estiloBotonPrincipal(context),
                              onPressed: alMarcar,
                              child: textoDeMarcar,
                            )
                          : FilledButton(
                              key: const Key('confirmar'),
                              style: estiloBotonPrincipal(context),
                              onPressed: alMarcar,
                              child: textoDeMarcar,
                            ),
                    ),
                  ),
                ),
        );
      },
    );
  }
}

/// El paso no se puede preparar: el servicio salió de la lista, o ese paso ya no es el que sigue
/// (por ejemplo, ya se marcó).
class _SinPaso extends StatelessWidget {
  const _SinPaso({required this.paso, required this.enLaLista});

  final String paso;
  final bool enLaLista;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          enLaLista
              ? '$paso ya no es el paso que sigue en este servicio. Vuelva al servicio.'
              : 'Este servicio ya no está en su lista.',
          style: Theme.of(context).textTheme.bodyLarge,
          textAlign: TextAlign.center,
        ),
      ],
    );
  }
}

class _Contenido extends StatelessWidget {
  const _Contenido({
    required this.servicio,
    required this.paso,
    required this.minimoFotos,
    required this.porDigitar,
    required this.placa,
    required this.vin,
    required this.nombre,
    required this.ocupado,
    required this.aviso,
    required this.faltantes,
    required this.claveDeFaltantes,
    required this.alEscribirPlaca,
    required this.alEscribirVin,
    required this.alEscribirNombre,
    required this.alElegirFotos,
    required this.alTomarFoto,
    required this.alQuitarFoto,
  });

  final Servicio servicio;
  final PasoEnCurso paso;
  final int minimoFotos;

  /// Los datos de identificación que el conductor debe digitar; null si ninguno.
  final ({bool placa, bool vin})? porDigitar;
  final TextEditingController placa;
  final TextEditingController vin;
  final TextEditingController nombre;
  final bool ocupado;
  final String? aviso;
  final List<String> faltantes;
  final GlobalKey claveDeFaltantes;
  final ValueChanged<String> alEscribirPlaca;
  final ValueChanged<String> alEscribirVin;
  final ValueChanged<String> alEscribirNombre;
  final VoidCallback alElegirFotos;
  final VoidCallback alTomarFoto;
  final void Function(FotoLocal foto, int numero) alQuitarFoto;

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final descripcion = servicio.vehiculo.descripcion;
    final fotos = paso.fotos;
    final faltanFotos = fotos.length < minimoFotos;
    final alElegir = ocupado ? null : alElegirFotos;
    const iconoDeGaleria = Icon(Icons.photo_library_outlined);
    const textoDeElegir = Text('Elegir de la galería', textAlign: TextAlign.center);
    final porDigitar = this.porDigitar;
    // Pocos elementos: todos se construyen (no una lista perezosa). Los botones de las fotos
    // van después de las casillas y no cambian de sitio con cada foto: las que exige el paso están
    // dibujadas desde el principio.
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              PlacaVehiculo(servicio.vehiculo, compacta: true),
              if (descripcion != null) Text(descripcion, style: textos.titleMedium),
            ],
          ),
          const SizedBox(height: 16),
          if (porDigitar != null) ...[
            Text('Identificación del vehículo', style: textos.titleMedium),
            const SizedBox(height: 4),
            Text(
              porDigitar.vin
                  ? 'Este servicio no tiene placa ni VIN. Escriba al menos uno, como se ve en '
                        'el vehículo.'
                  : 'Un desvare exige la placa y este servicio no la tiene. Escríbala como se '
                        've en el vehículo.',
              key: const Key('pide-identificacion'),
              style: textos.bodyLarge,
            ),
            if (porDigitar.placa) ...[
              const SizedBox(height: 12),
              _CampoIdentificacion(
                key: const Key('placa-digitada'),
                controlador: placa,
                etiqueta: 'Placa',
                alEscribir: alEscribirPlaca,
              ),
            ],
            if (porDigitar.vin) ...[
              const SizedBox(height: 12),
              _CampoIdentificacion(
                key: const Key('vin-digitado'),
                controlador: vin,
                etiqueta: 'VIN',
                alEscribir: alEscribirVin,
              ),
            ],
            const SizedBox(height: 24),
          ],
          Text(
            textoDeFotos(fotos.length, minimoFotos),
            key: const Key('cuenta-fotos'),
            style: textos.titleLarge?.copyWith(fontWeight: FontWeight.w700),
          ),
          if (fotos.isNotEmpty || minimoFotos > 0) ...[
            const SizedBox(height: 12),
            // Cuatro por fila (el mínimo de siempre), sin que ninguna quede sola en la siguiente.
            LayoutBuilder(
              builder: (context, medidas) {
                const separacion = 8.0;
                final lado = ((medidas.maxWidth - separacion * 3) / 4).floorToDouble().clamp(
                  0.0,
                  MiniaturaFoto.ladoMaximo,
                );
                return Wrap(
                  spacing: separacion,
                  runSpacing: separacion,
                  children: [
                    for (final (posicion, foto) in fotos.indexed)
                      MiniaturaFoto(
                        key: ValueKey(foto.id),
                        foto: foto,
                        numero: posicion + 1,
                        lado: lado,
                        alTocar: ocupado ? null : () => alQuitarFoto(foto, posicion + 1),
                      ),
                    for (var numero = fotos.length + 1; numero <= minimoFotos; numero++)
                      CasillaDeFoto(numero, lado: lado, sigue: numero == fotos.length + 1),
                  ],
                );
              },
            ),
          ],
          const SizedBox(height: 16),
          // Primero la galería: ahí están las fotos con marca de agua.
          if (faltanFotos)
            FilledButton.icon(
              key: const Key('elegir-fotos'),
              style: estiloBotonPrincipal(context),
              onPressed: alElegir,
              icon: iconoDeGaleria,
              label: textoDeElegir,
            )
          else
            OutlinedButton.icon(
              key: const Key('elegir-fotos'),
              style: estiloBotonPrincipal(context),
              onPressed: alElegir,
              icon: iconoDeGaleria,
              label: textoDeElegir,
            ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            key: const Key('tomar-foto'),
            style: estiloBotonPrincipal(context),
            onPressed: ocupado ? null : alTomarFoto,
            icon: const Icon(Icons.photo_camera_outlined),
            label: const Text('Tomar foto'),
          ),
          if (aviso != null) ...[
            const SizedBox(height: 12),
            Recuadro(aviso!, tipo: TipoRecuadro.error),
          ],
          const SizedBox(height: 20),
          // La etiqueta va encima del campo, no adentro: es larga y con letra grande se cortaba.
          // TalkBack la lee junto con el campo.
          MergeSemantics(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(etiquetaDeQuien(paso.destino), style: textos.titleMedium),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('nombre-quien'),
                  controller: nombre,
                  style: textos.bodyLarge,
                  textCapitalization: TextCapitalization.words,
                  textInputAction: TextInputAction.done,
                  onChanged: alEscribirNombre,
                ),
              ],
            ),
          ),
          if (faltantes.isNotEmpty)
            Padding(
              key: claveDeFaltantes,
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Recuadro(
                faltantes.join(' '),
                key: const Key('faltantes'),
                tipo: TipoRecuadro.error,
              ),
            ),
        ],
      ),
    );
  }
}

/// Una placa o un VIN como se leen en el vehículo: en mayúsculas y sin autocorrección.
class _CampoIdentificacion extends StatelessWidget {
  const _CampoIdentificacion({
    super.key,
    required this.controlador,
    required this.etiqueta,
    required this.alEscribir,
  });

  final TextEditingController controlador;
  final String etiqueta;
  final ValueChanged<String> alEscribir;

  @override
  Widget build(BuildContext context) => TextField(
    controller: controlador,
    style: Theme.of(context).textTheme.bodyLarge,
    textCapitalization: TextCapitalization.characters,
    autocorrect: false,
    enableSuggestions: false,
    textInputAction: TextInputAction.next,
    decoration: InputDecoration(labelText: etiqueta),
    onChanged: alEscribir,
  );
}

/// "Lleva 2 de 4 fotos." o, sin mínimo, "Lleva 2 fotos. No son obligatorias."
String textoDeFotos(int fotos, int minimoFotos) {
  final cuantas = fotos == 1 ? '1 foto' : '$fotos fotos';
  if (minimoFotos <= 0) return 'Lleva $cuantas. No son obligatorias.';
  return fotos >= minimoFotos
      ? 'Lleva $cuantas. El mínimo es $minimoFotos.'
      : 'Lleva $fotos de $minimoFotos fotos.';
}

/// Una foto en pequeño. La imagen se decodifica ya reducida al tamaño en que se muestra
/// (`cacheWidth`): la foto completa nunca se carga en memoria.
class MiniaturaFoto extends StatelessWidget {
  const MiniaturaFoto({
    super.key,
    required this.foto,
    required this.numero,
    this.lado = ladoMaximo,
    this.alTocar,
  });

  /// Lado más grande de una miniatura, en puntos de pantalla: al que se decodifica la foto.
  static const double ladoMaximo = 96;

  /// Lado con que se muestra.
  final double lado;

  final FotoLocal foto;
  final int numero;
  final VoidCallback? alTocar;

  @override
  Widget build(BuildContext context) {
    final pixeles = (ladoMaximo * MediaQuery.devicePixelRatioOf(context)).round();
    return Semantics(
      button: alTocar != null,
      label: 'Foto $numero. Toque para quitarla.',
      excludeSemantics: true,
      onTap: alTocar,
      child: InkWell(
        onTap: alTocar,
        child: ClipRRect(
          borderRadius: const BorderRadius.all(Radius.circular(radioControl)),
          child: Stack(
            children: [
              // Mientras se lee la foto, la casilla ya se ve ocupada.
              Positioned.fill(child: ColoredBox(color: context.colores.borde)),
              Image.file(
                File(foto.ruta),
                width: lado,
                height: lado,
                fit: BoxFit.cover,
                cacheWidth: pixeles,
                excludeFromSemantics: true,
                errorBuilder: (context, error, stackTrace) => Container(
                  width: lado,
                  height: lado,
                  alignment: Alignment.center,
                  child: Icon(Icons.broken_image_outlined, color: context.colores.texto),
                ),
              ),
              // Sobre la foto, que puede ser de cualquier color: siempre blanco sobre oscuro.
              Positioned(
                left: 0,
                bottom: 0,
                child: Container(
                  constraints: const BoxConstraints(minWidth: 28),
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  alignment: Alignment.center,
                  decoration: const BoxDecoration(
                    color: colorMarca,
                    borderRadius: BorderRadius.only(topRight: Radius.circular(radioControl)),
                  ),
                  child: _NumeroDeFoto(numero, color: colorSobreMarca),
                ),
              ),
              // Se ve que la foto se puede quitar; el toque sirve en toda la miniatura.
              Positioned(
                top: 4,
                right: 4,
                child: Container(
                  width: 30,
                  height: 30,
                  decoration: BoxDecoration(
                    color: colorMarca,
                    shape: BoxShape.circle,
                    border: Border.all(color: colorSobreMarca, width: 1.5),
                  ),
                  child: const Icon(Icons.close, size: 20, color: colorSobreMarca),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// El lugar de una foto que falta, del tamaño de su miniatura y con su número. [sigue]: es la
/// próxima en llenarse (borde del color de acento). No se toca: las fotos se agregan con los botones.
class CasillaDeFoto extends StatelessWidget {
  const CasillaDeFoto(
    this.numero, {
    super.key,
    this.lado = MiniaturaFoto.ladoMaximo,
    this.sigue = false,
  });

  final int numero;
  final double lado;
  final bool sigue;

  @override
  Widget build(BuildContext context) {
    final colores = context.colores;
    final color = sigue ? colores.acento : colores.textoSecundario;
    // TalkBack ya lee cuántas faltan en "Lleva 2 de 4 fotos.".
    return ExcludeSemantics(
      child: Container(
        width: lado,
        height: lado,
        decoration: BoxDecoration(
          color: colores.superficie,
          border: Border.all(color: sigue ? colores.acento : colores.pista, width: sigue ? 2 : 1.5),
          borderRadius: const BorderRadius.all(Radius.circular(radioControl)),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.photo_outlined, size: 28, color: color),
            const SizedBox(height: 2),
            _NumeroDeFoto(numero, color: color),
          ],
        ),
      ),
    );
  }
}

/// El número de una foto o de una casilla. Crece poco con la letra del celular: la casilla mide
/// siempre lo mismo.
class _NumeroDeFoto extends StatelessWidget {
  const _NumeroDeFoto(this.numero, {required this.color});

  final int numero;
  final Color color;

  @override
  Widget build(BuildContext context) => Text(
    '$numero',
    textScaler: MediaQuery.textScalerOf(context).clamp(maxScaleFactor: 1.5),
    style: Theme.of(context).textTheme.labelMedium?.copyWith(color: color, height: 1.2),
  );
}
