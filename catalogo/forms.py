"""
Formularios del módulo de catálogo.

RF-05 Alta, modificación y baja de artículos (solo Administrador).
"""

from django import forms

# El mixin vive en el módulo de usuarios y lo comparten todas las apps
from usuarios.forms import MixinEstiloBootstrap

from .models import Categoria, Producto


class ProductoForm(MixinEstiloBootstrap, forms.ModelForm):
    """
    RF-05: alta y modificación de un artículo.

    Si faltan datos obligatorios (nombre, categoría, precio o descripción)
    el formulario regresa con los mensajes de error y no se guarda nada.
    """

    class Meta:
        model = Producto
        fields = (
            "nombre",
            "categoria",
            "descripcion",
            "precio",
            "stock",
            "stock_minimo",
            "requiere_receta",
            "imagen",
            "activo",
        )
        labels = {
            "nombre": "Nombre del artículo",
            "categoria": "Categoría",
            "descripcion": "Descripción",
            "precio": "Precio (pesos)",
            "stock": "Stock actual",
            "stock_minimo": "Stock mínimo",
            "requiere_receta": "Requiere receta médica",
            "imagen": "Imagen del artículo",
            "activo": "Artículo a la venta",
        }
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "precio": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "stock": forms.NumberInput(attrs={"min": "0"}),
            "stock_minimo": forms.NumberInput(attrs={"min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.all()
        self.fields["categoria"].empty_label = "Elige una categoría"
        self.fields["imagen"].required = False
        self.aplicar_estilos()

    def clean_precio(self):
        """El precio tiene que ser mayor que cero."""
        precio = self.cleaned_data["precio"]
        if precio <= 0:
            raise forms.ValidationError("El precio debe ser mayor que cero.")
        return precio

    def clean_nombre(self):
        """Quita espacios sobrantes y evita nombres repetidos."""
        nombre = self.cleaned_data["nombre"].strip()
        repetido = (
            Producto.objects.filter(nombre__iexact=nombre)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if repetido:
            raise forms.ValidationError("Ya existe otro artículo con este nombre.")
        return nombre


class CategoriaForm(MixinEstiloBootstrap, forms.ModelForm):
    """RF-06: alta de categorías desde el panel del Administrador."""

    class Meta:
        model = Categoria
        fields = ("nombre",)
        labels = {"nombre": "Nombre de la categoría"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.aplicar_estilos()
