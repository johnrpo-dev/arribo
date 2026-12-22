// Aviso de versión nueva. La app no está en una tienda, así que nada la actualiza sola: le pregunta
// al servidor qué versión está publicada y, si es más nueva, ofrece la página de descarga. Solo
// avisa: la app instalada sigue funcionando igual.

import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'asignaciones/enlaces.dart';
import 'comunes.dart';
import 'version.dart';

/// Tras una respuesta del servidor, cuánto pasa antes de volver a preguntar.
const Duration esperaEntreRevisiones = Duration(hours: 1);

class RevisorDeVersion extends ChangeNotifier {
  RevisorDeVersion({required this.api, this.instalada = compilacionApp, DateTime Function()? reloj})
    : _reloj = reloj ?? DateTime.now;

  final ClienteApi api;

  /// La compilación de esta app.
  final int instalada;
  final DateTime Function() _reloj;

  AppPublicada? _nueva;
  DateTime? _ultimaRespuesta;
  bool _revisando = false;

  /// La versión publicada, si es más nueva que esta; null si esta es la última o no se sabe.
  AppPublicada? get nueva => _nueva;

  /// La página pública de descarga, en el mismo servidor con el que habla la app.
  Uri get pagina => Uri.parse('${api.servidor}/app/');

  /// Pregunta por la versión publicada. Sin señal, o con un servidor que aún no sabe responder, no
  /// dice nada y se intenta la próxima vez que se abra la app: no es un problema del conductor.
  Future<void> revisar() async {
    final ultima = _ultimaRespuesta;
    if (_revisando) return;
    if (ultima != null && _reloj().difference(ultima).abs() < esperaEntreRevisiones) return;
    _revisando = true;
    try {
      final publicada = await api.appPublicada();
      _ultimaRespuesta = _reloj();
      _nueva = publicada != null && publicada.compilacion > instalada ? publicada : null;
      notifyListeners();
    } on ErrorApi catch (error) {
      debugPrint('No se pudo revisar la versión de la app ($error).');
    } finally {
      _revisando = false;
    }
  }
}

/// "Hay una versión nueva de la app", con el botón que abre la página de descarga. No ocupa espacio
/// si no hay versión nueva.
class AvisoDeVersion extends StatelessWidget {
  const AvisoDeVersion({super.key, required this.revisor, required this.abrirEnlace});

  final RevisorDeVersion revisor;
  final AbrirEnlace abrirEnlace;

  Future<void> _abrir(BuildContext context) async {
    final mensajero = ScaffoldMessenger.of(context);
    if (await abrirEnlace(revisor.pagina)) return;
    mensajero.showSnackBar(
      SnackBar(content: Text('No se pudo abrir el navegador. Escriba en él ${revisor.pagina}')),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: revisor,
      builder: (context, _) {
        final nueva = revisor.nueva;
        if (nueva == null) return const SizedBox.shrink();
        return Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Recuadro(
            'Hay una versión nueva de la app (${nueva.nombre}). Instálela encima de esta, '
            'sin desinstalarla.',
            key: const Key('version-nueva'),
            icono: Icons.system_update_outlined,
            accion: OutlinedButton(
              key: const Key('descargar-version'),
              onPressed: () => _abrir(context),
              child: const Text('Descargar', textAlign: TextAlign.center),
            ),
          ),
        );
      },
    );
  }
}
