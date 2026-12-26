"""Orden de facturación (1a-19b): el total con IVA y la verificación al registrar la factura.

La orden de facturación es la relación de cobro armada (o una línea suelta): Arribo calcula el
subtotal, el IVA de la configuración (si lo lleva: se pregunta) y el total. Al registrar la factura, el facturador digita el
número y el total que le dio su programa de facturación; aquí se comprueba, con las reglas de
`nucleo/facturacion.py`, que el total sea el de la orden y que el número no esté ya registrado, y
solo entonces se factura con las operaciones de siempre (que dejan el historial).

Dos facturaciones al mismo tiempo con el mismo número se ordenan con un bloqueo de PostgreSQL
por número: la segunda ya ve el número usado.
"""
from decimal import Decimal

from django.db import connection, transaction

from configuracion.models import configuracion_vigente
from nucleo import facturacion as reglas
from nucleo.cobro import CobroInvalido, EstadoCobro
from nucleo.cuenta_cobro import numero_de_cuenta, verificar_emision
from nucleo.relacion import EstadoRelacion

from . import operaciones, relaciones
from .models import CuentaDeCobro, LineaCobro, RelacionCobro


def porcentaje_iva() -> Decimal:
    return configuracion_vigente().porcentaje_iva


def liquidar_lineas(lineas, porcentaje=None) -> reglas.Liquidacion:
    porcentaje = porcentaje_iva() if porcentaje is None else porcentaje
    return reglas.liquidar((linea.valor or Decimal(0) for linea in lineas), porcentaje)


def liquidar_relacion(relacion, lineas) -> reglas.Liquidacion:
    return liquidar_lineas(lineas, relaciones.porcentaje_iva_de(relacion))


def relacion_de(linea) -> RelacionCobro | None:
    """La relación con la que se factura la línea (armada) o con la que se facturó; None si va
    suelta. Una línea que estuvo en una relación descartada o anulada va suelta."""
    if linea.porcentaje_iva is not None:
        return None
    if linea.numero_factura:
        return RelacionCobro.objects.filter(
            incluidas__linea=linea, numero_factura=linea.numero_factura
        ).first()
    return RelacionCobro.objects.filter(
        incluidas__linea=linea, incluidas__reservada=True
    ).first()


def donde_esta_la_factura(numero: str, *, excepto=()) -> str | None:
    """Dónde está ya registrado ese número: en una línea facturada o pagada, o en una cuenta de
    cobro (también anulada: su número no se repite)."""
    if CuentaDeCobro.objects.filter(numero__iexact=numero.strip()).exists():
        return "las cuentas de cobro"
    linea = (
        LineaCobro.objects.filter(
            numero_factura__iexact=numero.strip(),
            estado__in=(EstadoCobro.FACTURADO.value, EstadoCobro.PAGADO.value),
        )
        .exclude(pk__in=list(excepto))
        .order_by("pk")
        .first()
    )
    return None if linea is None else f"la línea de cobro del servicio N.º {linea.servicio_id}"


def _bloquear_numero(numero: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            [f"factura:{reglas.normalizar_numero(numero)}"],
        )


def porcentaje_para(lleva_iva: bool) -> Decimal:
    """El IVA que se suma según la respuesta a "¿Lleva IVA?"."""
    return reglas.porcentaje_a_aplicar(lleva_iva, porcentaje_iva())


def _exigir_que_cobre_con_factura() -> None:
    if configuracion_vigente().cobra_con_cuenta:
        raise CobroInvalido("La empresa cobra con cuenta de cobro, que numera Arribo")


def facturar_linea(linea, numero, total_factura, *, actor, lleva_iva=True, mostrar_valores=True):
    """Factura una línea suelta si el total digitado es su valor (más IVA, si lo lleva) y el número
    está libre."""
    _exigir_que_cobre_con_factura()
    with transaction.atomic():
        _bloquear_numero(numero)
        bloqueada = LineaCobro.objects.select_for_update().get(pk=linea.pk)
        if bloqueada.estado != EstadoCobro.POR_FACTURAR:
            raise CobroInvalido("Solo se factura una línea por facturar")
        porcentaje = porcentaje_para(lleva_iva)
        cuenta = liquidar_lineas([bloqueada], porcentaje)
        reglas.verificar_total(cuenta.total, total_factura, mostrar_valores=mostrar_valores)
        reglas.verificar_numero_libre(numero, donde_esta_la_factura(numero, excepto=[bloqueada.pk]))
        bloqueada.porcentaje_iva = porcentaje  # su orden se vuelve a imprimir igual
        bloqueada.save(update_fields=["porcentaje_iva"])
        return operaciones.facturar(bloqueada, numero, actor=actor)


