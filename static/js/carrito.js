/* ==========================================================
   Carrito de compras sin recargar la página (RF-09)

   Tres cosas hace este archivo:
     1. El botón "Agregar al carrito" del catálogo y de la ficha.
     2. Los cambios de cantidad y el botón de eliminar del carrito.
     3. El numerito del carrito en la barra superior y el total.

   Todo se manda con fetch() y el servidor contesta en JSON.
   ========================================================== */

(function () {
  "use strict";

  /** Devuelve el token CSRF que Django dejó en la página (RNF-03). */
  function tokenCsrf() {
    var campo = document.querySelector("#formulario-csrf [name=csrfmiddlewaretoken]");
    return campo ? campo.value : "";
  }

  /** Muestra un aviso flotante abajo a la derecha. */
  function avisar(mensaje, esError) {
    var contenedor = document.getElementById("avisos-carrito");
    if (!contenedor) {
      return;
    }

    var aviso = document.createElement("div");
    aviso.className =
      "toast align-items-center text-bg-" +
      (esError ? "danger" : "success") +
      " border-0";
    aviso.setAttribute("role", "alert");
    aviso.innerHTML =
      '<div class="d-flex">' +
      '<div class="toast-body"></div>' +
      '<button type="button" class="btn-close btn-close-white me-2 m-auto"' +
      ' data-bs-dismiss="toast" aria-label="Cerrar"></button>' +
      "</div>";
    aviso.querySelector(".toast-body").textContent = mensaje;

    contenedor.appendChild(aviso);
    var instancia = new bootstrap.Toast(aviso, { delay: 3000 });
    instancia.show();
    aviso.addEventListener("hidden.bs.toast", function () {
      aviso.remove();
    });
  }

  /** Actualiza el numerito del carrito y el total de la pantalla. */
  function refrescarResumen(datos) {
    var contador = document.getElementById("contador-carrito");
    if (contador && typeof datos.contador !== "undefined") {
      contador.textContent = datos.contador;
    }

    var total = document.getElementById("total-carrito");
    if (total && datos.total) {
      total.textContent = datos.total;
    }

    var articulos = document.getElementById("articulos-carrito");
    if (articulos && typeof datos.contador !== "undefined") {
      articulos.textContent = datos.contador;
    }
  }

  /** Manda la petición al servidor y devuelve la respuesta en JSON. */
  function enviar(url, cuerpo) {
    return fetch(url, {
      method: "POST",
      headers: {
        "X-CSRFToken": tokenCsrf(),
        "X-Requested-With": "XMLHttpRequest",
      },
      body: cuerpo,
    }).then(function (respuesta) {
      return respuesta.json().then(function (datos) {
        return { ok: respuesta.ok, datos: datos };
      });
    });
  }

  // ----------------------------------------------------------
  // 1. Botón "Agregar al carrito"
  // ----------------------------------------------------------
  document.addEventListener("click", function (evento) {
    var boton = evento.target.closest(".boton-agregar-carrito");
    if (!boton) {
      return;
    }
    evento.preventDefault();

    var cuerpo = new FormData();
    var campoCantidad = document.getElementById(boton.dataset.cantidad || "");
    cuerpo.append("cantidad", campoCantidad ? campoCantidad.value : "1");

    boton.disabled = true;
    enviar(boton.dataset.url, cuerpo)
      .then(function (resultado) {
        refrescarResumen(resultado.datos);
        avisar(resultado.datos.mensaje, !resultado.ok);
      })
      .catch(function () {
        avisar("No se pudo agregar el artículo. Intenta de nuevo.", true);
      })
      .finally(function () {
        boton.disabled = false;
      });
  });

  // ----------------------------------------------------------
  // 2. Cambiar la cantidad de un renglón del carrito
  // ----------------------------------------------------------
  document.addEventListener("change", function (evento) {
    var campo = evento.target.closest(".cantidad-item");
    if (!campo) {
      return;
    }

    var cuerpo = new FormData();
    cuerpo.append("cantidad", campo.value);

    enviar(campo.dataset.url, cuerpo)
      .then(function (resultado) {
        if (!resultado.ok) {
          avisar(resultado.datos.mensaje, true);
          if (resultado.datos.cantidad) {
            campo.value = resultado.datos.cantidad;
          }
          return;
        }
        var subtotal = document.getElementById("subtotal-" + campo.dataset.item);
        if (subtotal) {
          subtotal.textContent = resultado.datos.subtotal;
        }
        refrescarResumen(resultado.datos);
      })
      .catch(function () {
        avisar("No se pudo actualizar la cantidad.", true);
      });
  });

  // ----------------------------------------------------------
  // 3. Quitar un renglón del carrito
  // ----------------------------------------------------------
  document.addEventListener("click", function (evento) {
    var boton = evento.target.closest(".boton-quitar-item");
    if (!boton) {
      return;
    }
    evento.preventDefault();

    enviar(boton.dataset.url, new FormData())
      .then(function (resultado) {
        var renglon = document.getElementById("item-" + boton.dataset.item);
        if (renglon) {
          renglon.remove();
        }
        refrescarResumen(resultado.datos);
        avisar(resultado.datos.mensaje, !resultado.ok);

        // Si el carrito se quedó vacío, se recarga para mostrar el aviso
        if (resultado.datos.vacio) {
          window.location.reload();
        }
      })
      .catch(function () {
        avisar("No se pudo quitar el artículo.", true);
      });
  });
})();
