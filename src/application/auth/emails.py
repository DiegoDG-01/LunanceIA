"""Plantillas de los correos de cuenta (texto y HTML). Viven aquí y no en los proveedores:
cambiar de proveedor nunca toca un texto.

Los enlaces apuntan al frontend (`EMAIL_LINK_BASE_URL`), que lee el `token` de la URL y llama
a la API (`POST /auth/email/verify`, `POST /auth/password/reset`).
"""

from dataclasses import dataclass
from datetime import timedelta
from html import escape
from urllib.parse import urlencode

from application.interfaces.email import OutgoingEmail

APP_NAME = "Lunance"

VERIFY_EMAIL_PATH = "verify-email"
RESET_PASSWORD_PATH = "reset-password"
RESEND_VERIFICATION_PATH = "verify-email/resend"
FORGOT_PASSWORD_PATH = "forgot-password"
LOGIN_PATH = "login"


def app_link(base_url: str, path: str, token: str | None = None) -> str:
    """`https://lunance.app` + `verify-email` → `https://lunance.app/verify-email?token=…`."""
    link = f"{base_url.rstrip('/')}/{path}"
    return f"{link}?{urlencode({'token': token})}" if token else link


def describe_ttl(ttl: timedelta) -> str:
    """`24 horas`, `1 hora`, `30 minutos`: para el aviso de caducidad."""
    minutes = max(1, round(ttl.total_seconds() / 60))
    if minutes % (60 * 24) == 0:
        days = minutes // (60 * 24)
        return "1 día" if days == 1 else f"{days} días"
    if minutes % 60 == 0:
        hours = minutes // 60
        return "1 hora" if hours == 1 else f"{hours} horas"
    return "1 minuto" if minutes == 1 else f"{minutes} minutos"


@dataclass(frozen=True, slots=True)
class _Action:
    label: str
    url: str


# Paleta y tipografía del frontend (`src/index.css` y `tailwind.config.ts` de Lunance - FrontEnd).
# Los clientes de correo no leen variables CSS ni Tailwind: los valores van copiados aquí.
_PRIMARY = "#169c67"
_BG = "#FAF9F6"
_SURFACE = "#FFFFFF"
_TEXT = "#2B3A34"
_MUTED = "#8C9A94"
_BORDER = "#E5E7EB"
_FONT_HEADING = "Outfit,'DM Sans',Helvetica,Arial,sans-serif"
_FONT_BODY = "'DM Sans',Helvetica,Arial,sans-serif"

# Modo oscuro del front (Deep Charcoal). Solo lo aplican los clientes que soportan
# `prefers-color-scheme` (Apple Mail, iOS, Outlook.com…); el resto muestra el claro.
_DARK_CSS = (
    "@media (prefers-color-scheme:dark){"
    ".lu-bg{background:#09090b!important}"
    ".lu-card{background:#121215!important;border-color:#27272a!important}"
    ".lu-tx{color:#f4f4f5!important}"
    ".lu-mu{color:#a1a1aa!important}"
    ".lu-box{background:#09090b!important;border-color:#27272a!important}"
    ".lu-sep{border-top-color:#27272a!important}"
    "}"
)


