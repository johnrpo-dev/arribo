/* "Descargar PDF y abrir WhatsApp": baja el PDF de la cuenta y abre el chat. WhatsApp no deja
   adjuntar desde un enlace: la persona arrastra el PDF al chat. Sin este archivo, el enlace abre el
   chat como antes. */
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
    if (!respuesta.ok || !tipo.startsWith("application/pdf")) throw new Error("sin PDF");
    const direccion = URL.createObjectURL(await respuesta.blob());
    const enlace = document.createElement("a");
    enlace.href = direccion;
    enlace.download = zona.dataset.nombre;
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(direccion), 60000);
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
      chat.document.body.textContent = "Creando el PDF… ya se abre WhatsApp.";
    }
    try {
      await bajar();
      if (chat) {
        chat.location.href = boton.href;
        decir(`Se descargó «${zona.dataset.nombre}». Arrástrelo al chat y envíe.`, false);
      } else {
        decir("Se descargó el PDF, pero el navegador no dejó abrir WhatsApp. Permita las ventanas emergentes de Arribo e intente de nuevo.", true);
      }
    } catch {
      if (chat) chat.close();
      decir("No se pudo crear el PDF. Use «Imprimir o guardar en PDF», arriba, y luego intente de nuevo.", true);
    } finally {
      ocupado = false;
      zona.removeAttribute("aria-busy");
    }
  });
})();