def facturar_relacion(relacion, numero, total_factura, *, actor) -> RelacionCobro:
    """Factura toda la relación si el total digitado es el de su orden y el número está libre."""
    _exigir_que_cobre_con_factura()
    with transaction.atomic():
        _bloquear_numero(numero)
        bloqueada = RelacionCobro.objects.select_for_update().get(pk=relacion.pk)
        if bloqueada.estado != EstadoRelacion.ARMADA:
            raise CobroInvalido("Solo se factura una relación armada")
        lineas = list(
            LineaCobro.objects.filter(
                inclusiones__relacion=bloqueada, inclusiones__reservada=True
            )
        )
        cuenta = liquidar_relacion(bloqueada, lineas)
        reglas.verificar_total(cuenta.total, total_factura)
        reglas.verificar_numero_libre(
            numero, donde_esta_la_factura(numero, excepto=[linea.pk for linea in lineas])
        )
        return relaciones.facturar(bloqueada, numero, actor=actor)


# --- Cuenta de cobro ---------------------------------------------------------------------------


def cuenta_de_cobro(numero: str) -> CuentaDeCobro | None:
    return CuentaDeCobro.objects.filter(numero=numero).first() if numero else None


def _emitir(total: Decimal, porcentaje: Decimal, *, actor) -> CuentaDeCobro:
    """La siguiente cuenta de cobro. Dos emisiones al tiempo se ordenan con un bloqueo: ni repiten
    número ni dejan huecos (si algo falla después, el número no se gasta)."""
    empresa = configuracion_vigente()
    if not empresa.cobra_con_cuenta:
        raise CobroInvalido("La empresa cobra con factura; se cambia en Configuración → Facturación")
    verificar_emision(empresa.empresa_nombre, empresa.empresa_nit, porcentaje)
    _bloquear_numero("cuenta de cobro")
    ultima = CuentaDeCobro.objects.first()
    consecutivo = ultima.consecutivo + 1 if ultima else 1
    while donde_esta_la_factura(numero_de_cuenta(consecutivo)):  # digitado antes como factura
        consecutivo += 1
    return CuentaDeCobro.objects.create(
        consecutivo=consecutivo,
        numero=numero_de_cuenta(consecutivo),
        total=total,
        emitida_por=actor,
    )


def emitir_cuenta_de_linea(linea, *, actor) -> CuentaDeCobro:
    with transaction.atomic():
        bloqueada = LineaCobro.objects.select_for_update().get(pk=linea.pk)
        if bloqueada.estado != EstadoCobro.POR_FACTURAR:
            raise CobroInvalido("Solo se cobra una línea por facturar")
        cuenta = _emitir(bloqueada.valor, Decimal(0), actor=actor)
        bloqueada.porcentaje_iva = Decimal(0)
        bloqueada.save(update_fields=["porcentaje_iva"])
        operaciones.facturar(bloqueada, cuenta.numero, actor=actor)
        return cuenta


def emitir_cuenta_de_relacion(relacion, *, actor) -> CuentaDeCobro:
    with transaction.atomic():
        bloqueada = RelacionCobro.objects.select_for_update().get(pk=relacion.pk)
        if bloqueada.estado != EstadoRelacion.ARMADA:
            raise CobroInvalido("Solo se cobra una relación armada")
        lineas = LineaCobro.objects.filter(
            inclusiones__relacion=bloqueada, inclusiones__reservada=True
        )
        liquidacion = liquidar_relacion(bloqueada, lineas)
        cuenta = _emitir(liquidacion.total, liquidacion.porcentaje_iva, actor=actor)
        relaciones.facturar(bloqueada, cuenta.numero, actor=actor)
        return cuenta


def anular_cuenta_de_relacion(relacion, motivo, *, actor) -> RelacionCobro:
    """Una factura no se anula aquí: la hizo otro programa y se anula línea por línea."""
    if cuenta_de_cobro(relacion.numero_factura) is None:
        raise CobroInvalido("Esta relación no tiene una cuenta de cobro")
    return relaciones.anular_cuenta(relacion, motivo, actor=actor)