def _render_html(
    *,
    title: str,
    greeting: str,
    paragraphs: list[str],
    action: _Action | None = None,
    notice: str | None = None,
) -> str:
    """HTML con la identidad visual del front y estilos en línea (los clientes de correo
    ignoran las hojas de estilo; la única hoja es la del modo oscuro). Maquetado con tablas,
    que es lo que renderizan todos los clientes. Todo el texto dinámico se escapa."""
    body = "".join(
        f'<p class="lu-tx" style="margin:0 0 16px;font-size:15px;line-height:1.6;'
        f'color:{_TEXT}">{escape(text)}</p>'
        for text in paragraphs
    )
    button = ""
    if action:
        url = escape(action.url, quote=True)
        button = (
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="margin:28px 0 20px"><tr><td>'
            f'<a href="{url}" style="display:block;background:{_PRIMARY};color:#ffffff;'
            f"font-family:{_FONT_HEADING};font-size:14px;font-weight:700;text-align:center;"
            'text-decoration:none;padding:14px 20px;border-radius:14px">'
            f"{escape(action.label)}</a></td></tr></table>"
            '<p class="lu-mu" style="margin:0 0 6px;font-size:12px;line-height:1.5;'
            f'color:{_MUTED}">Si el botón no funciona, copia este enlace en tu navegador:</p>'
            f'<p class="lu-box" style="margin:0;padding:10px 12px;background:{_BG};'
            f"border:1px solid {_BORDER};border-radius:10px;font-size:12px;line-height:1.5;"
            f'word-break:break-all"><a href="{url}" style="color:{_PRIMARY};'
            f'text-decoration:none">{url}</a></p>'
        )
    footer = (
        f'<p class="lu-mu lu-sep" style="margin:24px 0 0;padding-top:20px;'
        f"border-top:1px solid {_BORDER};font-size:13px;line-height:1.6;"
        f'color:{_MUTED}">{escape(notice)}</p>'
        if notice
        else ""
    )
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light dark">'
        '<meta name="supported-color-schemes" content="light dark">'
        f"<title>{escape(title)}</title>"
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
        'family=DM+Sans:wght@400;500;700&amp;family=Outfit:wght@600;700&amp;display=swap">'
        f"<style>{_DARK_CSS}</style></head>"
        f'<body class="lu-bg" style="margin:0;padding:0;background:{_BG};'
        f'font-family:{_FONT_BODY}">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'class="lu-bg" style="background:{_BG}"><tr>'
        '<td align="center" style="padding:32px 16px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:480px">'
        # Marca
        f'<tr><td align="center" class="lu-tx" style="padding:0 0 20px;font-family:'
        f"{_FONT_HEADING};font-size:24px;font-weight:700;letter-spacing:-0.5px;"
        f'color:{_TEXT}"><span style="color:{_PRIMARY}">●</span>&nbsp;{APP_NAME}</td></tr>'
        # Tarjeta
        f'<tr><td class="lu-card" style="background:{_SURFACE};border:1px solid {_BORDER};'
        'border-radius:24px;padding:32px">'
        f'<h1 class="lu-tx" style="margin:0 0 20px;font-family:{_FONT_HEADING};'
        f"font-size:24px;line-height:1.25;font-weight:700;letter-spacing:-0.5px;"
        f'color:{_TEXT}">{escape(title)}</h1>'
        f'<p class="lu-tx" style="margin:0 0 16px;font-size:15px;line-height:1.6;'
        f'color:{_TEXT}">{escape(greeting)}</p>'
        f"{body}{button}{footer}"
        "</td></tr>"
        # Pie
        f'<tr><td align="center" class="lu-mu" style="padding:20px 0 0;font-size:12px;'
        f'color:{_MUTED}">{APP_NAME} IA</td></tr>'
        "</table></td></tr></table></body></html>"
    )


def _render_text(
    greeting: str,
    paragraphs: list[str],
    action: _Action | None = None,
    notice: str | None = None,
) -> str:
    parts = [greeting, *paragraphs]
    if action:
        parts.append(f"{action.label}: {action.url}")
    if notice:
        parts.append(notice)
    parts.append(f"— {APP_NAME}")
    return "\n\n".join(parts)


def _email(
    *,
    to: str,
    subject: str,
    title: str,
    greeting: str,
    paragraphs: list[str],
    tag: str,
    action: _Action | None = None,
    notice: str | None = None,
) -> OutgoingEmail:
    return OutgoingEmail(
        to=[to],
        subject=subject,
        text=_render_text(greeting, paragraphs, action, notice),
        html=_render_html(
            title=title,
            greeting=greeting,
            paragraphs=paragraphs,
            action=action,
            notice=notice,
        ),
        tag=tag,
    )


def email_verification(
    *, to: str, username: str, link: str, ttl: timedelta
) -> OutgoingEmail:
    return _email(
        to=to,
        subject=f"Confirma tu correo en {APP_NAME}",
        title="Confirma tu correo",
        greeting=f"Hola, {username}:",
        paragraphs=[
            (
                f"Pulsa el botón para confirmar tu correo y crear tu cuenta «{username}» "
                f"en {APP_NAME}."
            )
        ],
        action=_Action("Confirmar correo", link),
        notice=f"El enlace caduca en {describe_ttl(ttl)}. Si no te registraste en "
        f"{APP_NAME}, ignora este correo: no se creará ninguna cuenta.",
        tag="verify-email",
    )


_METHOD_LABELS = {"google": "Google", "apple": "Apple"}


