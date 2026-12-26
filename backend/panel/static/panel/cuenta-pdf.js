/* Enviar la cuenta por WhatsApp. WhatsApp no deja adjuntar desde un enlace, así que:
   - En el computador de la oficina, Arribo guarda el PDF en su carpeta y lo deja copiado; la persona
     lo pega en el chat con Ctrl + V.
   - En un servidor, el PDF se descarga y la persona lo arrastra al chat.
   Sin este archivo, el enlace abre el chat como antes. */
(() => {
  "use strict";
  const zona = document.querySelector("[data-pdf]");
  if (!zona) return;
  const aviso = zona.querySelector("[data-pdf-aviso]");
  let ocupado = false;

  const decir = (texto, esError) => {
    aviso.textContent = texto;
    aviso.className = `aviso aviso--${esError ? "error" : "exito"}`;
    aviso.hidden = false;
  };

  const bajar = async () => {
    const respuesta = await fetch(zona.dataset.pdf, { credentials: "same-origin" });
    const tipo = respuesta.headers.get("Content-Type") || "";
    if (!respuesta.ok || !tipo.startsWith("application/pdf")) throw new Error();
    const direccion = URL.createObjectURL(await respuesta.blob());
    const enlace = document.createElement("a");
    enlace.href = direccion;
    enlace.download = zona.dataset.nombre;
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(direccion), 60000);
  };

  // Devuelve lo que la persona tiene que hacer en el chat.
  const preparar = async () => {
    if (!zona.dataset.guardar) {
      await bajar();
      return `Se descargó «${zona.dataset.nombre}». Arrástrelo al chat y envíe.`;
    }
    const ficha = JSON.parse(document.body.getAttribute("hx-headers"));
    const respuesta = await fetch(zona.dataset.guardar, {
      method: "POST", headers: ficha, credentials: "same-origin",
    });
    const tipo = respuesta.headers.get("Content-Type") || "";
    if (respuesta.status === 503) throw new Error(await respuesta.text());
    if (!respuesta.ok || !tipo.startsWith("application/json")) throw new Error();
    const { nombre, carpeta, copiado } = await respuesta.json();
    return copiado
      ? `PDF copiado. En el chat pulse Ctrl + V y luego Enviar. Quedó guardado como «${nombre}» en ${carpeta}.`
      : `No se pudo copiar el PDF. Arrástrelo al chat desde ${carpeta}: «${nombre}».`;
  };

  zona.addEventListener("click", async (evento) => {
    const boton = evento.target.closest("a[data-chat]");
    if (!boton || evento.button !== 0 || evento.ctrlKey || evento.metaKey || evento.shiftKey) return;
    evento.preventDefault();
    if (ocupado) return;
    ocupado = true;
    zona.setAttribute("aria-busy", "true");
    // La pestaña se abre con el toque; si se abriera después de bajar, el navegador la bloquearía.
    const chat = window.open("about:blank", "_blank");
    if (chat) {
      chat.opener = null;
      chat.document.title = "Creando el PDF…";
      chat.document.body.textContent = zona.dataset.guardar
        ? "Creando el PDF… ya se abre WhatsApp. En el chat pulse Ctrl + V y luego Enviar."
        : "Creando el PDF… ya se abre WhatsApp.";
    }
    try {
      const siguiente = await preparar();
      if (chat) {
        chat.location.href = boton.href;
        decir(siguiente, false);
      } else {
        decir("El PDF quedó listo, pero el navegador no dejó abrir WhatsApp. Permita las ventanas emergentes de Arribo e intente de nuevo.", true);
      }
    } catch (error) {
      if (chat) chat.close();
      decir(error.message || "No se pudo crear el PDF. Use «Imprimir o guardar en PDF», arriba, y luego intente de nuevo.", true);
    } finally {
      ocupado = false;
      zona.removeAttribute("aria-busy");
    }
  });
})();
