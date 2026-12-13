from django.contrib import admin

from .models import ShoppingListItem, UserIngredient

admin.site.register(UserIngredient)
admin.site.register(ShoppingListItem)
