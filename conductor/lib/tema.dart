// Tema de la app: sobrio y legible bajo el sol, con letra grande y botones altos para usar con
// una mano. Hay dos paletas: clara (fondo claro, texto casi negro) y oscura (para la noche). Los
// colores son los mismos tonos del panel web (backend/panel/static/panel/arribo.css), ajustados
// para que se lean al sol directo o de noche: el texto de cada estado sobre su fondo tiene
// contraste de al menos 7:1 en las dos (lo vigila test/tema_test.dart).
// Un protagonista de color por pantalla: el azul es lo que se toca y el amarillo es solo la placa.
// Sin gradientes ni ilustraciones; la única sombra es la muy leve de las tarjetas, en claro.
//
// Las pantallas toman los colores del tema con `context.colores`, nunca de una constante: así
// cambian solos al pasar de claro a oscuro. La excepción son los de la placa y la marca, que son
// iguales de día y de noche, como la placa de verdad.

import 'package:material_ui/material_ui.dart';

/// La placa colombiana: letras oscuras sobre amarillo. Iguales en claro y oscuro.
const Color colorPlacaFondo = Color(0xFFFFCD00);
const Color colorPlacaTexto = Color(0xFF14161A);

/// La marca: la barra superior y el bloque del ingreso, oscuros. Iguales en claro y oscuro.
const Color colorMarca = Color(0xFF14161A);
const Color colorSobreMarca = Color(0xFFFFFFFF);

/// El texto secundario sobre la marca (contraste de 10:1).
const Color colorSobreMarcaSuave = Color(0xFFB9C0C8);

/// El círculo con la inicial del conductor en la barra superior.
const Color colorInicial = Color(0xFF2A2F36);

/// El botón que manda, lleno: el mismo azul de día y de noche, con texto blanco (7:1). De noche
/// lleva un borde más claro para distinguirse de la tarjeta (3:1 o más).
const Color colorBoton = Color(0xFF1F4FBF);
const Color colorBordeBotonDeNoche = Color(0xFF7F9FEF);

/// Texto y fondo de una etiqueta de estado.
typedef ColoresDeEstado = ({Color texto, Color fondo});

/// Los colores propios de Arribo, como extensión del tema.
@immutable
class ColoresArribo extends ThemeExtension<ColoresArribo> {
  const ColoresArribo({
    required this.fondo,
    required this.superficie,
    required this.borde,
    required this.bordeSuave,
    required this.texto,
    required this.textoSecundario,
    required this.acento,
    required this.acentoFondo,
    required this.sobreAcentoFondo,
    required this.peligro,
    required this.peligroFondo,
    required this.aviso,
    required this.avisoFondo,
    required this.regreso,
    required this.regresoFondo,
    required this.pista,
    required this.asignado,
    required this.enCamino,
    required this.recogido,
    required this.entregado,
    required this.novedad,
    required this.otroEstado,
  });

  /// La paleta para el sol.
  static const claro = ColoresArribo(
    fondo: Color(0xFFEEF0F3),
    superficie: Color(0xFFFFFFFF),
    borde: Color(0xFFB9C0C9),
    bordeSuave: Color(0xFFDDE1E7),
    texto: Color(0xFF1B1F24),
    textoSecundario: Color(0xFF49515B),
    acento: Color(0xFF1F4FBF),
    acentoFondo: Color(0xFFE8EEFB),
    sobreAcentoFondo: Color(0xFF1A3F99),
    peligro: Color(0xFFB3261E),
    peligroFondo: Color(0xFFFBE9E8),
    aviso: Color(0xFF774600),
    avisoFondo: Color(0xFFFCF1E1),
    regreso: Color(0xFF08564F),
    regresoFondo: Color(0xFFE1F4F1),
    pista: Color(0xFF808892),
    asignado: (texto: Color(0xFF1A3F99), fondo: Color(0xFFE8EEFB)),
    enCamino: (texto: Color(0xFF553180), fondo: Color(0xFFF2ECF8)),
    recogido: (texto: Color(0xFF774600), fondo: Color(0xFFFCF1E1)),
    entregado: (texto: Color(0xFF12603A), fondo: Color(0xFFEEF8F2)),
    novedad: (texto: Color(0xFF8C1D18), fondo: Color(0xFFFBE9E8)),
    otroEstado: (texto: Color(0xFF3F4650), fondo: Color(0xFFEEF0F3)),
  );

