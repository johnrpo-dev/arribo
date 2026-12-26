// Etiqueta de estado (icono + nombre, leída una vez por TalkBack) y barra de avance del servicio.

import 'package:arribo_conductor/asignaciones/componentes.dart';
import 'package:arribo_conductor/asignaciones/servicio.dart';
import 'package:arribo_conductor/tema.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import '../ayudas.dart';

Future<void> mostrar(WidgetTester tester, Widget hijo, {Brightness brillo = Brightness.light}) =>
    tester.pumpWidget(
      MaterialApp(
        theme: temaArribo(brillo),
        home: Scaffold(body: Center(child: hijo)),
      ),
    );

/// El color de cada uno de los tres tramos de la barra.
List<Color?> coloresDeTramos(WidgetTester tester) => [
  for (var i = 0; i < 3; i++)
    (tester.widget<Container>(find.byKey(Key('avance-$i'))).decoration! as BoxDecoration).color,
];

void main() {
  group('la placa del vehículo', () {
    final amarilla = find.byKey(const Key('placa-amarilla'));
    final neutra = find.byKey(const Key('identificacion-neutra'));

    /// El color con que se dibuja de verdad [texto].
    Color? colorDibujado(WidgetTester tester, String texto) => tester
        .renderObject<RenderParagraph>(
          find.descendant(of: find.text(texto), matching: find.byType(RichText)),
        )
        .text
        .style
        ?.color;

    for (final brillo in Brightness.values) {
      testWidgets('${brillo.name}: letras oscuras sobre amarillo, en grande', (tester) async {
        await mostrar(tester, const PlacaVehiculo(Vehiculo(placa: 'ABC123')), brillo: brillo);

        final caja = tester.widget<Container>(amarilla).decoration! as BoxDecoration;
        expect(caja.color, colorPlacaFondo);
        expect(colorDibujado(tester, 'ABC123'), colorPlacaTexto);
        expect(tester.widget<Text>(find.text('ABC123')).style, estiloPlaca);
        expect(neutra, findsNothing);
      });
    }

    testWidgets('compacta: la misma placa, más pequeña', (tester) async {
      await mostrar(tester, const PlacaVehiculo(Vehiculo(placa: 'ABC123'), compacta: true));

      expect(amarilla, findsOneWidget);
      expect(tester.widget<Text>(find.text('ABC123')).style, estiloPlacaCompacta);
    });

    for (final (vehiculo, texto) in const [
      (Vehiculo(vin: '1HGCM82633A004352'), '1HGCM82633A004352'),
      (Vehiculo(numeroBodega: 'B-7731'), 'Bodega B-7731'),
      (Vehiculo(), 'Sin placa, VIN ni número de bodega'),
    ]) {
      for (final compacta in [false, true]) {
        testWidgets('"$texto" va en una caja neutra${compacta ? ' (compacta)' : ''}: '
            'solo una placa es amarilla', (tester) async {
          await mostrar(tester, PlacaVehiculo(vehiculo, compacta: compacta));

          expect(find.descendant(of: neutra, matching: find.text(texto)), findsOneWidget);
          expect(amarilla, findsNothing);
        });
      }
    }

    testWidgets('con letra al 200 % en un espacio angosto se achica entera, sin partirse', (
      tester,
    ) async {
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      await mostrar(
        tester,
        const SizedBox(width: 200, child: PlacaVehiculo(Vehiculo(vin: '1HGCM82633A004352'))),
      );

      expect(tester.takeException(), isNull);
      final parrafo = tester.renderObject<RenderParagraph>(
        find.descendant(of: neutra, matching: find.byType(RichText)),
      );
      final cajas = parrafo.getBoxesForSelection(
        const TextSelection(baseOffset: 0, extentOffset: 17),
      );
      expect({for (final caja in cajas) caja.top}, hasLength(1));
      expect(tester.getRect(neutra).width, lessThanOrEqualTo(200.01));
    });
  });

  group('etiqueta de estado', () {
    const casos = {
      'pendiente_asignar': ('Pendiente de asignar', Icons.schedule),
      'asignado': ('Asignado', Icons.assignment_ind_outlined),
      'en_camino': ('En camino', Icons.local_shipping_outlined),
      'recogido': ('Recogido', Icons.directions_car_filled_outlined),
      'entregado': ('Entregado', Icons.check_circle_outline),
      'novedad': ('Novedad', Icons.report_problem_outlined),
      'cancelado': ('Cancelado', Icons.cancel_outlined),
      'otro': ('otro', Icons.help_outline),
    };

    for (final MapEntry(key: estado, value: (nombre, icono)) in casos.entries) {
      testWidgets('$estado: muestra "$nombre" con su icono y el color del estado', (tester) async {
        await mostrar(tester, EtiquetaEstado(estado));

        expect(find.text(nombre), findsOneWidget);
        final icon = tester.widget<Icon>(find.byType(Icon));
        expect(icon.icon, icono);
        expect(icon.color, ColoresArribo.claro.bandaDe(estado).texto);
        expect(
          tester.widget<Text>(find.text(nombre)).style?.color,
          ColoresArribo.claro.bandaDe(estado).texto,
        );
        final caja = tester.widget<Container>(
          find.descendant(of: find.byType(EtiquetaEstado), matching: find.byType(Container)),
        );
        expect(
          (caja.decoration! as ShapeDecoration).color,
          ColoresArribo.claro.bandaDe(estado).fondo,
        );
      });
    }

    testWidgets('en el tema oscuro usa los colores oscuros del estado', (tester) async {
      await mostrar(tester, const EtiquetaEstado('recogido'), brillo: Brightness.dark);

      final oscuro = ColoresArribo.oscuro.deEstado('recogido');
      expect(tester.widget<Icon>(find.byType(Icon)).color, oscuro.texto);
      expect(tester.widget<Text>(find.text('Recogido')).style?.color, oscuro.texto);
      final caja = tester.widget<Container>(
        find.descendant(of: find.byType(EtiquetaEstado), matching: find.byType(Container)),
      );
      expect((caja.decoration! as ShapeDecoration).color, oscuro.fondo);
    });

    testWidgets('TalkBack la lee una sola vez como "Estado: …"', (tester) async {
      final semantica = tester.ensureSemantics();
      await mostrar(tester, const EtiquetaEstado('en_camino'));

      expect(find.bySemanticsLabel('Estado: En camino'), findsOneWidget);
      expect(find.bySemanticsLabel('En camino'), findsNothing);
      semantica.dispose();
    });

    testWidgets('las marcas de pendiente, fotos y espera tienen la misma forma de pastilla', (
      tester,
    ) async {
      await mostrar(
        tester,
        const Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            EtiquetaEstado('asignado'),
            EtiquetaPendiente(),
            EtiquetaFotosPendientes(3),
            EtiquetaEsperaIda(),
          ],
        ),
      );

      final formas = [
        for (final caja in tester.widgetList<Container>(
          find.descendant(of: find.byType(Column), matching: find.byType(Container)),
        ))
          if (caja.decoration is ShapeDecoration) caja,
      ];
      expect(formas, hasLength(4));
      for (final caja in formas) {
        final forma = (caja.decoration! as ShapeDecoration).shape as StadiumBorder;
        expect(forma.side.width, 1.5);
        expect(caja.padding, const EdgeInsets.symmetric(horizontal: 12, vertical: 6));
      }
      expect(find.text('Pendiente por enviar'), findsOneWidget);
      expect(find.text('3 fotos por subir'), findsOneWidget);
      expect(find.text('Espera la ida'), findsOneWidget);
      expect(find.byKey(const Key('espera-ida')), findsOneWidget);
    });
  });

  group('cabecera del servicio', () {
    const clave = Key('banda');
    for (final (estado, conBanda) in [
      ('asignado', false),
      ('en_camino', false),
      ('recogido', false),
      ('entregado', false),
      ('novedad', true),
      ('cancelado', true),
    ]) {
      testWidgets('$estado: ${conBanda ? 'lleva' : 'no lleva'} la banda de color', (tester) async {
        await mostrar(
          tester,
          CabeceraServicio(
            servicio: Servicio.desdeJson(servicioJson(estado: estado)),
            ahora: DateTime.utc(2026, 11, 20, 15),
            claveDeBanda: clave,
          ),
        );

        final etiqueta = tester.widget<EtiquetaEstado>(find.byType(EtiquetaEstado));
        expect(
          tester.widget<Container>(find.byKey(clave)).color,
          conBanda ? ColoresArribo.claro.bandaDe(estado).fondo : isNull,
        );
        // Sobre la banda la etiqueta se invierte: si no, sería roja sobre rojo.
        expect(etiqueta.sobreBanda, conBanda);
      });
    }
  });

  group('barra de avance', () {
    test('cuenta los pasos cumplidos: asignado 0, en camino 1, recogido 2, entregado 3', () {
      expect(pasosCumplidos('pendiente_asignar'), 0);
      expect(pasosCumplidos('asignado'), 0);
      expect(pasosCumplidos('en_camino'), 1);
      expect(pasosCumplidos('recogido'), 2);
      expect(pasosCumplidos('entregado'), 3);
    });

    test('en una novedad cuenta hasta el estado que tenía antes; sin él, ninguno', () {
      expect(pasosCumplidos('novedad', estadoPrevio: 'recogido'), 2);
      expect(pasosCumplidos('novedad', estadoPrevio: 'asignado'), 0);
      expect(pasosCumplidos('novedad'), 0);
    });

    final vacio = ColoresArribo.claro.pista;
    final lleno = ColoresArribo.claro.texto;
    final casos = {
      'asignado': [vacio, vacio, vacio],
      'en_camino': [lleno, vacio, vacio],
      'recogido': [lleno, lleno, vacio],
      'entregado': [lleno, lleno, lleno],
    };
    for (final MapEntry(key: estado, value: esperados) in casos.entries) {
      testWidgets('$estado: llena ${esperados.where((c) => c == lleno).length} de 3 tramos', (
        tester,
      ) async {
        await mostrar(tester, BarraDeAvance(estado));

        expect(coloresDeTramos(tester), esperados);
      });
    }

    testWidgets('novedad: llena en rojo hasta donde iba', (tester) async {
      await mostrar(tester, const BarraDeAvance('novedad', estadoPrevio: 'en_camino'));

      expect(coloresDeTramos(tester), [ColoresArribo.claro.peligro, vacio, vacio]);
    });

    testWidgets(
      'en el tema oscuro llena con el color del texto y deja vacíos con la pista oscura',
      (tester) async {
        await mostrar(tester, const BarraDeAvance('en_camino'), brillo: Brightness.dark);

        const o = ColoresArribo.oscuro;
        expect(coloresDeTramos(tester), [o.texto, o.pista, o.pista]);
      },
    );

    testWidgets('cancelado: no muestra la barra', (tester) async {
      final semantica = tester.ensureSemantics();
      await mostrar(tester, const BarraDeAvance('cancelado'));

      expect(find.byKey(const Key('avance-0')), findsNothing);
      expect(find.bySemanticsLabel(RegExp('^Avance')), findsNothing);
      semantica.dispose();
    });

    testWidgets('TalkBack lee la barra una sola vez con el paso y su nombre', (tester) async {
      final semantica = tester.ensureSemantics();
      await mostrar(tester, const BarraDeAvance('recogido'));
      expect(find.bySemanticsLabel('Avance: paso 2 de 3, Recogido'), findsOneWidget);
      expect(find.bySemanticsLabel('Entregado'), findsNothing);

      await mostrar(tester, const BarraDeAvance('novedad', estadoPrevio: 'recogido'));
      expect(find.bySemanticsLabel('Avance: paso 2 de 3, Recogido, con novedad'), findsOneWidget);

      await mostrar(tester, const BarraDeAvance('asignado'));
      expect(find.bySemanticsLabel('Avance: paso 0 de 3'), findsOneWidget);
      semantica.dispose();
    });

    testWidgets('nombra los tres pasos debajo de los tramos', (tester) async {
      await mostrar(tester, const BarraDeAvance('en_camino'));

      for (final paso in ['En camino', 'Recogido', 'Entregado']) {
        expect(find.text(paso, findRichText: true), findsOneWidget);
      }
    });

    testWidgets('con el texto al 200 % en 360 dp cada paso cabe entero en una línea', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(1080, 2400);
      tester.view.devicePixelRatio = 3;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.reset);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);

      await mostrar(
        tester,
        const Padding(
          padding: EdgeInsets.symmetric(horizontal: 16),
          child: BarraDeAvance('recogido'),
        ),
      );

      expect(tester.takeException(), isNull);
      for (final (i, paso) in ['En camino', 'Recogido', 'Entregado'].indexed) {
        final nombre = find.text(paso, findRichText: true);
        final texto = tester.widget<RichText>(nombre);
        final parrafo = tester.renderObject<RenderParagraph>(nombre);
        // El nombre completo en una sola línea, sin cortarse.
        final unaLinea = TextPainter(
          text: texto.text,
          textScaler: texto.textScaler,
          textDirection: TextDirection.ltr,
        )..layout();
        addTearDown(unaLinea.dispose);
        expect(parrafo.didExceedMaxLines, isFalse, reason: paso);
        expect(parrafo.size.height, unaLinea.height, reason: paso);
        expect(parrafo.size.width, closeTo(unaLinea.width, 0.01), reason: paso);
        // Y, achicado si hace falta, no se sale de su tramo.
        final ajustado = find.ancestor(of: nombre, matching: find.byType(FittedBox));
        expect(
          tester.getSize(ajustado).width,
          lessThanOrEqualTo(tester.getSize(find.byKey(Key('avance-$i'))).width),
          reason: paso,
        );
      }
    });
  });
}
