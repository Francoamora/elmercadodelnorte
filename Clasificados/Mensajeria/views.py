# Mensajeria/views.py
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Max
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.timezone import localtime

from .models import Conversacion, Mensaje
from .forms import MensajeForm
from App1.models import Anuncio

# WebSockets (broadcast opcional)
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

User = get_user_model()


# ---------- Utilidades de presentación ----------

def _build_conv_list(user_id: int):
    """
    Devuelve la lista de conversaciones del usuario con:
      - 'conv' (obj)
      - 'unread' (int)
      - 'last' (Mensaje)
      - 'other' (User)
    Ordenada por última actividad real (último mensaje o actualizado).
    """
    convs = (
        Conversacion.objects
        .filter(Q(vendedor_id=user_id) | Q(comprador_id=user_id))
        .annotate(ult_actualizado=Max("mensajes__creado"))
        .order_by("-ult_actualizado", "-actualizado", "-id")
        .select_related("anuncio", "vendedor", "comprador")
    )

    out = []
    for c in convs:
        last = (
            Mensaje.objects
            .filter(conversacion=c)
            .select_related("autor")
            .order_by("-creado", "-id")
            .first()
        )

        if user_id == c.vendedor_id:
            unread = (
                Mensaje.objects
                .filter(conversacion=c, leido_por_vendedor=False)
                .exclude(autor_id=user_id)
                .count()
            )
            other = c.comprador
        else:
            unread = (
                Mensaje.objects
                .filter(conversacion=c, leido_por_comprador=False)
                .exclude(autor_id=user_id)
                .count()
            )
            other = c.vendedor

        out.append({"conv": c, "unread": unread, "last": last, "other": other})
    return out


def _cluster_messages(messages, current_user_id: int):
    """
    Marca flags para pintar clusters de mensajes del mismo autor y día:
      - is_mine
      - is_first_in_cluster
      - is_last_in_cluster
      - is_cont (True si NO es primera del cluster)
    """
    for m in messages:
        m.is_mine = (m.autor_id == current_user_id)
        m.is_first_in_cluster = False
        m.is_last_in_cluster = False
        m.is_cont = False

    if not messages:
        return messages

    grp_start = 0
    for i in range(1, len(messages) + 1):
        end = (i == len(messages))
        if not end:
            same_author = messages[i].autor_id == messages[i - 1].autor_id
            same_day = messages[i].creado.date() == messages[i - 1].creado.date()
        if end or not (same_author and same_day):
            for j in range(grp_start, i):
                messages[j].is_first_in_cluster = (j == grp_start)
                messages[j].is_last_in_cluster = (j == i - 1)
                messages[j].is_cont = not messages[j].is_first_in_cluster
            grp_start = i
    return messages


def _other_user(conv: Conversacion, me: User) -> User:  # type: ignore
    return conv.comprador if conv.vendedor_id == me.id else conv.vendedor


def _is_ajax(request) -> bool:
    """
    True si el cliente espera JSON (fetch/xhr). No obliga a usarlo: el POST
    clásico sigue funcionando, devolviendo PRG (redirect).
    """
    hx = request.headers.get("HX-Request")  # por si usás htmx
    return (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "application/json" in (request.headers.get("Accept") or "")
        or (hx == "true")
        or request.GET.get("ajax") == "1"
        or request.POST.get("ajax") == "1"
    )


def _payload_from_msg(msg: Mensaje) -> dict:
    """
    Normaliza el payload para front y WS.
    """
    return {
        "id": msg.id,
        "autor_id": msg.autor_id,
        "autor_username": msg.autor.username,
        "cuerpo": msg.cuerpo or "",
        "creado_humano": localtime(msg.creado).strftime("%d/%m/%Y %H:%M"),
        "creado_ts": int(localtime(msg.creado).timestamp()),
        "adjunto_url": (msg.adjunto.url if msg.adjunto else ""),
        "attachment_name": (msg.attachment_name if msg.adjunto else ""),
        "is_image": (msg.is_image if msg.adjunto else False),
    }


# --- helper: broadcast de lectura (timestamp) ---
def _broadcast_read_ts(conv_id: int, reader_id: int, read_ts: int):
    """
    Empuja un 'read' por WS con el UNIX timestamp del último mensaje del otro lado
    que quedó marcado como leído.
    """
    try:
        if not read_ts:
            return
        channel_layer = get_channel_layer()
        if channel_layer is None:
            return
        async_to_sync(channel_layer.group_send)(
            f"conv_{conv_id}",
            {"type": "read", "user_id": reader_id, "read_ts": int(read_ts)},
        )
    except Exception:
        # Nunca romper el flujo HTTP por fallas de WS
        pass


