/* Ayudas compartidas por todas las pantallas. */

// Los nombres los escribe la gente: van a la página como texto, nunca como código.
function escapar(valor) {
    const signos = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return String(valor ?? '').replace(/[&<>"']/g, (signo) => signos[signo]);
}

// Fila que avisa, dentro de la propia tabla, que los datos no llegaron.
function aviso(idCuerpo, columnas) {
    document.getElementById(idCuerpo).innerHTML =
        `<tr><td colspan="${columnas}" class="text-center py-5 text-danger">No se pudieron cargar los datos. Revisa que XoraMarket siga abierto y recarga la página.</td></tr>`;
}
