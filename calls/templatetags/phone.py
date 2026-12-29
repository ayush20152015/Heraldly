from django import template

from calls.phone import display_phone_number

register = template.Library()
register.filter("phone", display_phone_number)