  /// La paleta para la noche: fondos oscuros y los mismos tonos, claros.
  static const oscuro = ColoresArribo(
    fondo: Color(0xFF121417),
    superficie: Color(0xFF20242A),
    borde: Color(0xFF5E6670),
    bordeSuave: Color(0xFF343A43),
    texto: Color(0xFFECEEF1),
    textoSecundario: Color(0xFFB8BEC6),
    acento: Color(0xFFA8C2FF),
    acentoFondo: Color(0xFF1E2A4A),
    sobreAcentoFondo: Color(0xFFA8C2FF),
    peligro: Color(0xFFFFB4AB),
    peligroFondo: Color(0xFF3D1A18),
    aviso: Color(0xFFFFD08A),
    avisoFondo: Color(0xFF3A2A10),
    regreso: Color(0xFF8EE3D6),
    regresoFondo: Color(0xFF10332F),
    pista: Color(0xFF8A929C),
    asignado: (texto: Color(0xFFB9CCFF), fondo: Color(0xFF1E2A4A)),
    enCamino: (texto: Color(0xFFDCC6FF), fondo: Color(0xFF2E2340)),
    recogido: (texto: Color(0xFFFFD08A), fondo: Color(0xFF3A2A10)),
    entregado: (texto: Color(0xFF9EE6BC), fondo: Color(0xFF143323)),
    novedad: (texto: Color(0xFFFFB8B0), fondo: Color(0xFF3D1A18)),
    otroEstado: (texto: Color(0xFFD5DAE0), fondo: Color(0xFF2A2F36)),
  );

  final Color fondo;
  final Color superficie;
  final Color borde;

  /// El borde de las tarjetas y las líneas que separan: apenas se nota. Lo que se toca o se llena
  /// (campos, casillas) lleva uno que sí se distingue.
  final Color bordeSuave;
  final Color texto;
  final Color textoSecundario;
  final Color acento;
  final Color acentoFondo;

  /// Texto e icono de un botón suave (sobre [acentoFondo]).
  final Color sobreAcentoFondo;
  final Color peligro;
  final Color peligroFondo;
  final Color aviso;
  final Color avisoFondo;

  /// Regreso de un evento (el mismo verde azulado del panel).
  final Color regreso;
  final Color regresoFondo;

  /// Lo que falta de una barra de avance: se distingue (3:1) del fondo y de las tarjetas.
  final Color pista;

  final ColoresDeEstado asignado;
  final ColoresDeEstado enCamino;
  final ColoresDeEstado recogido;
  final ColoresDeEstado entregado;

  /// Novedad y cancelado.
  final ColoresDeEstado novedad;

  /// Pendiente de asignar y cualquier estado que la app no conozca.
  final ColoresDeEstado otroEstado;

  /// Texto y fondo de la etiqueta de [estado] (contraste de al menos 7:1).
  ColoresDeEstado deEstado(String estado) => switch (estado) {
    'asignado' => asignado,
    'en_camino' => enCamino,
    'recogido' => recogido,
    'entregado' => entregado,
    'novedad' || 'cancelado' => novedad,
    _ => otroEstado,
  };

  /// La etiqueta llena de un estado, y la banda de una novedad o un cancelado: los mismos dos
  /// colores de [deEstado], con el oscuro siempre de fondo y el claro siempre de texto (mismo
  /// contraste). Al sol, un color lleno se reconoce antes que uno pálido; de noche no encandila.
  ColoresDeEstado bandaDe(String estado) {
    final colores = deEstado(estado);
    return colores.fondo.computeLuminance() < colores.texto.computeLuminance()
        ? colores
        : (texto: colores.fondo, fondo: colores.texto);
  }

