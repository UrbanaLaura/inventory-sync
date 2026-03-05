"""
Módulo de notificaciones por email.
Envía alertas cuando se detectan discrepancias activas.
"""

import smtplib
import ssl
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

from config import settings


SOURCE_LABELS = {
    "shopify": "Shopify",
    "holded":  "Holded",
    "gsheets": "Hoja de cálculo",
}


def send_discrepancy_alert(discrepancies: list, sync_run_id: int) -> bool:
    """
    Envía un email con el resumen de discrepancias detectadas.
    Devuelve True si el envío fue exitoso, False en caso contrario.
    """
    if not settings.email_configured:
        return False
    if not discrepancies:
        return False

    subject = (
        f"[Inventario] {len(discrepancies)} discrepancia(s) detectada(s) "
        f"— {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )

    html = _build_html(discrepancies, sync_run_id)
    text = _build_text(discrepancies)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = settings.smtp_user
    msg["To"]      = ", ".join(settings.alert_recipients_list)
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
            server.starttls(context=context)
            server.login(settings.smtp_user, settings.smtp_password)
            server.sendmail(
                settings.smtp_user,
                settings.alert_recipients_list,
                msg.as_string(),
            )
        return True
    except Exception:
        return False


def _build_text(discrepancies: list) -> str:
    lines = [
        "ALERTA DE INVENTARIO",
        "=" * 50,
        f"Se han detectado {len(discrepancies)} discrepancia(s).",
        "",
    ]
    for disc in discrepancies[:20]:  # máx 20 en email de texto
        delta_str = "AUSENTE" if disc.delta >= 9999 else f"{disc.delta:.0f} uds"
        lines.append(
            f"  SKU: {disc.product.sku} | "
            f"{SOURCE_LABELS.get(disc.source_a.value, disc.source_a.value)}: {disc.qty_a:.0f} | "
            f"{SOURCE_LABELS.get(disc.source_b.value, disc.source_b.value)}: {disc.qty_b:.0f} | "
            f"Delta: {delta_str}"
        )
    lines += ["", "Accede al dashboard para ver el detalle completo."]
    return "\n".join(lines)


def _build_html(discrepancies: list, sync_run_id: int) -> str:
    rows = []
    for disc in discrepancies[:30]:
        delta_str = "AUSENTE" if disc.delta >= 9999 else f"{disc.delta:.0f}"
        severity  = "danger" if disc.delta >= 9999 or disc.delta > 10 else "warning"
        rows.append(f"""
        <tr class="table-{severity}">
          <td><strong>{disc.product.sku}</strong></td>
          <td>{disc.product.name or '—'}</td>
          <td>{SOURCE_LABELS.get(disc.source_a.value, disc.source_a.value)}: {disc.qty_a:.0f}</td>
          <td>{SOURCE_LABELS.get(disc.source_b.value, disc.source_b.value)}: {disc.qty_b:.0f}</td>
          <td>{delta_str}</td>
          <td style="font-size:0.85em">{disc.recommendation or '—'}</td>
        </tr>""")

    rows_html = "".join(rows)
    extra_note = (
        f"<p><em>Mostrando los primeros 30 de {len(discrepancies)}.</em></p>"
        if len(discrepancies) > 30 else ""
    )

    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8">
<style>
  body {{ font-family: Arial, sans-serif; font-size: 14px; color: #333; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
  th {{ background: #f0f0f0; }}
  .table-danger  {{ background: #f8d7da; }}
  .table-warning {{ background: #fff3cd; }}
  h2 {{ color: #c0392b; }}
</style>
</head>
<body>
<h2>Alerta de discrepancias en inventario</h2>
<p>Se detectaron <strong>{len(discrepancies)}</strong> discrepancia(s) el {datetime.now().strftime('%d/%m/%Y a las %H:%M')}.</p>
{extra_note}
<table>
  <thead>
    <tr>
      <th>SKU</th><th>Producto</th><th>Fuente A</th><th>Fuente B</th>
      <th>Delta</th><th>Recomendación</th>
    </tr>
  </thead>
  <tbody>{rows_html}</tbody>
</table>
<br>
<p>Accede al dashboard para ver el historial completo y el detalle de cada producto.</p>
</body>
</html>"""
