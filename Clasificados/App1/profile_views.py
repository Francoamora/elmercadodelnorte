# App1/profile_views.py
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

try:
    # Si tu Perfil vive en otra app, respetamos eso
    from Reputacion.models import Perfil
except Exception:
    from .models import Perfil

from .services.subscriptions import user_has_active_premium

# Usamos tu PerfilForm ya existente si preferís; sino podés usar el de forms_perfil.
# Acá reaprovecho el que ya tenías en App1/forms.py para no duplicar lógica/estilos.
from .forms import PerfilForm  # <- reutilizamos el tuyo


@login_required
def perfil_edit(request):
    """
    Permite al usuario editar su propio perfil. Aplica gating soft:
    - Si NO es Premium: puede guardar datos, pero no puede marcar WhatsApp activo
      (si tenés ese boolean), y en el front se mostrará aviso.
    """
    perfil, _ = Perfil.objects.get_or_create(user=request.user)
    is_premium = user_has_active_premium(request.user.id)

    if request.method == "POST":
        # Pasamos request.user para validaciones opcionales (si querés)
        form = PerfilForm(request.POST, request.FILES, instance=perfil)
        if form.is_valid():
            obj = form.save(commit=False)

            # Gating defensivo: si tu modelo tiene 'whatsapp' (boolean de “tiene WhatsApp”)
            if hasattr(obj, "whatsapp") and obj.whatsapp and not is_premium:
                # Forzamos a False si intenta activarlo sin Premium
                obj.whatsapp = False
                messages.warning(
                    request,
                    "La opción de WhatsApp visible requiere una suscripción Premium vigente. "
                    "Guardamos el resto de los cambios."
                )

            obj.save()
            messages.success(request, "Perfil actualizado correctamente.")
            return redirect(f"/u/{request.user.username}/")
        else:
            messages.error(request, "Revisá los errores del formulario.")
    else:
        form = PerfilForm(instance=perfil)

    return render(request, "cuenta/perfil_form.html", {
        "form": form,
        "perfil": perfil,
        "is_premium": is_premium,  # para mostrar aviso en el template
        "now": timezone.now(),
    })
