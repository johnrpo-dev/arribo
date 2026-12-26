// Lo que promete el diseño de la tarjeta "Ahora" y del detalle, con la letra de verdad (Roboto) y
// no la de las pruebas: el botón del paso se ve sin desplazarse, manda el lugar a donde va ahora,
// el teléfono nunca se parte y un enlace a secas no se muestra (lo abre el botón).

import 'dart:io';

import 'package:arribo_conductor/app.dart';
import 'package:arribo_conductor/asignaciones/almacen_asignaciones.dart';
import 'package:arribo_conductor/asignaciones/lista_asignaciones.dart';
import 'package:arribo_conductor/asignaciones/servicio.dart';
import 'package:arribo_conductor/base_local.dart';
import 'package:arribo_conductor/cola/cola_eventos.dart';
import 'package:arribo_conductor/cola/sincronizador.dart';
import 'package:arribo_conductor/ingreso/sesion.dart';
import 'package:arribo_conductor/tema.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../ayudas.dart';

/// Roboto viene con Flutter, junto al programa que corre las pruebas (…/bin/cache/artifacts).
Future<void> cargarRoboto() async {
  final artefactos = File(Platform.resolvedExecutable).parent.parent.parent.path;
  final cargador = FontLoader(fuenteArribo);
  for (final peso in ['regular', 'medium', 'bold', 'black']) {
    final archivo = File('$artefactos/material_fonts/roboto-$peso.ttf');
    cargador.addFont(archivo.readAsBytes().then(ByteData.sublistView));
  }
  await cargador.load();
}

