// La versión de esta app. Es la misma de `version:` en pubspec.yaml (`versionApp+compilacionApp`):
// al publicar una nueva se suben las dos, y `test/actualizacion_test.dart` falla si no coinciden.
// Escrita aquí no hace falta un plugin para leerla del APK.

/// Lo que se le muestra al conductor.
const String versionApp = '1.0.0';

/// El número que decide cuál es más nueva. Android no instala uno menor encima de otro mayor.
const int compilacionApp = 1;
