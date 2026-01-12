import requests
from django.core.management.base import BaseCommand
from django.utils import timezone
from App1.models import Cotizacion

API_URL = "https://api.bluelytics.com.ar/v2/latest"  # pública y simple

class Command(BaseCommand):
    help = "Actualiza la cotización USD→ARS (oficial y blue)."

    def handle(self, *args, **options):
        try:
            r = requests.get(API_URL, timeout=10)
            r.raise_for_status()
            data = r.json()

            # Oficial
            ofi = data.get("oficial", {})
            ofi_avg = ofi.get("value_avg") or ofi.get("value_sell") or ofi.get("value_buy")
            if ofi_avg:
                Cotizacion.objects.create(fuente="oficial", valor=ofi_avg, actualizado=timezone.now())
                self.stdout.write(self.style.SUCCESS(f"Actualizada oficial: {ofi_avg}"))

            # Blue
            blue = data.get("blue", {})
            blue_avg = blue.get("value_avg") or blue.get("value_sell") or blue.get("value_buy")
            if blue_avg:
                Cotizacion.objects.create(fuente="blue", valor=blue_avg, actualizado=timezone.now())
                self.stdout.write(self.style.SUCCESS(f"Actualizada blue: {blue_avg}"))

        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Fallo al actualizar cotización: {e}"))