  @override
  ColoresArribo copyWith({
    Color? fondo,
    Color? superficie,
    Color? borde,
    Color? bordeSuave,
    Color? texto,
    Color? textoSecundario,
    Color? acento,
    Color? acentoFondo,
    Color? sobreAcentoFondo,
    Color? peligro,
    Color? peligroFondo,
    Color? aviso,
    Color? avisoFondo,
    Color? regreso,
    Color? regresoFondo,
    Color? pista,
    ColoresDeEstado? asignado,
    ColoresDeEstado? enCamino,
    ColoresDeEstado? recogido,
    ColoresDeEstado? entregado,
    ColoresDeEstado? novedad,
    ColoresDeEstado? otroEstado,
  }) => ColoresArribo(
    fondo: fondo ?? this.fondo,
    superficie: superficie ?? this.superficie,
    borde: borde ?? this.borde,
    bordeSuave: bordeSuave ?? this.bordeSuave,
    texto: texto ?? this.texto,
    textoSecundario: textoSecundario ?? this.textoSecundario,
    acento: acento ?? this.acento,
    acentoFondo: acentoFondo ?? this.acentoFondo,
    sobreAcentoFondo: sobreAcentoFondo ?? this.sobreAcentoFondo,
    peligro: peligro ?? this.peligro,
    peligroFondo: peligroFondo ?? this.peligroFondo,
    aviso: aviso ?? this.aviso,
    avisoFondo: avisoFondo ?? this.avisoFondo,
    regreso: regreso ?? this.regreso,
    regresoFondo: regresoFondo ?? this.regresoFondo,
    pista: pista ?? this.pista,
    asignado: asignado ?? this.asignado,
    enCamino: enCamino ?? this.enCamino,
    recogido: recogido ?? this.recogido,
    entregado: entregado ?? this.entregado,
    novedad: novedad ?? this.novedad,
    otroEstado: otroEstado ?? this.otroEstado,
  );

  @override
  ColoresArribo lerp(ColoresArribo? other, double t) {
    if (other == null) return this;
    Color c(Color a, Color b) => Color.lerp(a, b, t)!;
    ColoresDeEstado e(ColoresDeEstado a, ColoresDeEstado b) =>
        (texto: c(a.texto, b.texto), fondo: c(a.fondo, b.fondo));
    return ColoresArribo(
      fondo: c(fondo, other.fondo),
      superficie: c(superficie, other.superficie),
      borde: c(borde, other.borde),
      bordeSuave: c(bordeSuave, other.bordeSuave),
      texto: c(texto, other.texto),
      textoSecundario: c(textoSecundario, other.textoSecundario),
      acento: c(acento, other.acento),
      acentoFondo: c(acentoFondo, other.acentoFondo),
      sobreAcentoFondo: c(sobreAcentoFondo, other.sobreAcentoFondo),
      peligro: c(peligro, other.peligro),
      peligroFondo: c(peligroFondo, other.peligroFondo),
      aviso: c(aviso, other.aviso),
      avisoFondo: c(avisoFondo, other.avisoFondo),
      regreso: c(regreso, other.regreso),
      regresoFondo: c(regresoFondo, other.regresoFondo),
      pista: c(pista, other.pista),
      asignado: e(asignado, other.asignado),
      enCamino: e(enCamino, other.enCamino),
      recogido: e(recogido, other.recogido),
      entregado: e(entregado, other.entregado),
      novedad: e(novedad, other.novedad),
      otroEstado: e(otroEstado, other.otroEstado),
    );
  }
}

extension ColoresDelTema on BuildContext {
  /// Los colores de Arribo del tema vigente (claro u oscuro).
  ColoresArribo get colores => Theme.of(this).extension<ColoresArribo>() ?? ColoresArribo.claro;
}

/// La letra de la app: la de Android. Se nombra para que sea la misma en todos los celulares.
const fuenteArribo = 'Roboto';

/// Alto mínimo de los botones: más que los 48 dp de Material, para tocarlos con el pulgar.
const double altoBoton = 56;

/// Alto del botón que manda en una pantalla ("Marcar …", "Tomar foto").
const double altoBotonPrincipal = 64;

/// Esquinas de las tarjetas.
const double radioTarjeta = 16;

/// Esquinas de los botones y de los campos de texto.
const double radioControl = 12;

/// Cuánto dura una transición dentro de una pantalla (la franja sin señal, el recuadro de estado,
/// el cambio de la tarjeta activa): 250 ms, o nada si en Android se quitaron las animaciones.
/// Todas las animaciones de la app usan esta; las transiciones entre pantallas no se tocan.
Duration duracionDeTransicion(BuildContext context) =>
    MediaQuery.disableAnimationsOf(context) ? Duration.zero : const Duration(milliseconds: 250);

