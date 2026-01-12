# App1/management/commands/seed_categorias.py
from django.core.management.base import BaseCommand
from django.db import transaction
from App1.models import Categoria, Subcategoria

DATA = [
    {
        "nombre": "Vehículos",
        "subs": [
            "Autos", "Motos", "Camionetas", "Camiones", "Náutica",
            "Repuestos y Accesorios", "Servicios automotrices"
        ],
    },
    {
        "nombre": "Inmuebles",
        "subs": [
            "Departamentos", "Casas", "PH", "Terrenos", "Locales",
            "Oficinas", "Cocheras", "Temporarios"
        ],
    },
    {
        "nombre": "Tecnología",
        "subs": [
            "Celulares", "Tablets", "Notebooks", "PC de escritorio",
            "Monitores", "Componentes", "Accesorios", "Conectividad/Redes"
        ],
    },
    {
        "nombre": "Electrodomésticos",
        "subs": [
            "Cocina", "Heladeras/Freezers", "Lavado", "Climatización",
            "Pequeños electro", "Purificadores"
        ],
    },
    {
        "nombre": "Hogar y Muebles",
        "subs": [
            "Living", "Dormitorio", "Cocina/Comedor", "Baño",
            "Decoración", "Jardín", "Iluminación"
        ],
    },
    {
        "nombre": "Moda",
        "subs": [
            "Indumentaria", "Calzado", "Accesorios",
            "Relojes/Óptica", "Bolsos y Carteras"
        ],
    },
    {
        "nombre": "Deportes y Fitness",
        "subs": [
            "Gimnasio", "Ciclismo", "Running", "Fútbol", "Tenis/Pádel",
            "Deportes acuáticos", "Outdoor/Trekking"
        ],
    },
    {
        "nombre": "Juegos y Consolas",
        "subs": [
            "Consolas", "Videojuegos", "Accesorios",
            "Retro", "PC Gaming"
        ],
    },
    {
        "nombre": "Bebés y Niños",
        "subs": [
            "Paseo", "Muebles/Deco", "Ropa y Calzado",
            "Juguetes", "Alimentación"
        ],
    },
    {
        "nombre": "Mascotas",
        "subs": [
            "Perros", "Gatos", "Aves", "Peces", "Roedores",
            "Accesorios/Alimento", "Servicios veterinarios"
        ],
    },
    {
        "nombre": "Servicios",
        "subs": [
            "Mantenimiento del hogar", "Reparaciones", "Transporte/Logística",
            "Eventos", "Clases/Cursos", "Diseño/IT/Marketing"
        ],
    },
    {
        "nombre": "Trabajo y Empleo",
        "subs": [
            "Tiempo completo", "Medio tiempo", "Freelance",
            "Temporales", "Prácticas"
        ],
    },
    {
        "nombre": "Coleccionables",
        "subs": [
            "Figuras/Modelismo", "Cómics/Cartas", "Antigüedades",
            "Sellos/Monedas", "Arte"
        ],
    },
    {
        "nombre": "Música e Instrumentos",
        "subs": [
            "Guitarras/Bajos", "Teclados/Pianos", "Baterías/Percusión",
            "Vientos", "Estudio/ProAudio", "Accesorios"
        ],
    },
]

class Command(BaseCommand):
    help = "Siembra categorías y subcategorías destacadas. Idempotente. Usa --truncate para borrar y recrear."

    def add_arguments(self, parser):
        parser.add_argument(
            "--truncate",
            action="store_true",
            help="Borra todas las subcategorías y categorías antes de sembrar.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="No escribe en DB; solo muestra lo que haría.",
        )

    @transaction.atomic
    def handle(self, *args, **opts):
        truncate = opts["truncate"]
        dry = opts["dry_run"]

        if truncate:
            msg = "TRUNCATE: borrar TODAS las Subcategorías y Categorías"
            if dry:
                self.stdout.write(self.style.WARNING(f"[dry-run] {msg}"))
            else:
                self.stdout.write(self.style.WARNING(msg))
                Subcategoria.objects.all().delete()
                Categoria.objects.all().delete()

        created_cats = 0
        created_subs = 0
        updated_cats = 0

        for item in DATA:
            nombre = item["nombre"].strip()
            subs = [s.strip() for s in item.get("subs", []) if s.strip()]

            cat = Categoria.objects.filter(nombre__iexact=nombre).first()
            if not cat:
                if dry:
                    self.stdout.write(self.style.NOTICE(f"[dry-run] Crear categoría: {nombre}"))
                    created_cats += 1
                    # Subcats solo informativas en dry-run
                    for sub in subs:
                        self.stdout.write(f"           - sub: {sub}")
                    continue
                cat = Categoria.objects.create(nombre=nombre)
                created_cats += 1
                self.stdout.write(self.style.SUCCESS(f"✓ Creada categoría: {cat.nombre}"))
            else:
                updated_cats += 1
                self.stdout.write(self.style.WARNING(f"• Existe categoría: {cat.nombre} (usando esta)"))

            for sub in subs:
                if dry:
                    self.stdout.write(f"[dry-run]   - asegurar sub: {sub}")
                    continue

                obj, created = Subcategoria.objects.get_or_create(
                    categoria=cat, nombre=sub
                )
                if created:
                    created_subs += 1
                    self.stdout.write(f"    + subcreada: {sub}")

        self.stdout.write("")
        self.stdout.write(self.style.HTTP_INFO("Resumen"))
        self.stdout.write(self.style.HTTP_INFO(f"  Categorías nuevas: {created_cats}"))
        self.stdout.write(self.style.HTTP_INFO(f"  Categorías existentes (reusadas): {updated_cats}"))
        self.stdout.write(self.style.HTTP_INFO(f"  Subcategorías nuevas: {created_subs}"))
        if dry:
            self.stdout.write(self.style.WARNING("** Modo dry-run: no se guardaron cambios **"))
