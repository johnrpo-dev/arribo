// El tono propio de los avisos vive en Android, sin código Dart: aquí se vigila que sus tres partes
// (canal, manifiesto y archivo) sigan de acuerdo. Si no, el aviso sonaría como los demás del celular.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

const _principal = 'android/app/src/main';

void main() {
  final manifiesto = File('$_principal/AndroidManifest.xml').readAsStringSync();
  final aplicacion = File(
    '$_principal/kotlin/co/arribo/arribo_conductor/ArriboApplication.kt',
  ).readAsStringSync();

  test('Firebase usa el canal que crea la app', () {
    final canal = RegExp(r'CANAL_DE_SERVICIOS = "(\w+)"').firstMatch(aplicacion)!.group(1);
    final delManifiesto = RegExp(
      r'default_notification_channel_id"\s+android:value="(\w+)"',
    ).firstMatch(manifiesto)!.group(1);
    expect(delManifiesto, canal);
    expect(manifiesto, contains('android:name=".ArriboApplication"'));
    final anteriores = RegExp(r'CANALES_ANTERIORES = listOf\((.*)\)').firstMatch(aplicacion)!;
    expect(anteriores.group(1), isNot(contains('"$canal"')), reason: 'se borraría el vigente');
  });

  test('el tono del canal existe y no pasa de cinco segundos', () {
    final nombre = RegExp(r'R\.raw\.(\w+)').firstMatch(aplicacion)!.group(1);
    final tono = File('$_principal/res/raw/$nombre.wav').readAsBytesSync();
    expect(String.fromCharCodes(tono.take(4)), 'RIFF');
    // 16 bits, un canal, 44.100 muestras por segundo.
    expect(tono.length / (44100 * 2), inInclusiveRange(1, 5));
  });
}
