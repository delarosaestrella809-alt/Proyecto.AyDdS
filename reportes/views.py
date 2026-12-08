"""
Vistas del módulo de reportes (RF-15, solo Administrador).

Cuatro reportes por rango de fechas:

* nivel de inventario;
* productos más vendidos;
* ingresos por ventas;
* rendimiento de entregas (pedidos entregados por repartidor).

Todos se pueden descargar en CSV con el parámetro ?csv=<reporte>.
"""

import csv
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, F, Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from catalogo.models import Producto
from pedidos.models import DetallePedido, Pago, Pedido
from usuarios.decoradores import rol_requerido
from usuarios.models import Usuario

# Un pedido cancelado o devuelto no cuenta como venta
ESTADOS_QUE_NO_VENDEN = [Pedido.Estado.CANCELADO, Pedido.Estado.DEVUELTO]

# Días que abarca el reporte cuando el usuario no elige fechas
DIAS_POR_OMISION = 30


# ==================================================================
# Funciones de apoyo
# ==================================================================

def leer_fecha(texto, por_omision):
    """Convierte un texto 'AAAA-MM-DD' en fecha; si no se puede, usa la dada."""
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return por_omision


def rango_del_dia(desde, hasta):
    """
    Convierte dos fechas en el rango completo de instantes que abarcan.

    Se arma en Python y no con el filtro __date porque MySQL necesita sus
    tablas de zonas horarias cargadas para resolverlo, y así el reporte
    funciona en cualquier instalación.
    """
    zona = timezone.get_current_timezone()
    inicio = datetime.combine(desde, time.min).replace(tzinfo=zona)
    fin = datetime.combine(hasta, time.max).replace(tzinfo=zona)
    return inicio, fin


def importe():
    """Expresión para sumar cantidad por precio unitario en la base de datos."""
    return Sum(
        F("cantidad") * F("precio_unitario"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )


def responder_csv(nombre, encabezados, filas):
    """
    Devuelve un archivo CSV listo para descargar.

    Se escribe con 'utf-8-sig' (con marca BOM) para que Excel en Windows
    abra bien los acentos y las eñes.
    """
    # El charset debe quedar en utf-8: si se declara utf-8-sig, Django le
    # pone la marca BOM a cada texto que se escribe y el archivo acaba con
    # un carácter raro al principio de cada renglón.
    respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}.csv"'
    respuesta.write("﻿")  # Una sola marca, al principio del archivo

    escritor = csv.writer(respuesta)
    escritor.writerow(encabezados)
    escritor.writerows(filas)
    return respuesta


# ==================================================================
# Cálculo de cada reporte
# ==================================================================

def reporte_inventario():
    """
    Nivel de inventario: existencias actuales de los artículos a la venta.

    No depende del rango de fechas porque es una foto del momento.
    """
    productos = Producto.objects.filter(activo=True).select_related("categoria")

    filas = []
    valor_total = Decimal("0.00")
    en_alerta = 0

    for producto in productos:
        valor = producto.precio * producto.stock
        valor_total += valor
        if producto.stock_bajo:
            en_alerta += 1
        filas.append(
            {
                "nombre": producto.nombre,
                "categoria": producto.categoria.nombre,
                "stock": producto.stock,
                "stock_minimo": producto.stock_minimo,
                "precio": producto.precio,
                "valor": valor,
                "en_alerta": producto.stock_bajo,
            }
        )

    return {
        "filas": filas,
        "total_articulos": len(filas),
        "total_unidades": sum(fila["stock"] for fila in filas),
        "valor_total": valor_total,
        "en_alerta": en_alerta,
    }


def reporte_mas_vendidos(inicio, fin):
    """Productos más vendidos dentro del rango, por unidades."""
    consulta = (
        DetallePedido.objects.filter(pedido__fecha__range=(inicio, fin))
        .exclude(pedido__estado__in=ESTADOS_QUE_NO_VENDEN)
        .values("producto__nombre", "producto__categoria__nombre")
        .annotate(unidades=Sum("cantidad"), importe=importe())
        .order_by("-unidades")
    )

    filas = [
        {
            "nombre": fila["producto__nombre"],
            "categoria": fila["producto__categoria__nombre"],
            "unidades": fila["unidades"],
            "importe": fila["importe"] or Decimal("0.00"),
        }
        for fila in consulta
    ]

    return {
        "filas": filas,
        "total_unidades": sum(fila["unidades"] for fila in filas),
        "total_importe": sum(
            (fila["importe"] for fila in filas), Decimal("0.00")
        ),
    }


def reporte_ingresos(inicio, fin):
    """Ingresos por ventas del rango, con el desglose por método de pago."""
    pedidos = Pedido.objects.filter(fecha__range=(inicio, fin)).exclude(
        estado__in=ESTADOS_QUE_NO_VENDEN
    )

    resumen = pedidos.aggregate(
        total=Coalesce(Sum("total"), Decimal("0.00")),
        cantidad=Count("id"),
    )

    por_metodo = (
        Pago.objects.filter(pedido__in=pedidos)
        .values("metodo")
        .annotate(total=Sum("monto"), cantidad=Count("id"))
        .order_by("-total")
    )

    etiquetas = dict(Pago.Metodo.choices)
    filas = [
        {
            "metodo": etiquetas.get(fila["metodo"], fila["metodo"]),
            "cantidad": fila["cantidad"],
            "total": fila["total"] or Decimal("0.00"),
        }
        for fila in por_metodo
    ]

    promedio = (
        resumen["total"] / resumen["cantidad"]
        if resumen["cantidad"]
        else Decimal("0.00")
    )

    # Lo que se perdió por cancelaciones y devoluciones, como referencia
    perdido = Pedido.objects.filter(
        fecha__range=(inicio, fin), estado__in=ESTADOS_QUE_NO_VENDEN
    ).aggregate(total=Coalesce(Sum("total"), Decimal("0.00")))["total"]

    return {
        "filas": filas,
        "total": resumen["total"],
        "pedidos": resumen["cantidad"],
        "promedio": promedio,
        "cancelado": perdido,
    }


