/* Abre las fotos de evidencia en una ventana dentro del panel. Los enlaces siguen siendo enlaces:
   sin este archivo, o con Ctrl + clic, la foto se abre como antes. */
(() => {
  "use strict";
  if (!window.HTMLDialogElement) return;

  const ventana = document.createElement("dialog");
  ventana.className = "visor";
  ventana.setAttribute("aria-label", "Foto del servicio");
  ventana.innerHTML = `
    <div class="visor-barra">
      <p class="visor-titulo" aria-live="polite"></p>
      <button type="button" class="boton boton--secundario" data-visor="cerrar">Cerrar</button>
    </div>
    <div class="visor-marco" tabindex="-1">
      <button type="button" class="visor-foto" data-visor="ampliar"><img alt=""></button>
      <p class="visor-error" role="alert" hidden>No se pudo abrir la foto. Revise la conexión e intente de nuevo.</p>
    </div>
    <div class="visor-barra visor-pie">
      <button type="button" class="boton" data-visor="anterior">Anterior</button>
      <button type="button" class="boton" data-visor="ampliar">Ampliar</button>
      <button type="button" class="boton" data-visor="siguiente">Siguiente</button>
    </div>`;
  const buscar = (selector) => ventana.querySelector(selector);
  const imagen = buscar("img");
  const marco = buscar(".visor-marco");
  const textoAmpliar = buscar(".visor-pie [data-visor=ampliar]");
  let enlaces = [];
  let actual = 0;

  function ampliar(si, punto) {
    ventana.classList.toggle("visor--ampliado", si);
    textoAmpliar.textContent = si ? "Ver completa" : "Ampliar";
    buscar(".visor-foto").setAttribute("aria-label", si ? "Ver la foto completa" : "Ampliar la foto");
    if (!si) return;
    // Queda a la vista el punto que se tocó (o el centro).
    marco.scrollLeft = imagen.offsetWidth * punto.x - marco.clientWidth / 2;
    marco.scrollTop = imagen.offsetHeight * punto.y - marco.clientHeight / 2;
  }

  // En qué parte de la foto se tocó, de 0 a 1. La foto va centrada, con franjas a los lados.
  function puntoTocado(evento) {
    if (evento.target !== imagen || !imagen.naturalWidth) return { x: 0.5, y: 0.5 };
    const caja = imagen.getBoundingClientRect();
    const escala = Math.min(
      caja.width / imagen.naturalWidth,
      caja.height / imagen.naturalHeight,
    );
    const parte = (toque, centro, largo) =>
      Math.min(1, Math.max(0, 0.5 + (toque - centro) / (largo * escala)));
    return {
      x: parte(evento.clientX, caja.left + caja.width / 2, imagen.naturalWidth),
      y: parte(evento.clientY, caja.top + caja.height / 2, imagen.naturalHeight),
    };
  }

  function mostrar(posicion) {
    actual = posicion;
    const enlace = enlaces[actual];
    const ficha = enlace.closest(".foto");
    ampliar(false);
    buscar(".visor-error").hidden = true;
    buscar(".visor-foto").hidden = false;
    imagen.src = enlace.href;
    imagen.alt = enlace.querySelector("img").alt;
    const datos = [".etiqueta", "time"].map((s) => ficha.querySelector(s)?.textContent.trim());
    buscar(".visor-titulo").textContent = [
      ...datos.filter(Boolean),
      `${actual + 1} de ${enlaces.length}`,
    ].join(" · ");
    buscar("[data-visor=anterior]").disabled = actual === 0;
    buscar("[data-visor=siguiente]").disabled = actual === enlaces.length - 1;
  }

  const pasar = (cuanto) => {
    if (enlaces[actual + cuanto]) mostrar(actual + cuanto);
  };

  imagen.addEventListener("error", () => {
    if (!ventana.open) return;
    buscar(".visor-foto").hidden = true;
    buscar(".visor-error").hidden = false;
  });

  // Ampliada, la foto se mueve sosteniendo el botón del mouse. Con el dedo ya la mueve el navegador.
  const MOVIMIENTO_MINIMO = 4; // píxeles: menos que eso es un clic
  let agarre = null;
  let arrastro = false;

  marco.addEventListener("pointerdown", (evento) => {
    arrastro = false;
    if (evento.pointerType !== "mouse" || evento.button) return;
    if (!ventana.classList.contains("visor--ampliado") || !evento.target.closest(".visor-foto")) return;
    agarre = {
      x: evento.clientX,
      y: evento.clientY,
      izquierda: marco.scrollLeft,
      arriba: marco.scrollTop,
    };
  });
  marco.addEventListener("pointermove", (evento) => {
    if (!agarre) return;
    const x = evento.clientX - agarre.x;
    const y = evento.clientY - agarre.y;
    if (!arrastro) {
      if (Math.hypot(x, y) < MOVIMIENTO_MINIMO) return;
      arrastro = true;
      marco.setPointerCapture(evento.pointerId); // sigue aunque el mouse salga de la ventana
      marco.classList.add("visor-marco--agarrado");
    }
    marco.scrollLeft = agarre.izquierda - x;
    marco.scrollTop = agarre.arriba - y;
  });
  function soltar() {
    agarre = null;
    marco.classList.remove("visor-marco--agarrado");
    // El clic que llega al soltar no debe achicar la foto ni cerrar la ventana.
    setTimeout(() => (arrastro = false));
  }
  marco.addEventListener("pointerup", soltar);
  marco.addEventListener("pointercancel", soltar);
  marco.addEventListener("dragstart", (evento) => evento.preventDefault());

  ventana.addEventListener("click", (evento) => {
    if (arrastro) return;
    if (evento.target === ventana) return ventana.close(); // el fondo, fuera de la ventana
    const accion = evento.target.closest("[data-visor]")?.dataset.visor;
    if (accion === "cerrar") ventana.close();
    if (accion === "anterior") pasar(-1);
    if (accion === "siguiente") pasar(1);
    if (accion === "ampliar") {
      ampliar(!ventana.classList.contains("visor--ampliado"), puntoTocado(evento));
    }
  });

  ventana.addEventListener("keydown", (evento) => {
    if (ventana.classList.contains("visor--ampliado")) return; // las flechas mueven la foto
    if (evento.key === "ArrowLeft") pasar(-1);
    if (evento.key === "ArrowRight") pasar(1);
  });

  ventana.addEventListener("close", () => {
    imagen.removeAttribute("src");
    enlaces[actual]?.focus();
  });

  document.addEventListener("click", (evento) => {
    const enlace = evento.target.closest?.(".foto a");
    if (!enlace || evento.button || evento.ctrlKey || evento.metaKey || evento.shiftKey) return;
    evento.preventDefault();
    if (!ventana.isConnected) document.body.append(ventana);
    enlaces = [...enlace.closest(".galeria").querySelectorAll(".foto a")];
    mostrar(enlaces.indexOf(enlace));
    ventana.showModal();
  });
})();