def _broadcast_chat_message(conv_id: int, payload: dict):
    """
    Emite el mensaje por WS (si hay Channels configurado).
    """
    try:
        layer = get_channel_layer()
        if not layer:
            return
        async_to_sync(layer.group_send)(
            f"conv_{conv_id}",
            {"type": "chat_message", "payload": payload},
        )
    except Exception:
        pass


# ---------- Vistas ----------

@login_required
def inbox(request):
    """
    /mensajes/  -> layout de 3 columnas (lista + hilo + ficha).
    Soporta GET ?c=<id> para seleccionar conversación y también POST para
    enviar mensajes (PRG o JSON si es XHR).
    """
    me = request.user
    uid = me.id

    # --- Conversación seleccionada (GET o POST) ---
    selected_id = request.GET.get("c") or request.POST.get("c")
    conv = None
    if selected_id:
        try:
            conv = Conversacion.objects.get(
                Q(id=int(selected_id)) & (Q(vendedor_id=uid) | Q(comprador_id=uid))
            )
        except (Conversacion.DoesNotExist, ValueError):
            conv = None

    # --- POST: crear mensaje con adjunto ---
    if request.method == "POST":
        is_ajax = _is_ajax(request)

        if not conv:
            if is_ajax:
                return JsonResponse({"ok": False, "error": "Conversación inválida."}, status=400)
            return redirect("mensajeria:inbox")

        form = MensajeForm(request.POST, request.FILES)
        if form.is_valid():
            cuerpo = (form.cleaned_data.get("cuerpo") or "").strip()
            adj = form.cleaned_data.get("adjunto")
            if not cuerpo and not adj:
                # Nunca debería ocurrir por clean(), pero por las dudas.
                if is_ajax:
                    return JsonResponse({"ok": False, "error": "Mensaje vacío."}, status=400)
                return redirect(f"{reverse('mensajeria:inbox')}?c={conv.id}")

            msg = form.save(commit=False)
            msg.conversacion = conv
            msg.autor = me
            msg.save()

            # refrescamos actualizado del hilo (auto_now funciona al save)
            conv.save(update_fields=["actualizado"])

            payload = _payload_from_msg(msg)

            # Broadcast opcional (si Channels está configurado)
            _broadcast_chat_message(conv.id, payload)

            if is_ajax:
                return JsonResponse({"ok": True, "payload": payload})

            # PRG clásico si no es XHR
            return redirect(f"{reverse('mensajeria:inbox')}?c={conv.id}")

        # Form inválido
        if _is_ajax(request):
            # devolvemos el primer error legible
            err_list = []
            for f, errs in form.errors.items():
                for e in errs:
                    err_list.append(str(e))
            return JsonResponse(
                {"ok": False, "error": (err_list[0] if err_list else "Error de validación.")},
                status=400,
            )

        return redirect(f"{reverse('mensajeria:inbox')}?c={conv.id}")

    # --- Columna izquierda: conversaciones ---
    conv_list = _build_conv_list(uid)
    if conv is None and conv_list:
        conv = conv_list[0]["conv"]

    mensajes = []
    other = None

    # --- Centro: mensajes del hilo seleccionado + lectura ---
    if conv:
        other = _other_user(conv, me)

        # Marcar como leídos los del otro lado
        read_count = 0
        if uid == conv.vendedor_id:
            qs = Mensaje.objects.filter(conversacion=conv, leido_por_vendedor=False) \
                .exclude(autor_id=uid)
            read_count = qs.update(leido_por_vendedor=True)
        else:
            qs = Mensaje.objects.filter(conversacion=conv, leido_por_comprador=False) \
                .exclude(autor_id=uid)
            read_count = qs.update(leido_por_comprador=True)

        # Emitir WS "read" con el timestamp del último mensaje del otro lado
        if read_count:
            last_other = (
                Mensaje.objects
                .filter(conversacion=conv)
                .exclude(autor_id=uid)
                .order_by("-creado", "-id")
                .first()
            )
            if last_other:
                _broadcast_read_ts(conv.id, uid, int(localtime(last_other.creado).timestamp()))

        mensajes_qs = (
            Mensaje.objects
            .filter(conversacion=conv)
            .select_related("autor")
            .order_by("creado", "id")
        )
        mensajes = list(mensajes_qs)
        _cluster_messages(mensajes, uid)

    emoji_choices = [
        "😀", "😄", "😍", "🤝", "🙌", "👍", "👎", "🤔", "😅", "🥳", "🤩", "😮", "😢", "😡",
        "🙏", "✌️", "👏", "💡", "💬", "🛒", "📦", "🚚", "💵", "🔁"
    ]

    ctx = {
        "conversaciones": conv_list,
        "conv": conv,
        "mensajes": mensajes,
        "other": other,
        "emoji_choices": emoji_choices,
    }
    return render(request, "mensajeria/inbox.html", ctx)