def reporte_entregas(inicio, fin):
    """Rendimiento de entregas: pedidos entregados por cada repartidor."""
    entregados = Pedido.objects.filter(
        fecha__range=(inicio, fin), estado=Pedido.Estado.ENTREGADO
    )

    consulta = (
        entregados.values(
            "repartidor__first_name", "repartidor__last_name", "repartidor__correo"
        )
        .annotate(entregas=Count("id"), total=Sum("total"))
        .order_by("-entregas")
    )

    filas = []
    for fila in consulta:
        nombre = (
            f"{fila['repartidor__first_name'] or ''} "
            f"{fila['repartidor__last_name'] or ''}"
        ).strip()
        filas.append(
            {
                "repartidor": nombre or "Sin repartidor asignado",
                "correo": fila["repartidor__correo"] or "",
                "entregas": fila["entregas"],
                "total": fila["total"] or Decimal("0.00"),
            }
        )

    # Pedidos del rango que todavía no llegan a su destino
    en_camino = Pedido.objects.filter(
        fecha__range=(inicio, fin), estado=Pedido.Estado.EN_CAMINO
    ).count()

    return {
        "filas": filas,
        "total_entregas": sum(fila["entregas"] for fila in filas),
        "repartidores_activos": len(filas),
        "en_camino": en_camino,
    }


# ==================================================================
# RF-15 Pantalla de reportes
# ==================================================================

@rol_requerido(Usuario.Rol.ADMINISTRADOR)
def panel(request):
    """
    P-15 Reportes.

    Calcula los cuatro reportes del rango elegido y, si viene el parámetro
    ?csv=<reporte>, devuelve ese mismo reporte como archivo descargable.
    """
    hoy = timezone.localdate()
    desde = leer_fecha(request.GET.get("desde"), hoy - timedelta(days=DIAS_POR_OMISION))
    hasta = leer_fecha(request.GET.get("hasta"), hoy)

    # Si el usuario invierte las fechas, se acomodan solas
    if desde > hasta:
        desde, hasta = hasta, desde

    inicio, fin = rango_del_dia(desde, hasta)

    inventario = reporte_inventario()
    mas_vendidos = reporte_mas_vendidos(inicio, fin)
    ingresos = reporte_ingresos(inicio, fin)
    entregas = reporte_entregas(inicio, fin)

    # --- Descarga en CSV (RF-15) ---
    descarga = request.GET.get("csv", "").strip()
    if descarga:
        return descargar_csv(descarga, desde, hasta, inventario, mas_vendidos,
                             ingresos, entregas)

    contexto = {
        "desde": desde,
        "hasta": hasta,
        "inventario": inventario,
        "mas_vendidos": mas_vendidos,
        "mas_vendidos_top": mas_vendidos["filas"][:10],
        "ingresos": ingresos,
        "entregas": entregas,
    }
    return render(request, "reportes/panel.html", contexto)


def descargar_csv(reporte, desde, hasta, inventario, mas_vendidos, ingresos, entregas):
    """Arma el archivo CSV del reporte que se pidió (RF-15)."""
    periodo = f"{desde:%Y%m%d}-{hasta:%Y%m%d}"

    if reporte == "inventario":
        return responder_csv(
            f"inventario_{periodo}",
            ["Artículo", "Categoría", "Stock", "Stock mínimo", "Precio", "Valor", "En alerta"],
            [
                [
                    fila["nombre"], fila["categoria"], fila["stock"],
                    fila["stock_minimo"], fila["precio"], fila["valor"],
                    "Sí" if fila["en_alerta"] else "No",
                ]
                for fila in inventario["filas"]
            ],
        )

    if reporte == "mas_vendidos":
        return responder_csv(
            f"mas_vendidos_{periodo}",
            ["Artículo", "Categoría", "Unidades vendidas", "Importe"],
            [
                [fila["nombre"], fila["categoria"], fila["unidades"], fila["importe"]]
                for fila in mas_vendidos["filas"]
            ],
        )

    if reporte == "ingresos":
        filas = [
            [fila["metodo"], fila["cantidad"], fila["total"]]
            for fila in ingresos["filas"]
        ]
        filas.append(["TOTAL", ingresos["pedidos"], ingresos["total"]])
        return responder_csv(
            f"ingresos_{periodo}",
            ["Método de pago", "Pedidos", "Importe"],
            filas,
        )

    if reporte == "entregas":
        return responder_csv(
            f"entregas_{periodo}",
            ["Repartidor", "Correo", "Pedidos entregados", "Importe entregado"],
            [
                [fila["repartidor"], fila["correo"], fila["entregas"], fila["total"]]
                for fila in entregas["filas"]
            ],
        )

    # Si piden un reporte que no existe, se devuelve un CSV vacío con aviso
    return responder_csv("reporte", ["Aviso"], [["El reporte solicitado no existe."]])
