from django import forms
from django.contrib import admin
from django.forms import BaseInlineFormSet

from .inventory import (
    remaining_after_resize,
    validate_event_capacity,
    validate_ticket_type,
    validate_venue_capacity,
)
from .models import Venue, Artist, Event, TicketType
from .services import EventService


class VenueForm(forms.ModelForm):
    def clean_capacity(self):
        capacity = self.cleaned_data['capacity']
        validate_venue_capacity(self.instance, capacity)
        return capacity


class TicketQuantityForm(forms.ModelForm):
    def clean_price(self):
        price = self.cleaned_data['price']
        if price is not None and price <= 0:
            raise forms.ValidationError('The ticket price must be greater than zero.')
        return price

    def clean_total_quantity(self):
        total = self.cleaned_data['total_quantity']
        self._new_remaining = remaining_after_resize(self.instance, total)
        return total

    def save(self, commit=True):
        instance = super().save(commit=False)
        if hasattr(self, '_new_remaining'):
            instance.remaining_quantity = self._new_remaining
        if commit:
            instance.save()
        return instance


class TicketTypeForm(TicketQuantityForm):
    def clean(self):
        data = super().clean()
        event = data.get('event')
        total = data.get('total_quantity')
        if event is not None and total is not None:
            validate_ticket_type(event, self.instance, total)
        return data


class EventAdminForm(forms.ModelForm):
    def _post_clean(self):
        # EventAdmin validates ticket types together with inline rows in TicketTypeInlineFormSet.
        self.instance._validate_ticket_types_in_inline = True
        super()._post_clean()


class TicketTypeInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return

        # Count all edits before checking publish requirement and capacity.
        quantities = {}
        if self.instance.pk:
            quantities = dict(self.instance.ticket_types.values_list('pk', 'total_quantity'))

        added = 0
        added_count = 0
        for form in self.forms:
            data = form.cleaned_data
            if data.get('DELETE'):
                quantities.pop(form.instance.pk, None)
            elif 'total_quantity' not in data:
                continue
            elif form.instance.pk:
                quantities[form.instance.pk] = data['total_quantity']
            elif form.has_changed():
                added += data['total_quantity']
                added_count += 1

        if self.instance.status == Event.Status.PUBLISHED and (len(quantities) + added_count) == 0:
            raise forms.ValidationError('Cannot publish an event without ticket types.')

        if self.instance.venue_id:
            validate_event_capacity(self.instance.venue, sum(quantities.values()) + added)


class TicketTypeInlines(admin.TabularInline):
    model = TicketType
    form = TicketQuantityForm
    formset = TicketTypeInlineFormSet
    readonly_fields = ('remaining_quantity',)
    extra = 1


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    form = VenueForm
    list_display = ('name', 'address', 'city', 'capacity')
    list_filter = ('city',)
    search_fields = ('name', 'address', 'city')
    ordering = ('name',)


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)
    ordering = ('name',)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    form = EventAdminForm
    list_display = ('title', 'venue', 'organizer', 'start_date','sale_date','status')
    list_filter = ('status', 'venue', 'organizer')
    search_fields = ('title', 'venue__name')
    ordering = ('start_date',)
    filter_horizontal = ('artists',)
    inlines = [TicketTypeInlines]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.status == Event.Status.CANCELLED:
            EventService.cancel_event(obj)


@admin.register(TicketType)
class TicketTypeAdmin(admin.ModelAdmin):
    form = TicketTypeForm
    readonly_fields = ('remaining_quantity',)
    list_display = ('event', 'name', 'price', 'remaining_quantity', 'total_quantity')
    list_filter = ('event',)
    search_fields = ('event__title', 'name')
    ordering = ('event__start_date',)
