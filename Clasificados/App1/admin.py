# App1/admin.py
from django.contrib import admin
from django.utils.html import format_html
from .models import (
    Categoria, Subcategoria, Anuncio, ImagenAnuncio,
    Perfil, Favorito, Cotizacion, Comentario, SearchAlert
)

# ========== Inlines ==========
class ImagenInline(admin.TabularInline):
    model = ImagenAnuncio
    extra = 0
    fields = ("preview", "imagen")
    readonly_fields = ("preview",)
    classes = ("collapse",)

    def preview(self, obj):
        if getattr(obj, "imagen", None):
            try:
                return format_html('<img src="{}" style="height:80px;border-radius:6px;">', obj.imagen.url)
            except Exception:
                return "-"
        return "-"
    preview.short_description = "Vista"


# ========== Catálogo ==========
@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("id", "nombre", "slug")
    search_fields = ("nombre",)
    prepopulated_fields = {"slug": ("nombre",)}


@admin.register(Subcategoria)
class SubcategoriaAdmin(admin.ModelAdmin):
    list_display = ("id", "categoria", "nombre", "slug")
    list_filter = ("categoria",)
    search_fields = ("nombre", "categoria__nombre")
    prepopulated_fields = {"slug": ("nombre",)}


# ========== Publicaciones ==========
@admin.register(Anuncio)
class AnuncioAdmin(admin.ModelAdmin):
    list_display = (
        "id", "titulo", "categoria", "subcategoria",
        "moneda", "precio", "condicion",
        "estado_publicacion", "es_destacado", "vistas",
        "vendedor", "activo", "creado",
        "portada_preview",
    )
    list_filter = (
        "activo", "categoria", "subcategoria", "condicion",
        "estado_publicacion", "moneda", "es_destacado", "creado",
    )
    search_fields = ("titulo", "descripcion", "vendedor__username", "slug")
    list_editable = ("activo", "precio", "estado_publicacion", "es_destacado")
    date_hierarchy = "creado"
    inlines = [ImagenInline]
    prepopulated_fields = {"slug": ("titulo",)}
    readonly_fields = ("creado", "actualizado", "portada_admin_preview")
    raw_id_fields = ("vendedor",)
    ordering = ("-creado",)

    fieldsets = (
        ("Contenido", {"fields": ("titulo", "slug", "descripcion")}),
        ("Precio y estado", {
            "fields": ("moneda", "precio", "condicion", "estado_publicacion", "activo")
        }),
        ("Clasificación", {"fields": ("categoria", "subcategoria")}),
        ("Ubicación", {"classes": ("collapse",), "fields": ("pais", "provincia", "ciudad")}),
        ("Medios", {"fields": ("portada", "portada_admin_preview")}),
        ("Destacado", {"classes": ("collapse",), "fields": ("es_destacado",)}),
        ("Propiedad y metadatos", {
            "classes": ("collapse",),
            "fields": ("vendedor", "vistas", "creado", "actualizado"),
        }),
    )

    # Vista previa en el change form
    def portada_admin_preview(self, obj):
        url = ""
        try:
            if obj.portada:
                url = obj.portada.url
        except Exception:
            url = ""
        if not url:
            return "(sin imagen)"
        return format_html('<img src="{}" style="max-height:120px;border-radius:8px;">', url)
    portada_admin_preview.short_description = "Vista previa"

    # Vista previa chiquita en list_display
    def portada_preview(self, obj):
        try:
            if obj.portada:
                return format_html('<img src="{}" style="height:42px;border-radius:6px;">', obj.portada.url)
        except Exception:
            pass
        return "-"
    portada_preview.short_description = "Img"


@admin.register(ImagenAnuncio)
class ImagenAnuncioAdmin(admin.ModelAdmin):
    list_display = ("anuncio",)
    search_fields = ("anuncio__titulo",)


# ========== Perfil / Favoritos / Comentarios ==========
@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ("user", "alias", "telefono", "whatsapp", "mostrar_email", "ciudad", "provincia", "pais")
    search_fields = ("user__username", "alias", "telefono", "ciudad", "provincia", "pais")


@admin.register(Favorito)
class FavoritoAdmin(admin.ModelAdmin):
    list_display = ('user', 'anuncio', 'creado')
    list_filter = ('creado',)
    search_fields = ('user__username', 'anuncio__titulo')
    date_hierarchy = "creado"
    ordering = ("-creado",)


@admin.register(Cotizacion)
class CotizacionAdmin(admin.ModelAdmin):
    # ⚠️ El modelo tiene campo 'fecha' (no 'actualizado')
    list_display = ("id", "tipo", "valor", "fecha")
    list_filter = ("tipo", "fecha")
    search_fields = ("tipo",)
    date_hierarchy = "fecha"
    ordering = ("-fecha",)


@admin.register(Comentario)
class ComentarioAdmin(admin.ModelAdmin):
    list_display = ("id", "anuncio", "autor", "activo", "creado")
    list_filter = ("activo", "creado")
    search_fields = ("anuncio__titulo", "autor__username", "contenido")
    date_hierarchy = "creado"
    list_editable = ("activo",)


@admin.register(SearchAlert)
class SearchAlertAdmin(admin.ModelAdmin):
    """
    Admin tolerante a esquemas:
    - Muestra 'activo' o 'is_active' si existen; si no, no rompe.
    - Filtros seguros (categoria, user).
    """
    search_fields = ("q", "user__username")

    def get_list_display(self, request):
        base = ["id", "user", "q", "categoria", "precio_min", "precio_max"]
        # Agregar un flag de activo si el modelo lo trae con algún nombre común
        if hasattr(self.model, "activo"):
            base.append("activo")
        elif hasattr(self.model, "is_active"):
            base.append("is_active")
        return tuple(base)

    def get_list_filter(self, request):
        filters = ["categoria", "user"]
        if hasattr(self.model, "activo"):
            filters.insert(0, "activo")
        elif hasattr(self.model, "is_active"):
            filters.insert(0, "is_active")
        return tuple(filters)
    
from .models import Subscription

@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "is_active", "starts_at", "ends_at", "activated_by", "created")
    list_filter = ("plan", "is_active", "starts_at", "ends_at", "created")
    search_fields = ("user__username", "notes")
    autocomplete_fields = ("user", "activated_by")
    ordering = ("-created",)