def account_already_exists(
    *,
    to: str,
    login_link: str,
    forgot_link: str,
    login_methods: list[str] | None = None,
) -> OutgoingEmail:
    """Alguien intentó registrarse con un correo que ya tiene cuenta. No se revela en la
    respuesta de la API: solo lo sabe quien lee el buzón."""
    methods = login_methods or ["password"]
    if "password" in methods:
        how = (
            "Si fuiste tú, inicia sesión con tu correo y contraseña. Si no la "
            f"recuerdas, puedes restablecerla aquí: {forgot_link}"
        )
    else:
        providers = " o con ".join(_METHOD_LABELS.get(m, m) for m in methods)
        how = (
            f"Si fuiste tú, inicia sesión con {providers}. Si prefieres entrar con tu "
            f"correo, crea una contraseña aquí: {forgot_link}"
        )
    return _email(
        to=to,
        subject=f"Ya tienes una cuenta en {APP_NAME}",
        title="Ya tienes una cuenta",
        greeting="Hola:",
        paragraphs=[
            (
                f"Alguien intentó crear una cuenta en {APP_NAME} con este correo, pero "
                "ya tiene una. No hemos cambiado nada."
            ),
            how,
        ],
        action=_Action("Iniciar sesión", login_link),
        notice="Si no fuiste tú, ignora este correo: tu cuenta sigue igual.",
        tag="signup-existing-account",
    )


def signup_pending_confirmation(*, to: str, resend_link: str) -> OutgoingEmail:
    """Pidió recuperar la contraseña de un registro que aún no confirma el correo."""
    return _email(
        to=to,
        subject=f"Tu registro en {APP_NAME} está pendiente de confirmar",
        title="Confirma tu correo primero",
        greeting="Hola:",
        paragraphs=[
            (
                "Pediste restablecer tu contraseña, pero tu registro todavía está "
                "pendiente de confirmar el correo."
            ),
            (
                "Abre el enlace de confirmación que te enviamos al registrarte. Si no lo "
                "encuentras, pide otro con el botón de abajo."
            ),
        ],
        action=_Action("Enviar otro enlace", resend_link),
        notice=f"Si no te registraste en {APP_NAME}, ignora este correo.",
        tag="signup-pending",
    )


def password_reset(
    *, to: str, username: str, link: str, ttl: timedelta
) -> OutgoingEmail:
    return _email(
        to=to,
        subject=f"Restablece tu contraseña de {APP_NAME}",
        title="Restablece tu contraseña",
        greeting=f"Hola, {username}:",
        paragraphs=[
            (
                "Pulsa el botón para elegir una contraseña nueva. Al hacerlo se cerrará "
                "tu sesión en todos tus dispositivos."
            )
        ],
        action=_Action("Elegir contraseña nueva", link),
        notice=f"El enlace caduca en {describe_ttl(ttl)} y solo funciona una vez. Si no lo "
        "pediste tú, ignora este correo: tu contraseña sigue igual.",
        tag="reset-password",
    )


def password_changed(*, to: str, username: str, forgot_link: str) -> OutgoingEmail:
    """Aviso después de restablecer o cambiar la contraseña."""
    return _email(
        to=to,
        subject=f"Tu contraseña de {APP_NAME} cambió",
        title="Tu contraseña cambió",
        greeting=f"Hola, {username}:",
        paragraphs=[
            (
                "La contraseña de tu cuenta acaba de cambiar y cerramos la sesión en tus "
                "otros dispositivos."
            ),
        ],
        notice="Si no fuiste tú, restablece tu contraseña cuanto antes desde "
        f"{forgot_link}.",
        tag="password-changed",
    )


def provider_linked(
    *, to: str, username: str, provider: str, automatic: bool, forgot_link: str
) -> OutgoingEmail:
    """Una cuenta de Google o Apple quedó vinculada: al entrar con ella (mismo correo) o
    desde ajustes."""
    how = (
        f"Acabas de iniciar sesión con {provider} usando el correo de tu cuenta, así que la "
        "vinculamos automáticamente."
        if automatic
        else f"Vinculaste una cuenta de {provider} desde los ajustes de tu cuenta."
    )
    return _email(
        to=to,
        subject=f"Vinculaste {provider} a tu cuenta de {APP_NAME}",
        title=f"{provider} quedó vinculado",
        greeting=f"Hola, {username}:",
        paragraphs=[
            how,
            f"A partir de ahora también puedes entrar a {APP_NAME} con {provider}.",
        ],
        notice="Si no fuiste tú, cambia tu contraseña cuanto antes desde "
        f"{forgot_link}, cierra las sesiones que no reconozcas y desvincula {provider} "
        "desde los ajustes.",
        tag="provider-linked",
    )


def provider_unlinked(
    *, to: str, username: str, provider: str, forgot_link: str
) -> OutgoingEmail:
    return _email(
        to=to,
        subject=f"Desvinculaste {provider} de tu cuenta de {APP_NAME}",
        title=f"{provider} ya no está vinculado",
        greeting=f"Hola, {username}:",
        paragraphs=[
            f"Tu cuenta de {APP_NAME} ya no se puede abrir con {provider}.",
        ],
        notice="Si no fuiste tú, cambia tu contraseña cuanto antes desde "
        f"{forgot_link} y cierra las sesiones que no reconozcas.",
        tag="provider-unlinked",
    )
