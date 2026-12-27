// La cámara y la galería del celular para las fotos de evidencia.
//
// La galería es para las fotos con marca de agua (fecha, hora, lugar): las toma otra app de cámara y
// el conductor las elige aquí, varias a la vez. Es el selector de fotos de Android: la app solo
// recibe las elegidas y no pide permiso para ver las demás.
//
// Se usa la cámara del sistema (image_picker), no una vista de cámara dentro de la app: así la
// cámara corre en otro proceso y la app no retiene en memoria ni la vista previa ni la foto. El
// costo es que, en un celular con poca memoria, Android puede matar la app mientras la cámara está
// abierta; por eso la pantalla se guarda en la base local antes de abrirla, y la foto que quedó
// sin entregar se recupera al volver ([Camara.recuperarFotosPerdidas]).
//
// La foto se achica y se comprime en disco antes de llegar a Dart: el plugin lo hace en código
// nativo, en un hilo aparte, decodificando ya reducida (`inSampleSize`), y entrega solo la ruta
// del JPEG resultante. Dart nunca lee los bytes de la foto.

import 'dart:io';

import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

/// Lado más largo de la foto comprimida, en píxeles. Permite ampliar un daño sin que la foto pese
/// tanto que se quede represada con poca señal: con [calidadJpeg], unos 350 KB (estimado), muy por
/// debajo de los 5 MB que acepta el servidor.
const double ladoMaximoFoto = 2048;

/// Calidad del JPEG comprimido (0 a 100).
const int calidadJpeg = 85;

/// Cuántas fotos se pueden elegir de una vez en la galería: el tope del mínimo que puede exigir la
/// empresa. Se pueden agregar más volviendo a abrirla.
const int maximoPorSeleccion = 20;

/// El nombre de las carpetas en que el plugin copia lo que se elige en la galería.
final RegExp _carpetaDeCopia = RegExp(r'^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$');

/// La cámara o la galería no se pudo abrir o falló. [mensaje] es el texto para el conductor.
class ErrorDeCamara implements Exception {
  const ErrorDeCamara(this.mensaje);

  final String mensaje;

  @override
  String toString() => 'ErrorDeCamara: $mensaje';
}

abstract class Camara {
  /// Abre la cámara y espera a que el conductor tome la foto. Devuelve la ruta del JPEG ya
  /// comprimido, en un archivo temporal de la app, o null si el conductor canceló.
  Future<String?> tomarFoto();

  /// Abre la galería para elegir una o varias fotos. Devuelve las rutas de los JPEG ya comprimidos
  /// (copias temporales: los originales de la galería no se tocan), vacía si no eligió ninguna.
  Future<List<String>> elegirFotos();

  /// Las fotos de una llamada a [tomarFoto] o [elegirFotos] que no alcanzó a responder porque
  /// Android mató la app con la cámara o la galería abierta. Devuelve sus rutas (ya comprimidas),
  /// vacía si no hay ninguna. Cada foto perdida se entrega una sola vez.
  Future<List<String>> recuperarFotosPerdidas();
}

class CamaraDelSistema implements Camara {
  CamaraDelSistema([ImagePicker? selector]) : _selector = selector ?? ImagePicker();

  final ImagePicker _selector;

  @override
  Future<String?> tomarFoto() async {
    try {
      final foto = await _selector.pickImage(
        source: ImageSource.camera,
        maxWidth: ladoMaximoFoto,
        maxHeight: ladoMaximoFoto,
        imageQuality: calidadJpeg,
        requestFullMetadata: false,
      );
      return foto == null ? null : _sinOriginal(foto.path);
    } on PlatformException catch (error) {
      throw ErrorDeCamara(_mensaje(error));
    } on MissingPluginException {
      throw const ErrorDeCamara('Este celular no tiene cámara disponible para la app.');
    }
  }

  @override
  Future<List<String>> elegirFotos() async {
    try {
      final fotos = await _selector.pickMultiImage(
        maxWidth: ladoMaximoFoto,
        maxHeight: ladoMaximoFoto,
        imageQuality: calidadJpeg,
        limit: maximoPorSeleccion,
        requestFullMetadata: false,
      );
      return _sinCopias([for (final foto in fotos) foto.path]);
    } on PlatformException catch (error) {
      throw ErrorDeCamara(_mensajeDeGaleria(error));
    } on MissingPluginException {
      throw const ErrorDeCamara('Este celular no tiene galería disponible para la app.');
    }
  }

  @override
  Future<List<String>> recuperarFotosPerdidas() async {
    try {
      final perdida = await _selector.retrieveLostData();
      if (perdida.isEmpty) return const [];
      final fotos = perdida.files ?? [?perdida.file];
      return _sinCopias([for (final foto in fotos) _sinOriginal(foto.path)]);
    } on PlatformException {
      return const [];
    } on MissingPluginException {
      return const [];
    }
  }

  /// De cada foto elegida el plugin deja en la caché una copia completa (varios MB), en una carpeta
  /// propia, además de la comprimida. Se borran esas copias, menos la que sea una de las [rutas]
  /// (la imagen que no se pudo comprimir se entrega tal cual).
  List<String> _sinCopias(List<String> rutas) {
    if (rutas.isEmpty) return rutas;
    try {
      for (final hija in File(rutas.first).parent.listSync().whereType<Directory>()) {
        final nombre = hija.uri.pathSegments.lastWhere((parte) => parte.isNotEmpty);
        if (!_carpetaDeCopia.hasMatch(nombre)) continue;
        if (rutas.any((ruta) => File(ruta).parent.path == hija.path)) continue;
        hija.deleteSync(recursive: true);
      }
    } on FileSystemException {
      // Quedan en la caché; Android la vacía cuando necesita espacio.
    }
    return rutas;
  }

  /// El plugin deja dos archivos en la caché de la app: el original de la cámara (varios MB) y el
  /// comprimido, `scaled_<original>`. Solo sirve el comprimido: el original se borra para que no
  /// ocupe espacio.
  String _sinOriginal(String ruta) {
    final archivo = File(ruta);
    final nombre = archivo.uri.pathSegments.last;
    const prefijo = 'scaled_';
    if (nombre.startsWith(prefijo)) {
      try {
        final original = File('${archivo.parent.path}/${nombre.substring(prefijo.length)}');
        if (original.existsSync()) original.deleteSync();
      } on FileSystemException {
        // Queda en la caché; Android la vacía cuando necesita espacio.
      }
    }
    return ruta;
  }

  static String _mensaje(PlatformException error) => switch (error.code) {
    'camera_access_denied' =>
      'La app no tiene permiso para usar la cámara. Actívelo en los ajustes del celular.',
    'no_available_camera' => 'No se encontró una cámara en este celular.',
    _ => 'No se pudo abrir la cámara. Intente de nuevo.',
  };

  static String _mensajeDeGaleria(PlatformException error) => switch (error.code) {
    'missing_valid_image_uri' =>
      'No se pudo leer la foto. Si está en la nube, descárguela primero en el celular.',
    _ => 'No se pudo abrir la galería. Intente de nuevo.',
  };
}