/// La placa en grande: letras pesadas y separadas, como en la placa de verdad, y la cifra de ancho
/// fijo para compararla de un vistazo. Sin color: lo pone la caja donde va (`PlacaVehiculo`).
const estiloPlaca = TextStyle(
  fontSize: 36,
  fontWeight: FontWeight.w800,
  letterSpacing: 2.5,
  height: 1.1,
  fontFeatures: [FontFeature.tabularFigures()],
);

/// La placa en las tarjetas compactas.
const estiloPlacaCompacta = TextStyle(
  fontSize: 20,
  fontWeight: FontWeight.w800,
  letterSpacing: 1.5,
  height: 1.15,
  fontFeatures: [FontFeature.tabularFigures()],
);

/// El botón que manda en una pantalla: más alto y con letra más grande. Sirve lleno o con borde:
/// el color lo pone el botón.
ButtonStyle estiloBotonPrincipal(BuildContext context) => ButtonStyle(
  minimumSize: const WidgetStatePropertyAll(Size(64, altoBotonPrincipal)),
  iconSize: const WidgetStatePropertyAll(26),
  textStyle: WidgetStatePropertyAll(
    Theme.of(context).textTheme.labelLarge
        ?.copyWith(fontSize: 20, fontWeight: FontWeight.w700, height: 1.2),
  ),
);

/// Borde de los campos de texto: se distingue del fondo en las dos paletas.
const _bordeCampo = Color(0xFF8A929C);

/// El tamaño del texto corriente (`bodyLarge`).
const double tamanoCuerpo = 17;

TextStyle _letra(double tamano, FontWeight peso, [double? alto]) =>
    TextStyle(fontSize: tamano, fontWeight: peso, height: alto, letterSpacing: 0);

