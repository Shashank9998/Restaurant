"""Time-slot availability, separate from the physical state of restaurant tables."""
from django.utils import timezone
from .models import Booking, RestaurantTable


BLOCKING_STATES = ('APPROVED', 'SEATED')


def overlapping_bookings(start_at, end_at):
    """Use half-open intervals: a reservation ending at 7pm permits a 7pm start."""
    return Booking.objects.filter(
        booking_status__in=BLOCKING_STATES,
        table__isnull=False,
        start_at__lt=end_at,
        end_at__gt=start_at,
    )


def available_tables(start_at, end_at, guest_count=1, exclude_booking=None):
    """Projected availability for the selected slot (not today's physical status)."""
    busy = overlapping_bookings(start_at, end_at)
    if exclude_booking is not None:
        busy = busy.exclude(pk=exclude_booking)
    tables = RestaurantTable.objects.filter(capacity__gte=guest_count).exclude(
        pk__in=busy.values('table_id')
    )
    # For a window already in progress, physical occupation/cleaning also matters.
    # Future slots remain bookable: actual seating always checks the physical state.
    if start_at <= timezone.now():
        tables = tables.filter(table_status='AVAILABLE')
    return tables.order_by('capacity', 'table_number')


def slot_cards(start_at, end_at, guest_count=None, *, staff=False):
    """Build display data without persisting a time-dependent RESERVED flag."""
    now = timezone.now()
    current_window = start_at <= now < end_at
    overlaps = {}
    for booking in overlapping_bookings(start_at, end_at).order_by('start_at'):
        overlaps.setdefault(booking.table_id, []).append(booking)
    upcoming = {}
    if staff:
        for booking in Booking.objects.filter(
            booking_status='APPROVED', table__isnull=False, end_at__gt=now
        ).order_by('start_at'):
            upcoming.setdefault(booking.table_id, booking)

    cards = []
    for table in RestaurantTable.objects.order_by('table_number'):
        conflicts = overlaps.get(table.pk, [])
        if guest_count is not None and table.capacity < guest_count:
            status = 'TOO_SMALL'
        elif current_window and table.table_status in ('OCCUPIED', 'CLEANING'):
            status = table.table_status
        elif conflicts:
            status = 'RESERVED'
        else:
            status = 'AVAILABLE'
        cards.append({
            'table': table,
            'status': status,
            'label': status.replace('_', ' ').title(),
            'conflicts': conflicts,
            'next_booking': upcoming.get(table.pk),
            'next_in_slot': upcoming.get(table.pk) in conflicts,
        })
    return cards
