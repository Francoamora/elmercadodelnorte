# Mensajeria/consumers.py
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async

from django.contrib.auth.models import AnonymousUser

from .models import Conversacion

GROUP_PREFIX = "conv"


@database_sync_to_async
def _user_can_join(conv_id: int, user) -> bool:
    """
    Sólo participantes autenticados de la conversación pueden abrir el WS.
    """
    try:
        conv = Conversacion.objects.select_related("vendedor", "comprador").get(id=conv_id)
        return bool(getattr(user, "is_authenticated", False)) and conv.participante(user)
    except Conversacion.DoesNotExist:
        return False


class MensajesConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        # conv_id puede venir como str
        self.conv_id = int(self.scope["url_route"]["kwargs"]["conv_id"])
        self.group_name = f"{GROUP_PREFIX}_{self.conv_id}"

        # Gate de seguridad: sólo participantes pueden conectar
        user = self.scope.get("user") or AnonymousUser()
        if not await _user_can_join(self.conv_id, user):
            await self.close(code=4401)  # 4401 = unauthorized
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        try:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
        except Exception:
            pass

    async def receive(self, text_data=None, bytes_data=None):
        # Parse seguro
        try:
            data = json.loads(text_data or "{}")
        except Exception:
            data = {}

        msg_type = data.get("type")

        # --- keep-alive app-level: front envía {type:"ping"} y respondemos con "pong"
        if msg_type == "ping":
            await self.send(text_data=json.dumps({"type": "pong"}))
            return

        # “typing”: se rebota al grupo con el user_id/username
        if msg_type == "typing":
            user = self.scope.get("user") or AnonymousUser()
            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "typing",
                    "user_id": getattr(user, "id", None),
                    "username": getattr(user, "username", "Usuario"),
                },
            )
            return

        # “read”: timestamp de lectura -> rebotar al grupo
        if msg_type == "read":
            user = self.scope.get("user") or AnonymousUser()
            read_ts = data.get("read_ts")
            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "read",
                    "user_id": getattr(user, "id", None),
                    "read_ts": read_ts,
                },
            )
            return

        # (Opcional) “read_receipt”: lista de IDs marcados como leídos
        if msg_type == "read_receipt":
            user = self.scope.get("user") or AnonymousUser()
            ids = data.get("message_ids", [])
            await self.channel_layer.group_send(
                self.group_name,
                {
                    "type": "read_receipt",
                    "reader_id": getattr(user, "id", None),
                    "message_ids": ids if isinstance(ids, list) else [],
                },
            )
            return

        # (Opcional) forward de mensaje
        if msg_type == "chat_message":
            await self.channel_layer.group_send(
                self.group_name,
                {"type": "chat_message", "payload": data.get("payload", {})},
            )
            return

    # —— eventos de capa de canales —— #
    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            "type": "chat_message",
            "payload": event.get("payload", {}),
        }))

    async def typing(self, event):
        await self.send(text_data=json.dumps({
            "type": "typing",
            "user_id": event.get("user_id"),
            "username": event.get("username"),
        }))

    async def read(self, event):
        await self.send(text_data=json.dumps({
            "type": "read",
            "user_id": event.get("user_id"),
            "read_ts": event.get("read_ts"),
        }))

    async def read_receipt(self, event):
        await self.send(text_data=json.dumps({
            "type": "read_receipt",
            "reader_id": event.get("reader_id"),
            "message_ids": event.get("message_ids", []),
        }))


# Helper para emitir desde el backend (p.ej., en views)
def ws_emit_message(conv_id: int, payload: dict):
    layer = get_channel_layer()
    if not layer:
        return
    async_to_sync(layer.group_send)(
        f"{GROUP_PREFIX}_{conv_id}",
        {"type": "chat_message", "payload": payload},
    )
