// Pantalla de ingreso: celular y PIN de 6 dígitos. Los errores son los textos del servidor
// (`detalle`); la app no agrega ni revela nada más (por ejemplo, si el celular existe).

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../actualizacion.dart';
import '../api.dart';
import '../asignaciones/enlaces.dart';
import '../cola/evento.dart';
import '../cola/sincronizador.dart';
import '../comunes.dart';
import '../formato.dart';
import '../tema.dart';
import '../version.dart';
import 'sesion.dart';

/// Campos más altos que los demás de la app: aquí solo hay dos.
const _margenDeCampo = EdgeInsets.symmetric(horizontal: 16, vertical: 21);

final _seisDigitos = RegExp(r'^\d{6}$');

/// Vacío si el PIN sirve; si no, el texto del error.
String? validarPin(String? pin) =>
    pin != null && _seisDigitos.hasMatch(pin) ? null : 'El PIN tiene 6 dígitos.';

String? validarCelular(String? celular) =>
    celular == null || celular.trim().isEmpty ? 'Escriba su número de celular.' : null;

/// "Hay 2 cambios sin enviar de Ana Gómez. Se envían cuando Ana Gómez ingrese de nuevo en este
/// celular."
String textoPendientesAlIngresar(PendientesDeConductor pendientes) {
  final quien = pendientes.nombre ?? 'otro conductor';
  return pendientes.cantidad == 1
      ? 'Hay 1 cambio sin enviar de $quien. Se envía cuando $quien ingrese de nuevo en este celular.'
      : 'Hay ${pendientes.cantidad} cambios sin enviar de $quien. '
            'Se envían cuando $quien ingrese de nuevo en este celular.';
}

class PantallaIngreso extends StatefulWidget {
  const PantallaIngreso({
    super.key,
    required this.sesion,
    this.sincronizador,
    this.servidor = servidorConfigurado,
    this.reloj = DateTime.now,
    this.version,
    this.abrirEnlace = abrirEnlaceExterno,
  });

  final Sesion sesion;

  /// Para avisar de los cambios que quedaron sin enviar en este celular (por ejemplo, tras un 401):
  /// salen cuando quien los hizo vuelva a ingresar.
  final Sincronizador? sincronizador;

  /// Se muestra pequeño al final, para confirmar a qué servidor apunta la app.
  final String servidor;
  final DateTime Function() reloj;

  /// Con él se avisa si hay una versión nueva de la app.
  final RevisorDeVersion? version;
  final AbrirEnlace abrirEnlace;

  @override
  State<PantallaIngreso> createState() => _PantallaIngresoState();
}

class _PantallaIngresoState extends State<PantallaIngreso> {
  final _formulario = GlobalKey<FormState>();
  late final _celular = TextEditingController(text: widget.sesion.conductor?.celular ?? '');
  final _pin = TextEditingController();
  final _focoPin = FocusNode();

  bool _enviando = false;
  bool _verPin = false;
  String? _error;
  Map<String, List<String>> _erroresDeCampo = const {};
  DateTime? _bloqueadoHasta;
  Timer? _finDelBloqueo;

  bool get _bloqueado => _bloqueadoHasta != null;

  @override
  void initState() {
    super.initState();
    widget.sincronizador?.cargar();
  }

  @override
  void dispose() {
    _finDelBloqueo?.cancel();
    _celular.dispose();
    _pin.dispose();
    _focoPin.dispose();
    super.dispose();
  }

  Future<void> _ingresar() async {
    if (_enviando || _bloqueado) return;
    setState(() {
      _error = null;
      _erroresDeCampo = const {};
    });
    if (!(_formulario.currentState?.validate() ?? false)) return;
    FocusScope.of(context).unfocus();
    setState(() => _enviando = true);
    try {
      // Si sale bien, la raíz de la app cambia a la lista y esta pantalla se cierra.
      await widget.sesion.ingresar(celular: _celular.text, pin: _pin.text);
    } on ErrorDeContrato catch (error) {
      if (!mounted) return;
      setState(() {
        _error = error.detalle;
        _erroresDeCampo = error.campos;
        if (error.codigo != 'datos_invalidos') _pin.clear();
        if (error.codigo == 'demasiados_intentos') {
          _bloquear(error.reintentarEn ?? const Duration(minutes: 15));
        }
      });
    } on ErrorApi catch (error) {
      if (!mounted) return;
      setState(() => _error = error.mensaje);
    } finally {
      if (mounted) setState(() => _enviando = false);
    }
  }

