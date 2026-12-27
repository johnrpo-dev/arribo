// La cámara del sistema: la foto se pide ya achicada y comprimida (el plugin lo hace en nativo y
// entrega solo la ruta), el original de la cámara no se queda ocupando espacio y la foto que quedó
// sin entregar cuando Android mató la app se recupera.

import 'dart:io';

import 'package:arribo_conductor/fotos/camara.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import '../ayudas.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const canal = MethodChannel('plugins.flutter.io/image_picker');
  final llamadas = <MethodCall>[];
  late Directory cache;
  Object? Function(MethodCall llamada) responder = (_) => null;

  setUp(() {
    llamadas.clear();
    cache = Directory.systemTemp.createTempSync('arribo_camara_');
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      canal,
      (llamada) async {
        llamadas.add(llamada);
        return responder(llamada);
      },
    );
  });
  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      canal,
      null,
    );
    cache.deleteSync(recursive: true);
  });

  /// Lo que deja el plugin en la caché de la app: el original de la cámara y el comprimido.
  ({File original, File comprimida}) fotoEnCache() {
    final original = File('${cache.path}/image_picker123.jpg')
      ..writeAsBytesSync(List.filled(4096, 7));
    final comprimida = File('${cache.path}/scaled_image_picker123.jpg')
      ..writeAsBytesSync(jpegDePrueba);
    return (original: original, comprimida: comprimida);
  }

  test(
    'pide la foto a la cámara del sistema, achicada a 2048 px y en JPEG de calidad 85',
    () async {
      final foto = fotoEnCache();
      responder = (_) => foto.comprimida.path;

      final ruta = await CamaraDelSistema().tomarFoto();

      expect(ruta, foto.comprimida.path);
      final llamada = llamadas.single;
      expect(llamada.method, 'pickImage');
      final argumentos = llamada.arguments as Map<Object?, Object?>;
      // 0 es la cámara; 1 sería la galería.
      expect(argumentos['source'], 0);
      expect(argumentos['maxWidth'], 2048);
      expect(argumentos['maxHeight'], 2048);
      expect(argumentos['imageQuality'], 85);
      expect(ladoMaximoFoto, 2048);
      expect(calidadJpeg, 85);
    },
  );

  test('se queda solo con la foto comprimida: el original de la cámara se borra', () async {
    final foto = fotoEnCache();
    responder = (_) => foto.comprimida.path;

    await CamaraDelSistema().tomarFoto();

    expect(foto.comprimida.existsSync(), isTrue);
    expect(foto.original.existsSync(), isFalse);
  });

  test('si el conductor cancela la cámara, no hay foto', () async {
    responder = (_) => null;

    expect(await CamaraDelSistema().tomarFoto(), isNull);
  });

  test('si la cámara no se puede abrir, el error llega con un texto para el conductor', () async {
    responder = (_) => throw PlatformException(code: 'no_available_camera');

    await expectLater(
      CamaraDelSistema().tomarFoto(),
      throwsA(
        isA<ErrorDeCamara>().having(
          (e) => e.mensaje,
          'mensaje',
          'No se encontró una cámara en este celular.',
        ),
      ),
    );
  });

  test('recupera la foto que quedó sin entregar cuando Android mató la app', () async {
    final foto = fotoEnCache();
    responder = (llamada) =>
        llamada.method == 'retrieve' ? {'type': 'image', 'path': foto.comprimida.path} : null;

    final ruta = await CamaraDelSistema().recuperarFotosPerdidas();

    expect(llamadas.single.method, 'retrieve');
    expect(ruta, [foto.comprimida.path]);
    expect(foto.original.existsSync(), isFalse);
  });

  test('si no quedó ninguna foto sin entregar, no recupera nada', () async {
    responder = (_) => null;

    expect(await CamaraDelSistema().recuperarFotosPerdidas(), isEmpty);
  });

  group('la galería', () {
    /// Como lo deja el plugin: la copia completa en una carpeta con UUID y la comprimida afuera.
    ({Directory copia, String comprimida}) elegida(int numero) {
      final copia = Directory('${cache.path}/0b5f1c2e-0000-4000-8000-00000000000$numero')
        ..createSync();
      File('${copia.path}/IMG_$numero.jpg').writeAsBytesSync(List.filled(4096, 7));
      final comprimida = File('${cache.path}/scaled_IMG_$numero.jpg')
        ..writeAsBytesSync(jpegDePrueba);
      return (copia: copia, comprimida: comprimida.path);
    }

    test('elige varias, comprimidas igual que las de la cámara', () async {
      final una = elegida(1);
      final otra = elegida(2);
      responder = (_) => [una.comprimida, otra.comprimida];

      expect(await CamaraDelSistema().elegirFotos(), [una.comprimida, otra.comprimida]);

      final llamada = llamadas.single;
      expect(llamada.method, 'pickMultiImage');
      final argumentos = llamada.arguments as Map<Object?, Object?>;
      expect(argumentos['maxWidth'], 2048);
      expect(argumentos['maxHeight'], 2048);
      expect(argumentos['imageQuality'], 85);
      expect(argumentos['limit'], maximoPorSeleccion);
    });

    test('borra las copias completas y no toca nada más de la caché', () async {
      final una = elegida(1);
      final ajena = Directory('${cache.path}/otra-carpeta')..createSync();
      responder = (_) => [una.comprimida];

      await CamaraDelSistema().elegirFotos();

      expect(una.copia.existsSync(), isFalse);
      expect(File(una.comprimida).existsSync(), isTrue);
      expect(ajena.existsSync(), isTrue);
    });

    test('si no elige ninguna, no hay fotos', () async {
      responder = (_) => <String>[];
      expect(await CamaraDelSistema().elegirFotos(), isEmpty);
    });

    test('una foto que no se puede leer se explica al conductor', () async {
      responder = (_) => throw PlatformException(code: 'missing_valid_image_uri');
      await expectLater(
        CamaraDelSistema().elegirFotos(),
        throwsA(isA<ErrorDeCamara>().having((e) => e.mensaje, 'mensaje', contains('nube'))),
      );
    });
  });
}