@login_required
def thread(request, conv_id: int):
    """
    Vista de hilo dedicado /mensajeria/hilo/<id> (opcional).
    Idéntica al centro del inbox, pero a pantalla completa.
    """
    me = request.user
    conv = get_object_or_404(
        Conversacion,
        Q(id=conv_id) & (Q(vendedor_id=me.id) | Q(comprador_id=me.id))
    )

    # Marcar como leídos + avisar por WS
    if me.id == conv.vendedor_id:
        qs = Mensaje.objects.filter(
            conversacion=conv, leido_por_vendedor=False
        ).exclude(autor_id=me.id)
        read_count = qs.update(leido_por_vendedor=True)
        other = conv.comprador
    else:
        qs = Mensaje.objects.filter(
            conversacion=conv, leido_por_comprador=False
        ).exclude(autor_id=me.id)
        read_count = qs.update(leido_por_comprador=True)
        other = conv.vendedor

    if read_count:
        last_other = (
            Mensaje.objects
            .filter(conversacion=conv)
            .exclude(autor_id=me.id)
            .order_by("-creado", "-id")
            .first()
        )
        if last_other:
            _broadcast_read_ts(conv.id, me.id, int(localtime(last_other.creado).timestamp()))

    if request.method == "POST":
        is_ajax = _is_ajax(request)
        form = MensajeForm(request.POST, request.FILES)
        if form.is_valid():
            cuerpo = (form.cleaned_data.get("cuerpo") or "").strip()
            adj = form.cleaned_data.get("adjunto")
            if not cuerpo and not adj:
                if is_ajax:
                    return JsonResponse({"ok": False, "error": "Mensaje vacío."}, status=400)
                return redirect("mensajeria:thread", conv_id=conv.id)

            msg = form.save(commit=False)
            msg.conversacion = conv
            msg.autor = me
            msg.save()
            conv.save(update_fields=["actualizado"])

            payload = _payload_from_msg(msg)
            _broadcast_chat_message(conv.id, payload)

            if is_ajax:
                return JsonResponse({"ok": True, "payload": payload})

            return redirect("mensajeria:thread", conv_id=conv.id)

        if _is_ajax(request):
            err_list = []
            for f, errs in form.errors.items():
                for e in errs:
                    err_list.append(str(e))
            return JsonResponse(
                {"ok": False, "error": (err_list[0] if err_list else "Error de validación.")},
                status=400,
            )

    mensajes_qs = (
        Mensaje.objects
        .filter(conversacion=conv)
        .select_related("autor")
        .order_by("creado", "id")
    )
    mensajes = list(mensajes_qs)
    _cluster_messages(mensajes, me.id)

    emoji_choices = [
        "😀", "😄", "😍", "🤝", "🙌", "👍", "👎", "🤔", "😅", "🥳", "🤩", "😮", "😢", "😡",
        "🙏", "✌️", "👏", "💡", "💬", "🛒", "📦", "🚚", "💵", "🔁"
    ]

    ctx = {
        "conv": conv,
        "mensajes": mensajes,
        "emoji_choices": emoji_choices,
        "other": other,
    }
    return render(request, "mensajeria/thread.html", ctx)


@login_required
def start_from_ad(request, anuncio_id: int):
    """
    Crea (o reutiliza) una conversación desde un anuncio y redirige al hilo en el inbox.
    Tolera distintos nombres de campo para el dueño del anuncio.
    """
    anuncio = get_object_or_404(Anuncio, id=anuncio_id)

    # Detectar dueño del anuncio de forma tolerante
    owner = None
    for attr in ("vendedor", "usuario", "user", "owner", "dueno", "dueño"):
        if hasattr(anuncio, attr):
            owner = getattr(anuncio, attr)
            break
    if owner is None or not isinstance(owner, User):
        raise Http404("El anuncio no tiene un vendedor asignado.")

    if request.user.id == owner.id:
        # No te hables a vos mismo 😅
        return redirect("mensajeria:inbox")

    conv, _ = Conversacion.objects.get_or_create(
        anuncio=anuncio,
        vendedor=owner,
        comprador=request.user,
        defaults={}
    )
    return redirect(f"{reverse('mensajeria:inbox')}?c={conv.id}")
