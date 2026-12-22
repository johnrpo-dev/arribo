// El aviso de versión nueva: cuándo aparece, a dónde lleva y que nunca estorba si algo falla.

import 'dart:io';

import 'package:arribo_conductor/actualizacion.dart';
import 'package:arribo_conductor/api.dart';
import 'package:arribo_conductor/app.dart';
import 'package:arribo_conductor/asignaciones/almacen_asignaciones.dart';
import 'package:arribo_conductor/asignaciones/lista_asignaciones.dart';
import 'package:arribo_conductor/ingreso/sesion.dart';
import 'package:arribo_conductor/version.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'ayudas.dart';

http.Response publicada(int compilacion, {String nombre = '1.0.1'}) => respuestaJson(200, {
  'version': 1,
  'app': {'nombre_version': nombre, 'compilacion': compilacion},
});

void main() {
  test('la versión escrita en la app es la de pubspec.yaml', () {
    final linea = File('pubspec.yaml')
        .readAsLinesSync()
        .singleWhere((linea) => linea.startsWith('version:'));
    expect(linea.substring('version:'.length).trim(), '$versionApp+$compilacionApp');
  });

  group('RevisorDeVersion', () {
    late DateTime ahora;
    late ServidorFalso servidor;
    late RevisorDeVersion revisor;

    setUp(() {
      ahora = DateTime.utc(2026, 12, 22, 15);
      servidor = ServidorFalso((_) async => publicada(2));
      revisor = RevisorDeVersion(api: servidor.api(), instalada: 1, reloj: () => ahora);
    });

    test('avisa cuando la publicada es más nueva, y no pide sesión para saberlo', () async {
      await revisor.revisar();
      expect(revisor.nueva?.nombre, '1.0.1');
      expect(servidor.peticiones.single.url.path, '/api/v1/app/');
      expect(servidor.peticiones.single.cabeceras, isNot(contains('Authorization')));
      expect(revisor.pagina, Uri.parse('http://servidor.prueba/app/'));
    });

    test('no avisa si la publicada es la misma o una anterior', () async {
      for (final compilacion in [1, 2]) {
        final alDia = RevisorDeVersion(api: servidor.api(), instalada: 2);
        servidor.responder = (_) async => publicada(compilacion);
        await alDia.revisar();
        expect(alDia.nueva, isNull);
      }
    });

    test('no avisa si no hay ninguna publicada', () async {
      servidor.responder = (_) async => respuestaJson(200, {'version': 1, 'app': null});
      await revisor.revisar();
      expect(revisor.nueva, isNull);
    });

    test('sin señal no dice nada y lo intenta de nuevo la próxima vez', () async {
      servidor.responder = (_) async => sinSenal();
      await revisor.revisar();
      expect(revisor.nueva, isNull);

      servidor.responder = (_) async => publicada(2);
      await revisor.revisar();
      expect(revisor.nueva, isNotNull);
    });

    test('un servidor anterior, sin esa ruta, o una respuesta rara no rompen nada', () async {
      for (final respuesta in [
        http.Response('<h1>Not Found</h1>', 404),
        respuestaJson(200, {'version': 1, 'app': 'otra cosa'}),
        respuestaJson(200, {
          'version': 1,
          'app': {'nombre_version': '1.0.1', 'compilacion': '2'},
        }),
      ]) {
        servidor.responder = (_) async => respuesta;
        await revisor.revisar();
        expect(revisor.nueva, isNull);
      }
    });

    test('tras una respuesta espera una hora para volver a preguntar', () async {
      await revisor.revisar();
      ahora = ahora.add(const Duration(minutes: 59));
      await revisor.revisar();
      expect(servidor.peticiones, hasLength(1));

      ahora = ahora.add(const Duration(minutes: 1));
      await revisor.revisar();
      expect(servidor.peticiones, hasLength(2));
    });
  });

  group('en la app', () {
    late BaseDePrueba prueba;
    late ServidorFalso servidor;
    late AlmacenTokenEnMemoria token;
    late List<Uri> abiertos;
    late bool abre;

    setUp(() async {
      prueba = await BaseDePrueba.crear();
      token = AlmacenTokenEnMemoria('token-ana');
      abiertos = [];
      abre = true;
      servidor = ServidorFalso(
        (peticion) async => switch (peticion.url.path) {
          '/api/v1/asignaciones/' => listaCorrecta([servicioJson(id: 41)]),
          '/api/v1/app/' => publicada(2),
          _ => http.Response('', 404),
        },
      );
    });
    tearDown(() async => prueba.cerrar());

    Future<void> abrirApp(WidgetTester tester, {int instalada = 1}) async {
      final ClienteApi api = servidor.api();
      final sesion = Sesion(api: api, base: prueba.base, almacenToken: token);
      await tester.pumpWidget(
        ArriboApp(
          sesion: sesion,
          lista: ListaAsignaciones(
            almacen: AlmacenAsignaciones(prueba.base),
            api: api,
            sesion: sesion,
          ),
          version: RevisorDeVersion(api: api, instalada: instalada),
          abrirEnlace: (enlace) async {
            abiertos.add(enlace);
            return abre;
          },
        ),
      );
      await sesion.iniciar();
      await tester.pumpAndSettle();
    }

    testWidgets('en la lista avisa y el botón abre la página de descarga', (tester) async {
      await abrirApp(tester);
      expect(find.textContaining('versión nueva de la app (1.0.1)'), findsOneWidget);
      expect(find.textContaining('sin desinstalarla'), findsOneWidget);

      await tester.tap(find.byKey(const Key('descargar-version')));
      await tester.pumpAndSettle();
      expect(abiertos, [Uri.parse('http://servidor.prueba/app/')]);
    });

    testWidgets('si el navegador no abre, dice la dirección', (tester) async {
      abre = false;
      await abrirApp(tester);
      await tester.tap(find.byKey(const Key('descargar-version')));
      await tester.pumpAndSettle();
      expect(find.textContaining('Escriba en él http://servidor.prueba/app/'), findsOneWidget);
    });

    testWidgets('en el ingreso también avisa, y dice la versión instalada', (tester) async {
      token.token = null;
      await abrirApp(tester);
      expect(find.byKey(const Key('version-nueva')), findsOneWidget);
      expect(find.text('Versión $versionApp'), findsOneWidget);
    });

    testWidgets('con la última versión no hay aviso; el menú dice cuál es', (tester) async {
      await abrirApp(tester, instalada: 2);
      expect(find.byKey(const Key('version-nueva')), findsNothing);
      await tester.tap(find.byTooltip('Más opciones'));
      await tester.pumpAndSettle();
      expect(find.text('Versión $versionApp'), findsOneWidget);
    });

    testWidgets('al volver a la app pregunta otra vez si antes no hubo señal', (tester) async {
      final responder = servidor.responder;
      servidor.responder = (peticion) async =>
          peticion.url.path == '/api/v1/app/' ? sinSenal() : responder(peticion);
      await abrirApp(tester);
      expect(find.byKey(const Key('version-nueva')), findsNothing);

      servidor.responder = responder;
      for (final estado in [
        AppLifecycleState.inactive,
        AppLifecycleState.hidden,
        AppLifecycleState.paused,
        AppLifecycleState.hidden,
        AppLifecycleState.inactive,
        AppLifecycleState.resumed,
      ]) {
        tester.binding.handleAppLifecycleStateChanged(estado);
      }
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('version-nueva')), findsOneWidget);
    });

    testWidgets('con el texto al 200 % el aviso cabe en la lista', (tester) async {
      celularConTextoGrande(tester);
      await abrirApp(tester);
      expect(find.byKey(const Key('version-nueva')), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });
}