/// El tema claro ([Brightness.light], el de siempre) o el oscuro.
ThemeData temaArribo([Brightness brillo = Brightness.light]) {
  final oscuro = brillo == Brightness.dark;
  final c = oscuro ? ColoresArribo.oscuro : ColoresArribo.claro;
  final esquema = oscuro
      ? ColorScheme.dark(
          primary: c.acento,
          onPrimary: const Color(0xFF0B1F4D),
          primaryContainer: c.acentoFondo,
          onPrimaryContainer: c.texto,
          secondary: c.acento,
          onSecondary: const Color(0xFF0B1F4D),
          surface: c.superficie,
          onSurface: c.texto,
          onSurfaceVariant: c.textoSecundario,
          surfaceContainerLowest: c.fondo,
          surfaceContainerLow: c.fondo,
          surfaceContainer: c.superficie,
          surfaceContainerHigh: c.superficie,
          surfaceContainerHighest: c.superficie,
          outline: _bordeCampo,
          outlineVariant: c.borde,
          error: c.peligro,
          onError: const Color(0xFF410E0B),
          // Los avisos flotantes (SnackBar) van claros sobre la pantalla oscura.
          inverseSurface: c.texto,
          onInverseSurface: c.fondo,
          inversePrimary: ColoresArribo.claro.acento,
          surfaceTint: Colors.transparent,
        )
      : ColorScheme.light(
          primary: c.acento,
          onPrimary: Colors.white,
          primaryContainer: c.acentoFondo,
          onPrimaryContainer: c.texto,
          secondary: c.acento,
          onSecondary: Colors.white,
          surface: c.superficie,
          onSurface: c.texto,
          onSurfaceVariant: c.textoSecundario,
          surfaceContainerLowest: c.superficie,
          surfaceContainerLow: c.fondo,
          surfaceContainer: c.fondo,
          surfaceContainerHigh: c.superficie,
          surfaceContainerHighest: c.superficie,
          outline: _bordeCampo,
          outlineVariant: c.borde,
          error: c.peligro,
          onError: Colors.white,
          surfaceTint: Colors.transparent,
        );

  final base = ThemeData(colorScheme: esquema, useMaterial3: true);
  final textos = base.textTheme
      .copyWith(
        // Sin espacio entre letras en ninguno: el de Material deja el texto suelto. La negrita es
        // solo para lo que manda; lo demás se distingue por tamaño y color.
        headlineSmall: _letra(26, FontWeight.w700, 1.25),
        titleLarge: _letra(20, FontWeight.w700, 1.25),
        titleMedium: _letra(18, FontWeight.w500, 1.3),
        bodyLarge: _letra(tamanoCuerpo, FontWeight.w400, 1.4),
        bodyMedium: _letra(16, FontWeight.w400, 1.4),
        bodySmall: _letra(16, FontWeight.w400, 1.35),
        labelLarge: _letra(18, FontWeight.w500),
        labelMedium: _letra(16, FontWeight.w700),
      )
      .apply(fontFamily: fuenteArribo, bodyColor: c.texto, displayColor: c.texto);

  const forma = RoundedRectangleBorder(
    borderRadius: BorderRadius.all(Radius.circular(radioControl)),
  );

  return base.copyWith(
    scaffoldBackgroundColor: c.fondo,
    textTheme: textos,
    extensions: [c],
    appBarTheme: AppBarTheme(
      // Oscura, como el ingreso: la misma marca en toda la app.
      backgroundColor: colorMarca,
      foregroundColor: colorSobreMarca,
      elevation: 0,
      scrolledUnderElevation: 0,
      surfaceTintColor: Colors.transparent,
      centerTitle: false,
      titleTextStyle: const TextStyle(
        fontFamily: fuenteArribo,
        fontSize: 22,
        fontWeight: FontWeight.w700,
        letterSpacing: 0,
        color: colorSobreMarca,
      ),
      // De noche la barra y la pantalla son casi iguales: las separa una línea.
      shape: oscuro ? Border(bottom: BorderSide(color: c.bordeSuave)) : null,
    ),
    cardTheme: CardThemeData(
      color: c.superficie,
      elevation: oscuro ? 0 : 1.5,
      shadowColor: const Color(0x4014161A),
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        side: BorderSide(color: c.bordeSuave),
        borderRadius: const BorderRadius.all(Radius.circular(radioTarjeta)),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style:
          FilledButton.styleFrom(
            minimumSize: const Size(64, altoBoton),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            backgroundColor: colorBoton,
            foregroundColor: Colors.white,
            textStyle: textos.labelLarge,
            shape: forma,
          ).copyWith(
            side: WidgetStateProperty.resolveWith(
              (estados) => oscuro && !estados.contains(WidgetState.disabled)
                  ? const BorderSide(color: colorBordeBotonDeNoche, width: 1.5)
                  : null,
            ),
          ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(64, altoBoton),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        // Con fondo propio: el acento sobre el gris de la pantalla no llega a 7:1; sobre blanco sí.
        backgroundColor: c.superficie,
        foregroundColor: c.acento,
        textStyle: textos.labelLarge,
        side: BorderSide(color: c.acento, width: 1.5),
        shape: forma,
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        minimumSize: const Size(64, 52),
        foregroundColor: c.acento,
        textStyle: textos.labelLarge,
        shape: forma,
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: c.superficie,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 18),
      border: const OutlineInputBorder(
        borderRadius: BorderRadius.all(Radius.circular(radioControl)),
      ),
      enabledBorder: const OutlineInputBorder(
        borderRadius: BorderRadius.all(Radius.circular(radioControl)),
        borderSide: BorderSide(color: _bordeCampo),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: const BorderRadius.all(Radius.circular(radioControl)),
        borderSide: BorderSide(color: c.acento, width: 2),
      ),
      labelStyle: TextStyle(fontFamily: fuenteArribo, fontSize: 18, color: c.textoSecundario),
      floatingLabelStyle: TextStyle(fontFamily: fuenteArribo, fontSize: 18, color: c.acento),
      errorStyle: TextStyle(fontFamily: fuenteArribo, fontSize: 15, color: c.peligro),
      helperStyle: TextStyle(fontFamily: fuenteArribo, fontSize: 15, color: c.textoSecundario),
    ),
    dividerTheme: DividerThemeData(color: c.bordeSuave, space: 1, thickness: 1),
    progressIndicatorTheme: ProgressIndicatorThemeData(color: c.acento),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      contentTextStyle: textos.bodyLarge?.copyWith(
        color: oscuro ? esquema.onInverseSurface : Colors.white,
      ),
    ),
  );
}