  /// El servidor no revisa el PIN durante el bloqueo: el botón se apaga hasta la hora que informó.
  void _bloquear(Duration espera) {
    _bloqueadoHasta = widget.reloj().add(espera);
    _finDelBloqueo?.cancel();
    _finDelBloqueo = Timer(espera, () {
      if (mounted) setState(() => _bloqueadoHasta = null);
    });
  }

  String? _errorDeCampo(String campo) {
    final errores = _erroresDeCampo[campo];
    return errores == null || errores.isEmpty ? null : errores.join(' ');
  }

  @override
  Widget build(BuildContext context) {
    final textos = Theme.of(context).textTheme;
    final aviso = widget.sesion.aviso;
    final bloqueadoHasta = _bloqueadoHasta;
    final discreto = textos.bodySmall?.copyWith(
      fontSize: 14,
      color: context.colores.textoSecundario,
    );
    final relleno = MediaQuery.paddingOf(context);
    return AnnotatedRegion<SystemUiOverlayStyle>(
      // La hora y la batería, claras sobre el bloque oscuro de la marca.
      value: SystemUiOverlayStyle.light,
      child: Scaffold(
        body: Column(
          children: [
            // Debajo de la barra del sistema, fijo: al desplazarse, el contenido no queda detrás.
            Container(height: relleno.top, color: colorMarca),
            Expanded(
              child: SafeArea(
                top: false,
                child: SingleChildScrollView(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const _BloqueDeMarca(),
                      Center(
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 480),
                          child: Padding(
                            padding: const EdgeInsets.fromLTRB(24, 24, 24, 24),
                            child: AutofillGroup(
                              child: Form(
                                key: _formulario,
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.stretch,
                                  children: [
                                    Text(
                                      'Ingrese con su número de celular y el PIN de 6 dígitos que le dio logística.',
                                      style: textos.bodyLarge?.copyWith(
                                        color: context.colores.textoSecundario,
                                      ),
                                    ),
                                    const SizedBox(height: 24),
                                    if (widget.version case final version?)
                                      AvisoDeVersion(
                                        revisor: version,
                                        abrirEnlace: widget.abrirEnlace,
                                      ),
                                    if (aviso != null) ...[
                                      Recuadro(aviso, tipo: TipoRecuadro.info),
                                      const SizedBox(height: 16),
                                    ],
                                    if (widget.sincronizador case final sincronizador?)
                                      ListenableBuilder(
                                        listenable: sincronizador,
                                        builder: (context, _) => Column(
                                          crossAxisAlignment: CrossAxisAlignment.stretch,
                                          children: [
                                            for (final pendientes
                                                in sincronizador.pendientesPorConductor) ...[
                                              Recuadro(
                                                textoPendientesAlIngresar(pendientes),
                                                tipo: TipoRecuadro.aviso,
                                                icono: Icons.cloud_upload_outlined,
                                              ),
                                              const SizedBox(height: 16),
                                            ],
                                          ],
                                        ),
                                      ),
                                    TextFormField(
                                      key: const Key('celular'),
                                      controller: _celular,
                                      enabled: !_enviando,
                                      forceErrorText: _errorDeCampo('celular'),
                                      decoration: const InputDecoration(
                                        labelText: 'Celular',
                                        prefixIcon: Icon(Icons.phone_android),
                                        contentPadding: _margenDeCampo,
                                      ),
                                      style: textos.bodyLarge?.copyWith(fontSize: 20),
                                      keyboardType: TextInputType.phone,
                                      textInputAction: TextInputAction.next,
                                      autofillHints: const [AutofillHints.telephoneNumber],
                                      inputFormatters: [
                                        FilteringTextInputFormatter.allow(RegExp(r'[0-9 +\-]')),
                                      ],
                                      validator: validarCelular,
                                      onFieldSubmitted: (_) => _focoPin.requestFocus(),
                                    ),
                                    const SizedBox(height: 16),
                                    TextFormField(
                                      key: const Key('pin'),
                                      controller: _pin,
                                      focusNode: _focoPin,
                                      forceErrorText: _errorDeCampo('pin'),
                                      enabled: !_enviando,
                                      decoration: InputDecoration(
                                        labelText: 'PIN',
                                        helperText: '6 dígitos',
                                        prefixIcon: const Icon(Icons.lock_outline),
                                        contentPadding: _margenDeCampo,
                                        suffixIcon: IconButton(
                                          tooltip: _verPin ? 'Ocultar el PIN' : 'Mostrar el PIN',
                                          icon: Icon(
                                            _verPin ? Icons.visibility_off : Icons.visibility,
                                          ),
                                          onPressed: () => setState(() => _verPin = !_verPin),
                                        ),
                                      ),
                                      style: textos.bodyLarge?.copyWith(
                                        fontSize: 20,
                                        letterSpacing: 4,
                                      ),
                                      keyboardType: TextInputType.number,
                                      obscureText: !_verPin,
                                      enableSuggestions: false,
                                      autocorrect: false,
                                      textInputAction: TextInputAction.done,
                                      inputFormatters: [
                                        FilteringTextInputFormatter.digitsOnly,
                                        LengthLimitingTextInputFormatter(6),
                                      ],
                                      validator: validarPin,
                                      onFieldSubmitted: (_) => _ingresar(),
                                    ),
                                    const SizedBox(height: 24),
                                    if (_error != null) ...[
                                      Recuadro(_error!, tipo: TipoRecuadro.error),
                                      const SizedBox(height: 16),
                                    ],
                                    FilledButton(
                                      key: const Key('ingresar'),
                                      style: estiloBotonPrincipal(context),
                                      onPressed: _enviando || _bloqueado ? null : _ingresar,
                                      child: _enviando
                                          ? const Row(
                                              mainAxisSize: MainAxisSize.min,
                                              children: [
                                                SizedBox.square(
                                                  dimension: 20,
                                                  child: CircularProgressIndicator(
                                                    strokeWidth: 2.5,
                                                  ),
                                                ),
                                                SizedBox(width: 12),
                                                Flexible(child: Text('Ingresando…')),
                                              ],
                                            )
                                          : Text(
                                              bloqueadoHasta == null
                                                  ? 'Ingresar'
                                                  : 'Espere hasta las ${horaCorta(bloqueadoHasta)}',
                                              textAlign: TextAlign.center,
                                            ),
                                    ),
                                    const SizedBox(height: 32),
                                    Text(
                                      'Versión $versionApp',
                                      style: discreto,
                                      textAlign: TextAlign.center,
                                    ),
                                    Text(
                                      'Servidor: ${widget.servidor}',
                                      style: discreto,
                                      textAlign: TextAlign.center,
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// La marca, a todo el ancho: oscura, con el camión en un cuadro como el de la placa y, abajo, una
/// franja del mismo amarillo.
class _BloqueDeMarca extends StatelessWidget {
  const _BloqueDeMarca();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(24, 32, 24, 32),
      decoration: const BoxDecoration(
        color: colorMarca,
        border: Border(bottom: BorderSide(color: colorPlacaFondo, width: 8)),
      ),
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 432),
          child: Row(
            children: [
              ExcludeSemantics(
                child: Container(
                  padding: const EdgeInsets.all(4),
                  decoration: const BoxDecoration(
                    color: colorPlacaFondo,
                    borderRadius: BorderRadius.all(Radius.circular(radioTarjeta)),
                  ),
                  child: Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      border: Border.all(color: colorPlacaTexto, width: 2.5),
                      borderRadius: const BorderRadius.all(Radius.circular(radioTarjeta - 3)),
                    ),
                    child: const Icon(Icons.local_shipping, size: 44, color: colorPlacaTexto),
                  ),
                ),
              ),
              const SizedBox(width: 18),
              Expanded(
                child: Semantics(
                  header: true,
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      'Arribo',
                      style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                        color: colorSobreMarca,
                        fontSize: 48,
                        fontWeight: FontWeight.w800,
                        letterSpacing: -0.5,
                        height: 1.1,
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
