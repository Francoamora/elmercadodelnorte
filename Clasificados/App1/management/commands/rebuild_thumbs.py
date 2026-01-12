from typing import Iterable, List, Tuple
from django.core.management.base import BaseCommand
from django.core.files.storage import default_storage
from App1.models import Anuncio, ImagenAnuncio
from App1.utils.image_variants import VARIANTS, build_thumb_path, generate_variant

class Command(BaseCommand):
    help = (
        "Regenera o crea miniaturas (thumbnails) de portadas y galería.\n"
        "Por defecto, solo crea las que faltan. Usá --force para regenerar."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--only",
            choices=["portadas", "galeria", "both"],
            default="both",
            help="Qué procesar (por defecto: both).",
        )
        parser.add_argument(
            "--variants",
            nargs="+",
            default=[],
            help=f"Lista de variantes a procesar. Si no se especifica, usa defaults por tipo.\n"
                 f"Variantes disponibles: {', '.join(sorted(VARIANTS.keys()))}",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Forzar regeneración aunque el thumbnail exista.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Limitar la cantidad total de imágenes procesadas (0 = sin límite).",
        )

    def handle(self, *args, **options):
        only: str = options["only"]
        variants_cli: List[str] = options["variants"] or []
        force: bool = options["force"]
        limit: int = options["limit"]

        # Defaults según tipo de imagen
        defaults_portada = ["card", "large"]
        defaults_galeria = ["square", "large"]

        # Validar variantes pedidas
        if variants_cli:
            unknown = [v for v in variants_cli if v not in VARIANTS]
            if unknown:
                self.stderr.write(self.style.ERROR(
                    f"Variantes desconocidas: {', '.join(unknown)}. "
                    f"Disponibles: {', '.join(sorted(VARIANTS.keys()))}"
                ))
                return

        total_processed = 0

        # Helpers
        def process_paths(paths: Iterable[Tuple[str, List[str]]], label: str):
            nonlocal total_processed
            for path, variants in paths:
                if limit and total_processed >= limit:
                    break
                for v in variants:
                    thumb_path = build_thumb_path(path, v)
                    if not force and default_storage.exists(thumb_path):
                        # Ya existe y no forzamos: skip
                        continue
                    # Si forzamos, borramos el existente
                    if force and default_storage.exists(thumb_path):
                        default_storage.delete(thumb_path)
                    try:
                        out = generate_variant(path, v)
                        self.stdout.write(self.style.SUCCESS(f"[{label}] {out}"))
                    except Exception as e:
                        self.stderr.write(self.style.WARNING(f"[{label}] ERROR {path} ({v}): {e}"))
                total_processed += 1

        # Armar listas por tipo
        if only in ("portadas", "both"):
            qs_portadas = Anuncio.objects.exclude(portada="").only("id", "portada").iterator()
            paths_portadas = []
            for a in qs_portadas:
                if not getattr(a.portada, "name", ""):
                    continue
                variants = variants_cli or defaults_portada
                paths_portadas.append((a.portada.name, variants))
            self.stdout.write(self.style.NOTICE(f"Portadas a procesar: {len(paths_portadas)}"))
            process_paths(paths_portadas, "PORTADA")

        if only in ("galeria", "both"):
            qs_imgs = ImagenAnuncio.objects.exclude(imagen="").only("id", "imagen").iterator()
            paths_galeria = []
            for img in qs_imgs:
                if not getattr(img.imagen, "name", ""):
                    continue
                variants = variants_cli or defaults_galeria
                paths_galeria.append((img.imagen.name, variants))
            self.stdout.write(self.style.NOTICE(f"Galería a procesar: {len(paths_galeria)}"))
            process_paths(paths_galeria, "GALERIA")

        self.stdout.write(self.style.SUCCESS(f"Listo. Procesadas {total_processed} imágenes."))
