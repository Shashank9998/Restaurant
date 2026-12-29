# Restaurant requirements traceability
Source: uploaded Restaurant Management System flowchart, Admin/Staff/Customer Level 1 and Level 2 DFDs, and ER diagram with PK/FK/UQ (8 Draw.io documents). All are included under source-diagrams. The Vahanvati reference supplied was a ZIP with Django templates, not a PDF; the new original restaurant design follows its e-commerce storefront/catalog/detail/cart/checkout/account and separate operations dashboard patterns, not its code or protected graphics.

| Diagram process | Implemented screen and data |
|---|---|
| Customer registration/login/logout | /register/, /login/, Django authentication and database sessions; email unique, server assigns CUSTOMER role |
| Browse menu | /menu/, item details, category/search/sort, ingredients, photo, price, availability |
| Cart/checkout | DRAFT Order and OrderItem, quantity, service selector, validated booking/pickup/address, server-calculated price snapshots |
| Table booking | Booking and RestaurantTable; pending → approved → seated → completed/cancelled, capacity and overlap checks |
| Payment | Dynamic amount QR from supplied UPI payee; original QR included, Payment per reference, admin bank reconciliation; one verified payment per order |
| Cancel/refund | Cancel before acceptance (not while payment reference under review), Refund linked to verified Payment; external refund recording |
| Order tracking and bill | OrderStatusHistory; customer-owned track JSON, bill with print/save PDF, UPI reference when verified |
| Customer review | One Feedback per completed order, multiple FeedbackResponse records |
| Staff orders/kitchen | Role-restricted panel, accept → prepare → ready; Recipe and Ingredient deduction on acceptance; low-stock alerts |
| Staff tables | Approve/seat/vacate/clean; table status & actor tracked |
| Staff delivery | One Delivery per delivery order, assign Rider profile, dispatch and completion |
| Staff feedback | Read/respond, customer sees responses |
| Admin catalog | MenuItem, Category and image upload; deactivate instead of deleting historical menu rows |
| Admin people | Staff creation/role profile, employment status, block/unblock, customer order counts/history, attendance |
| Promotions | Offer + OfferItem requirements, coupon dates and minimum value, fixed/percentage discounts |
| Reports | Derived database queries, verified gross revenues, processed refunds, completed order counts, reviews, service mix, popular items, CSV |
| Settings | SystemSetting for configurable tax percentage and delivery fee, updated_by; Payee configured in environment/settings |
| Sessions | Django built-in django_session and authenticated session management, rather than custom ERD session entity; logout flushes the session |
| Logical keys | Django model-generated PKs, foreign keys, unique email/table/coupon/reference, conditional unique draft and verified/pending payment; composite mappings use unique constraints with surrogate Django PKs |

The diagram is a logical specification. Django's own identifiers and authentication session table are implementation adaptations. Menu preview uses generated illustrative food photos; catalog can upload actual restaurant images. Automatic UPI API/settlement confirmation and actual refund execution require an authorized provider integration; manual verification and external refund records are implemented instead.

## Advanced time-slot reservation enhancement

The same Booking (start_at, end_at, guest_count, table, booking_status) and RestaurantTable (capacity, physical table_status) entities now provide customer time-slot availability previews, optional table preference, capacity-filtered staff approval, upcoming reservations, and derived RESERVED status. APPROVED and SEATED bookings block overlapping intervals; PENDING, CANCELLED and COMPLETED do not block future slots. A pending table preference is not a confirmed assignment. Physical AVAILABLE/OCCUPIED/CLEANING remains independent of projected slot availability, so a future confirmed booking does not block unrelated time slots. Staff seat only within the approved interval and may vacate/clean tables; cancellation releases the reservation interval. No ERD schema changes were required.