void main() {
  late BaseDePrueba prueba;
  late ServidorFalso servidor;
  late Sesion sesion;
  late Sincronizador sincronizador;
  late ListaAsignaciones lista;
  late List<Uri> abiertos;
  // Viernes 20 de noviembre, 10:00 a. m. en Colombia.
  final ahora = DateTime.utc(2026, 11, 20, 15);

  setUpAll(cargarRoboto);

  setUp(() async {
    prueba = await BaseDePrueba.crear();
    servidor = ServidorFalso((_) async => sinSenal());
    await prueba.base.escribirJson(Clave.conductor, conductorJson());
    sesion = Sesion(
      api: servidor.api(),
      base: prueba.base,
      almacenToken: AlmacenTokenEnMemoria('token-ana'),
    );
    sincronizador = Sincronizador(
      cola: ColaEventos(prueba.base),
      api: servidor.api(),
      sesion: sesion,
      reloj: () => ahora,
      esperas: const [],
    );
    lista = ListaAsignaciones(
      almacen: AlmacenAsignaciones(prueba.base),
      api: servidor.api(),
      sesion: sesion,
      sincronizador: sincronizador,
      reloj: () => ahora,
    );
    abiertos = [];
  });
  tearDown(() async {
    sincronizador.dispose();
    await prueba.cerrar();
  });

  /// Un celular de [ancho] × [alto] dp con la barra de estado y la de gestos de Android (24 dp).
  void celular(WidgetTester tester, {double ancho = 390, double alto = 844}) {
    tester.view.physicalSize = Size(ancho * 2, alto * 2);
    tester.view.devicePixelRatio = 2;
    tester.view.padding = const FakeViewPadding(top: 48, bottom: 48);
    addTearDown(tester.view.reset);
  }

  Future<void> abrirCon(
    WidgetTester tester,
    List<Map<String, Object?>> servicios, {
    bool conSenal = true,
  }) async {
    if (conSenal) servidor.responder = (_) async => listaCorrecta(servicios);
    await AlmacenAsignaciones(prueba.base).reemplazar(
      servicios: [for (final json in servicios) Servicio.desdeJson(json)],
      configuracion: const ConfiguracionApp(minimoFotos: 4, momentoPlacaVin: 'recoger'),
      etag: '"e1"',
      hora: ahora.subtract(const Duration(minutes: 30)),
    );
    await tester.pumpWidget(
      ArriboApp(
        sesion: sesion,
        lista: lista,
        reloj: () => ahora,
        abrirEnlace: (enlace) async {
          abiertos.add(enlace);
          return true;
        },
        camara: CamaraFalsa(prueba.carpeta),
      ),
    );
    await sesion.iniciar();
    await tester.pumpAndSettle();
  }

  Finder en(String clave, Finder finder) =>
      find.descendant(of: find.byKey(Key(clave)), matching: finder);

  group('en 390 × 844 el botón del paso se ve completo sin desplazarse', () {
    for (final (estado, destino) in [
      ('asignado', 'en_camino'),
      ('en_camino', 'recogido'),
      ('recogido', 'entregado'),
    ]) {
      for (final conSenal in [true, false]) {
        testWidgets('$estado, ${conSenal ? 'con' : 'sin'} señal', (tester) async {
          celular(tester);
          await abrirCon(tester, [
            servicioJson(estado: estado),
            servicioJson(id: 42, ordenRonda: 2, placa: 'XYZ789'),
          ], conSenal: conSenal);

          final boton = find.byKey(Key('tarjeta-marcar-$destino'));
          expect(tester.getRect(boton).bottom, lessThanOrEqualTo(844 - 24));
          expect(tester.getSize(boton).height, greaterThanOrEqualTo(64));
          expect(boton.hitTestable(), findsOneWidget);
        });
      }
    }
  });

  group('el lugar a donde va ahora', () {
    const recogida = 'Calle 10 # 43-20, El Poblado';
    const entrega = 'Carrera 70 # 1-50, Belén';

    for (final (estado, vigente, titulo, otro) in [
      ('asignado', recogida, 'Recoger en', entrega),
      ('en_camino', recogida, 'Recoger en', entrega),
      ('recogido', entrega, 'Entregar en', recogida),
    ]) {
      testWidgets('$estado: va completo el de "$titulo" y el otro en resumen, sin botones', (
        tester,
      ) async {
        celular(tester);
        await abrirCon(tester, [servicioJson(estado: estado)]);

        expect(en('lugar-vigente', find.text(titulo)), findsOneWidget);
        expect(en('lugar-vigente', find.text(vigente)), findsOneWidget);
        expect(en('otro-lugar', find.text(otro)), findsOneWidget);
        for (final enlace in ['Llamar', 'Maps', 'Waze']) {
          expect(en('lugar-vigente', find.text(enlace)), findsOneWidget);
          expect(en('otro-lugar', find.text(enlace)), findsNothing);
        }
        await tester.tap(find.text('Llamar'));
        await tester.pumpAndSettle();
        expect(
          abiertos.single.toString(),
          estado == 'recogido' ? 'tel:3102223344' : 'tel:6044445566',
        );
      });
    }

    for (final estado in ['asignado', 'en_camino', 'recogido']) {
      testWidgets('$estado: en la tarjeta siempre va recoger arriba y entregar abajo', (
        tester,
      ) async {
        celular(tester);
        await abrirCon(tester, [servicioJson(estado: estado)]);

        double arriba(String texto) => tester.getTopLeft(find.text(texto)).dy;
        expect(arriba('Recoger en'), lessThan(arriba('Entregar en')));
        // El visto de la recogida, solo cuando ya se recogió.
        expect(
          find.byIcon(Icons.check_circle),
          estado == 'recogido' ? findsOneWidget : findsNothing,
        );
      });
    }

    testWidgets('en el detalle va primero, antes de los datos del vehículo', (tester) async {
      celular(tester, alto: 2400);
      await abrirCon(tester, [servicioJson(estado: 'recogido')]);
      await abrirDetalleDe(tester, 'ABC123');

      double arriba(String texto) => tester.getTopLeft(find.text(texto)).dy;
      expect(arriba('ABC123'), lessThan(arriba('Entregar en')));
      expect(arriba('Entregar en'), lessThan(arriba('Recoger en')));
      expect(arriba('Recoger en'), lessThan(arriba('Vehículo')));
      expect(arriba('Vehículo'), lessThan(arriba('Otros datos')));
    });
  });

  testWidgets('Llamar, Maps y Waze van en una fila, del mismo ancho y de 56 dp o más', (
    tester,
  ) async {
    celular(tester, ancho: 360, alto: 800);
    await abrirCon(tester, [servicioJson()]);

    final botones = [
      for (final texto in ['Llamar', 'Maps', 'Waze'])
        tester.getRect(find.widgetWithText(OutlinedButton, texto)),
    ];
    expect({for (final b in botones) b.top}, hasLength(1));
    for (final boton in botones) {
      expect(boton.width, closeTo(botones.first.width, 0.01));
      expect(boton.height, greaterThanOrEqualTo(56));
    }
  });

  testWidgets('el teléfono va entero en una línea, también con un nombre largo y letra al 200 %', (
    tester,
  ) async {
    celular(tester, ancho: 360, alto: 2400);
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final json = servicioJson();
    await abrirCon(tester, [
      {
        ...json,
        'destino': {
          'direccion': 'Carrera 70 # 1-50, Belén',
          'contacto': {'nombre': 'Taller y Almacén Belén Los Alpes', 'telefono': '3102223344'},
        },
      },
    ]);

    expect(tester.takeException(), isNull);
    for (final telefono in ['604 444 5566', '310 222 3344']) {
      final parrafo = tester.renderObject<RenderParagraph>(
        find.descendant(of: find.text(telefono), matching: find.byType(RichText)),
      );
      final lineas = parrafo.getBoxesForSelection(
        TextSelection(baseOffset: 0, extentOffset: telefono.length),
      );
      expect({for (final caja in lineas) caja.top}, hasLength(1), reason: telefono);
      expect(parrafo.didExceedMaxLines, isFalse, reason: telefono);
    }
  });

  group('la ubicación en el detalle', () {
    Future<void> abrirDetalleCon(WidgetTester tester, String ubicacion) async {
      celular(tester, alto: 2400);
      final json = servicioJson();
      await abrirCon(tester, [
        {
          ...json,
          'origen': {...json['origen']! as Map<String, Object?>, 'ubicacion': ubicacion},
        },
      ]);
      await abrirDetalleDe(tester, 'ABC123');
    }

    testWidgets('un enlace a secas no se muestra: lo abre Maps', (tester) async {
      await abrirDetalleCon(tester, 'https://maps.app.goo.gl/abc123');

      expect(find.textContaining('goo.gl'), findsNothing);
      await tester.tap(find.text('Maps').first);
      await tester.pumpAndSettle();
      expect(abiertos.single.toString(), 'https://maps.app.goo.gl/abc123');
    });

    for (final indicaciones in [
      'Portón azul, al lado de la bomba',
      'https://maps.app.goo.gl/abc123 portón azul',
    ]) {
      testWidgets('las indicaciones escritas sí se muestran: "$indicaciones"', (tester) async {
        await abrirDetalleCon(tester, indicaciones);

        expect(find.text(indicaciones), findsOneWidget);
      });
    }
  });
}
